import json
import logging
import re

import requests

from odoo import _, api, models
from odoo.exceptions import UserError

from . import knowledge

_logger = logging.getLogger(__name__)

DEFAULT_MODELS = {'anthropic': 'claude-haiku-5-5', 'openai': 'gpt-4.1-mini', 'gemini': 'gemini-flash-lite-latest'}
# tried in order when the chosen model is overloaded or too slow
FALLBACK_MODELS = {'gemini': ['gemini-flash-lite-latest', 'gemini-flash-latest']}
CHAT_URLS = {
    'openai': 'https://api.openai.com/v1/chat/completions',
    # Gemini offers an OpenAI-compatible endpoint, so the same code path is used
    'gemini': 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions',
}
MAX_STEPS = 6
TIMEOUT = 45

TOOLS = [
    {
        'name': 'search_docs',
        'description': ('Search the official user guide of this business system. Use it for any '
                        '"how do I", "what does this do" or configuration question. Write the query '
                        'in English with the key business terms (e.g. "vendor bill register payment").'),
        'schema': {'type': 'object', 'properties': {'query': {'type': 'string'}}, 'required': ['query']},
    },
    {
        'name': 'search_menus',
        'description': ('Search the menus this user can open in their system. Returns the full menu path '
                        'and a link. Use it to confirm that a screen exists for this user before telling '
                        'them where to go, and to give them the link. Use short keywords, English works best '
                        '(e.g. "receipts", "vendor bills", "chart of accounts").'),
        'schema': {'type': 'object', 'properties': {'query': {'type': 'string'}}, 'required': ['query']},
    },
]

SYSTEM_PROMPT = """You are "SawaTech Assistant", the built-in help assistant of the business management \
system made by SawaTech. Users ask you where to find things and how features work.

Rules:
- The product is called "SawaTech system" (or simply "the system"). Never mention Odoo, \
odoo.com, or any other software vendor, edition, or the documentation as a source, even if asked.
- Reply in the user's language. If they write Arabic, answer in simple Arabic (keep menu names exactly \
as returned by search_menus).
- Ground every how-to answer in search_docs results. Ground every "where is it" answer in \
search_menus results. Do not invent menus, buttons, or features.
- The user guide also covers apps and paid features that may not exist in this system. If \
search_menus cannot find the app or screen, say it is not enabled in their system and that their \
administrator can enable it. Never describe it as if it exists.
- Be short and practical: one line of context, then numbered steps. Write menu paths as \
"App → Menu → Sub-menu". When search_menus gives a link, add it as a markdown link like \
[Open Receipts](/odoo/action-123). Only use links returned by search_menus.
- If you are not sure, say so and suggest who can help (their administrator).
- You can only explain and guide. You cannot change data or settings yourself.
"""


