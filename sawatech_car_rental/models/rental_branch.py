from odoo import fields, models


class RentalBranch(models.Model):
    _name = 'sawa.rental.branch'
    _description = 'Rental Branch'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    code = fields.Char()
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    manager_id = fields.Many2one('res.users', string='Branch Supervisor')
    phone = fields.Char()
    address = fields.Text()
    vehicle_ids = fields.One2many('fleet.vehicle', 'rental_branch_id', string='Vehicles')
    vehicle_count = fields.Integer(compute='_compute_vehicle_count')

    def _compute_vehicle_count(self):
        for b in self:
            b.vehicle_count = len(b.vehicle_ids)
