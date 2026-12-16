from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .common import FUEL_LEVELS, days_between


class RentalContractLine(models.Model):
    _name = 'sawa.rental.contract.line'
    _description = 'Rental Vehicle Assignment'
    _order = 'checkout_datetime desc, id desc'
    _rec_name = 'vehicle_id'

    contract_id = fields.Many2one('sawa.rental.contract', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='contract_id.company_id', store=True)
    currency_id = fields.Many2one(related='contract_id.currency_id')
    partner_id = fields.Many2one(related='contract_id.partner_id', store=True, string='Customer')
    vehicle_id = fields.Many2one('fleet.vehicle', required=True, index=True)
    license_plate = fields.Char(related='vehicle_id.license_plate')
    category_id = fields.Many2one(related='vehicle_id.rental_category_id', store=True)
    state = fields.Selection([('open', 'With Customer'), ('closed', 'Returned')], default='open', required=True)
    checkout_datetime = fields.Datetime('Out', required=True, default=fields.Datetime.now)
    checkin_datetime = fields.Datetime('In')
    km_out = fields.Float('km Out')
    km_in = fields.Float('km In')
    km_driven = fields.Float(compute='_compute_usage', store=True)
    days_used = fields.Float(compute='_compute_usage', store=True, digits=(16, 2))
    fuel_out = fields.Selection(FUEL_LEVELS, string='Fuel Out', default='8')
    fuel_in = fields.Selection(FUEL_LEVELS, string='Fuel In')
    checkout_notes = fields.Text('Hand-over Notes')
    checkin_notes = fields.Text('Return Notes')
    photo_out_ids = fields.Many2many('ir.attachment', 'sawa_rental_line_photo_out_rel', 'line_id', 'attachment_id',
                                     string='Photos Out')
    photo_in_ids = fields.Many2many('ir.attachment', 'sawa_rental_line_photo_in_rel', 'line_id', 'attachment_id',
                                    string='Photos In')
    swap_reason_id = fields.Many2one('sawa.rental.swap.reason', string='Swap Reason')
    daily_rate = fields.Float('Price / Day', digits=(16, 6))
    monthly_rate = fields.Monetary('Price / Month', help='Monthly and yearly contracts only.')

    @api.depends('km_out', 'km_in', 'checkout_datetime', 'checkin_datetime')
    def _compute_usage(self):
        for line in self:
            line.km_driven = max((line.km_in or 0.0) - (line.km_out or 0.0), 0.0) if line.km_in else 0.0
            end = line.checkin_datetime or fields.Datetime.now()
            line.days_used = round(days_between(line.checkout_datetime, end), 2) if line.checkout_datetime else 0.0

    @api.constrains('km_out', 'km_in')
    def _check_km(self):
        for line in self:
            if line.km_in and line.km_in < line.km_out:
                raise ValidationError(_('Odometer in (%(i)s) cannot be lower than odometer out (%(o)s) for %(v)s.',
                                        i=line.km_in, o=line.km_out, v=line.vehicle_id.display_name))

    def _close(self, when, km_in, fuel_in, notes=False, photo_ids=None, vehicle_state='available'):
        """Return this vehicle: close the line, bill fuel, update the vehicle."""
        company = self.contract_id.company_id
        for line in self:
            line.write({
                'state': 'closed', 'checkin_datetime': when, 'km_in': km_in, 'fuel_in': fuel_in,
                'checkin_notes': notes, 'photo_in_ids': [(6, 0, photo_ids or [])],
            })
            missing = int(line.fuel_out or 0) - int(fuel_in or 0)
            if missing > 0 and company.rental_fuel_price_eighth:
                line.contract_id._add_charge('fuel', _('Fuel: %(m)s/8 tank missing (%(v)s)', m=missing,
                                                       v=line.vehicle_id.license_plate or line.vehicle_id.name),
                                             missing, company.rental_fuel_price_eighth, vehicle_id=line.vehicle_id.id)
            vehicle = line.vehicle_id.sudo()
            if km_in and km_in > vehicle.odometer:
                vehicle.odometer = km_in
            vehicle.rental_state = vehicle_state