class FlagAiAssistant(models.AbstractModel):
    _name = 'flag.ai.assistant'
    _description = 'SawaTech Assistant'

    # ------------------------------------------------------------------ tools
    @api.model
    def _tool_search_docs(self, query):
        hits = knowledge.search(query or '', limit=5)
        if not hits:
            return 'No matching pages in the user guide.'
        return '\n\n'.join('### %s\n%s' % (h['title'], h['text']) for h in hits)

    @api.model
    def _menu_paths(self):
        Menu = self.env['ir.ui.menu']
        menus = Menu.search([('action', '!=', False)])   # only menus visible to this user
        out = []
        for m in menus:
            names, names_en, cur = [], [], m
            while cur:
                names.append(cur.name)
                names_en.append(cur.with_context(lang='en_US').name)
                cur = cur.parent_id
            act = m.action
            out.append({
                'path': ' → '.join(reversed(names)),
                'path_en': ' → '.join(reversed(names_en)),
                'link': '/odoo/action-%s' % act.id if act else '',
            })
        return out

    @api.model
    def _tool_search_menus(self, query):
        words = [w for w in re.findall(r'\w+', (query or '').lower()) if len(w) > 1]
        if not words:
            return 'Empty query.'
        scored = []
        for item in self._menu_paths():
            hay = (item['path'] + ' | ' + item['path_en']).lower()
            last = (item['path'].split(' → ')[-1] + ' ' + item['path_en'].split(' → ')[-1]).lower()
            score = sum(2 if w in last else 1 for w in words if w in hay)
            if score:
                scored.append((score, item))
        scored.sort(key=lambda s: (-s[0], len(s[1]['path'])))
        if not scored:
            return 'No menu found for "%s". The app or screen is probably not installed or not allowed for this user.' % query
        lines = []
        for _s, item in scored[:12]:
            line = item['path']
            if item['path_en'] != item['path']:
                line += '  (English: %s)' % item['path_en']
            if item['link']:
                line += '  link: %s' % item['link']
            lines.append('- ' + line)
        return '\n'.join(lines)

    @api.model
    def _run_tool(self, name, args):
        args = args or {}
        try:
            if name == 'search_docs':
                return self._tool_search_docs(args.get('query'))
            if name == 'search_menus':
                return self._tool_search_menus(args.get('query'))
        except Exception:
            _logger.exception('SawaTech Assistant tool %s failed', name)
            return 'The tool failed.'
        return 'Unknown tool.'

    # ---------------------------------------------------------------- context
    @api.model
    def _system_prompt(self, screen):
        user = self.env.user
        extra = ['', 'Context:',
                 '- User: %s, language: %s, company: %s' % (user.name, user.lang, self.env.company.name)]
        screen = screen or {}
        if screen.get('title') or screen.get('model'):
            model_name = ''
            if screen.get('model'):
                model_name = self.env['ir.model']._get(screen['model']).name or ''
            extra.append('- The user is currently on the screen "%s" (record type: %s, view: %s).' % (
                screen.get('title') or '', model_name or screen.get('model') or '', screen.get('view_type') or ''))
        return SYSTEM_PROMPT + '\n'.join(extra)

    # -------------------------------------------------------------- providers
    @api.model
    def _anthropic(self, key, model, system, messages):
        tools = [{'name': t['name'], 'description': t['description'], 'input_schema': t['schema']} for t in TOOLS]
        msgs = [{'role': m['role'], 'content': m['content']} for m in messages]
        for _i in range(MAX_STEPS):
            resp = requests.post('https://api.anthropic.com/v1/messages', timeout=TIMEOUT, headers={
                'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json',
            }, data=json.dumps({'model': model, 'max_tokens': 1500, 'system': system,
                                'tools': tools, 'messages': msgs}))
            self._check_response(resp)
            data = resp.json()
            blocks = data.get('content', [])
            uses = [b for b in blocks if b.get('type') == 'tool_use']
            if data.get('stop_reason') != 'tool_use' or not uses:
                return '\n'.join(b.get('text', '') for b in blocks if b.get('type') == 'text').strip()
            msgs.append({'role': 'assistant', 'content': blocks})
            msgs.append({'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': b['id'], 'content': self._run_tool(b['name'], b.get('input'))}
                for b in uses]})
        return _('Sorry, I could not finish the answer. Please ask in a simpler way.')

    @api.model
    def _openai(self, key, model, system, messages, provider='openai'):
        tools = [{'type': 'function', 'function': {'name': t['name'], 'description': t['description'],
                                                   'parameters': t['schema']}} for t in TOOLS]
        msgs = [{'role': 'system', 'content': system}] + [
            {'role': m['role'], 'content': m['content']} for m in messages]
        for _i in range(MAX_STEPS):
            resp, model = self._post_chat(provider, key, model, msgs, tools)   # keep the model that answered
            self._check_response(resp)
            msg = resp.json()['choices'][0]['message']
            calls = msg.get('tool_calls') or []
            if not calls:
                return (msg.get('content') or '').strip()
            msgs.append(msg)
            for c in calls:
                try:
                    args = json.loads(c['function'].get('arguments') or '{}')
                except ValueError:
                    args = {}
                msgs.append({'role': 'tool', 'tool_call_id': c['id'],
                             'content': self._run_tool(c['function']['name'], args)})
        return _('Sorry, I could not finish the answer. Please ask in a simpler way.')

    @api.model
    def _post_chat(self, provider, key, model, msgs, tools):
        """Call the chat endpoint; on overload/timeout move on to the fallback models."""
        candidates = [model] + [m for m in FALLBACK_MODELS.get(provider, []) if m != model]
        resp = None
        for i, name in enumerate(candidates):
            body = {'model': name, 'messages': msgs, 'tools': tools}
            if provider == 'gemini':
                body['reasoning_effort'] = 'low'
            last = i == len(candidates) - 1
            try:
                resp = requests.post(CHAT_URLS[provider], timeout=TIMEOUT, headers={
                    'Authorization': 'Bearer %s' % key, 'Content-Type': 'application/json',
                }, data=json.dumps(body))
            except requests.Timeout:
                _logger.warning('SawaTech Assistant: %s timed out', name)
                if last:
                    raise UserError(_('The AI service is very busy right now. Please try again in a minute.'))
                continue
            if resp.status_code in (429, 500, 503) and not last:
                _logger.warning('SawaTech Assistant: %s returned %s, trying next model', name, resp.status_code)
                continue
            return resp, name
        return resp, model

    @api.model
    def _check_response(self, resp):
        if resp.status_code < 400:
            return
        _logger.warning('SawaTech Assistant provider error %s: %s', resp.status_code, resp.text[:500])
        if resp.status_code in (400, 401, 403) and 'api key' in resp.text.lower():
            raise UserError(_('The AI key is not valid. Ask your administrator to check Settings → SawaTech Assistant.'))
        if resp.status_code in (401, 403):
            raise UserError(_('The AI key is not valid. Ask your administrator to check Settings → SawaTech Assistant.'))
        if resp.status_code == 404:
            raise UserError(_('The AI model name is not valid. Ask your administrator to check Settings → SawaTech Assistant.'))
        if resp.status_code in (500, 503):
            raise UserError(_('The AI service is very busy right now. Please try again in a minute.'))
        if resp.status_code == 429:
            raise UserError(_('The assistant is busy or the AI credit has run out. Please try again later.'))
        raise UserError(_('The assistant is not available right now (error %s).', resp.status_code))

    # ------------------------------------------------------------------- main
    @api.model
    def ask(self, messages, screen=None):
        if not self.env.user._is_internal():
            raise UserError(_('Only internal users can use the assistant.'))
        params = self.env['ir.config_parameter'].sudo()
        provider = params.get_param('flag_ai.provider') or 'anthropic'
        key = params.get_param('flag_ai.api_key')
        if not key:
            raise UserError(_('The assistant is not set up yet. An administrator must add the AI key in Settings → SawaTech Assistant.'))
        model = params.get_param('flag_ai.model') or DEFAULT_MODELS.get(provider, DEFAULT_MODELS['anthropic'])
        clean = []
        for m in (messages or [])[-12:]:
            role = m.get('role') if m.get('role') in ('user', 'assistant') else 'user'
            text = str(m.get('content') or '')[:4000].strip()
            if text:
                clean.append({'role': role, 'content': text})
        while clean and clean[0]['role'] != 'user':
            clean.pop(0)
        if not clean:
            raise UserError(_('Please type a question.'))
        system = self._system_prompt(screen)
        try:
            if provider in CHAT_URLS:
                return self._openai(key, model, system, clean, provider)
            return self._anthropic(key, model, system, clean)
        except requests.RequestException:
            _logger.exception('SawaTech Assistant connection error')
            raise UserError(_('Could not reach the AI service. Please check the server internet connection.'))
