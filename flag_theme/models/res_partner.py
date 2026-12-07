import base64
import re

from odoo import api, models
from odoo.tools.misc import file_open

BOT_NAME = 'Flag Assistant'
WORDS = [
    (re.compile(r'@?OdooBot', re.I), BOT_NAME),
    (re.compile(r"Odoo's", re.I), "The system's"),
    (re.compile(r'\bOdoo\b'), 'The Flag Solutions'),
]


class ResPartner(models.Model):
    _inherit = 'res.partner'

    @api.model
    def _flag_apply_branding(self):
        """Give the system bot our name and logo and clean the vendor name from its old messages.
        Safe to run many times (it runs on every upgrade of the theme)."""
        root = self.env.ref('base.partner_root', raise_if_not_found=False)
        if not root:
            return
        with file_open('flag_theme/static/src/img/flag_mark.png', 'rb') as f:
            logo = base64.b64encode(f.read())
        root.sudo().write({'name': BOT_NAME, 'image_1920': logo})
        messages = self.env['mail.message'].sudo().search([
            ('author_id', '=', root.id), ('body', 'ilike', 'odoo'),
        ])
        for msg in messages:
            body = str(msg.body or '')
            for pattern, repl in WORDS:
                body = pattern.sub(repl, body)
            msg.body = body
