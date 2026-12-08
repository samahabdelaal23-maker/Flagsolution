from odoo import models

FLAG_MARK = '/flag_theme/static/src/img/flag_mark.png'


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    def action_set_won_rainbowman(self):
        res = super().action_set_won_rainbowman()
        effect = isinstance(res, dict) and res.get('effect')
        if effect and 'smile.svg' in (effect.get('img_url') or ''):
            effect['img_url'] = FLAG_MARK
        return res
