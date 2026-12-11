from odoo import http
from odoo.exceptions import UserError
from odoo.http import request


class SawaAiController(http.Controller):

    @http.route('/sawa_ai/ask', type='json', auth='user', methods=['POST'])
    def ask(self, messages=None, screen=None):
        try:
            answer = request.env['sawa.ai.assistant'].ask(messages or [], screen or {})
            return {'answer': answer}
        except UserError as e:
            return {'error': str(e.args[0]) if e.args else str(e)}
