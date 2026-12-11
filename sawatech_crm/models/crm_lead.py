from odoo import models

SAWA_MARK = '/sawatech_theme/static/src/img/sawa_mark.png'


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    def action_set_won_rainbowman(self):
        res = super().action_set_won_rainbowman()
        effect = isinstance(res, dict) and res.get('effect')
        if effect and 'smile.svg' in (effect.get('img_url') or ''):
            effect['img_url'] = SAWA_MARK
        return res
