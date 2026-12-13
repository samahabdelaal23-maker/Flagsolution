from odoo import fields, models


class RentalSwapReason(models.Model):
    _name = 'sawa.rental.swap.reason'
    _description = 'Vehicle Swap Reason'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    payer = fields.Selection([('company', 'Company'), ('customer', 'Customer')],
                             default='company', required=True, help='Who bears the cost of the swap.')
    price_policy = fields.Selection([
        ('keep', 'Keep current price'),
        ('new', 'Price of the new vehicle'),
        ('higher', 'Higher of the two'),
        ('lower', 'Lower of the two'),
    ], default='keep', required=True)
    swap_fee = fields.Float('Swap Fee', help='Charged to the customer when the customer is the payer.')
    requires_incident = fields.Boolean('Opens an Incident')
    old_vehicle_state = fields.Selection([
        ('available', 'Available'), ('maintenance', 'Maintenance'), ('accident', 'Accident / Repair'),
    ], string='Returned Vehicle Goes To', default='available', required=True)
