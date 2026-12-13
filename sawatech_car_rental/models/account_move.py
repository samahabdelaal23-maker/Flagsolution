from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    rental_contract_id = fields.Many2one('sawa.rental.contract', string='Rental Contract', index=True, copy=False)
