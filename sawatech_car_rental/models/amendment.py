from odoo import fields, models


class RentalAmendment(models.Model):
    _name = 'sawa.rental.amendment'
    _description = 'Rental Contract Amendment'
    _order = 'date desc, id desc'

    contract_id = fields.Many2one('sawa.rental.contract', required=True, ondelete='cascade', index=True)
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    amendment_type = fields.Selection([
        ('extend', 'Extension'), ('swap', 'Vehicle Swap'), ('price', 'Price Change'),
        ('driver', 'Driver Change'), ('other', 'Other'),
    ], required=True, string='Type')
    description = fields.Char(required=True)
    old_value = fields.Char('Before')
    new_value = fields.Char('After')
    user_id = fields.Many2one('res.users', default=lambda s: s.env.user, string='By')
