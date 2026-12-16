from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    rental_contract_id = fields.Many2one('sawa.rental.contract', string='Rental Contract', index=True, copy=False)
    rental_vehicle_id = fields.Many2one('fleet.vehicle', string='Rental Vehicle', index=True, copy=False)
    rental_schedule_id = fields.Many2one('sawa.rental.schedule', string='Rental Period', copy=False)
