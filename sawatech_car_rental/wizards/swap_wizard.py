from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.common import FUEL_LEVELS


class RentalSwapWizard(models.TransientModel):
    _name = 'sawa.rental.swap.wizard'
    _description = 'Swap Rental Vehicle'

    contract_id = fields.Many2one('sawa.rental.contract', required=True)
    currency_id = fields.Many2one(related='contract_id.currency_id')
    is_periodic = fields.Boolean(compute='_compute_old_line')
    old_line_id = fields.Many2one('sawa.rental.contract.line', compute='_compute_old_line')
    old_vehicle_id = fields.Many2one(related='old_line_id.vehicle_id', string='Current Vehicle')
    old_rate = fields.Float(related='old_line_id.daily_rate', string='Current Price / Day')
    old_monthly_rate = fields.Monetary(compute='_compute_old_line', string='Current Price / Month')
    swap_datetime = fields.Datetime('Swap Time', required=True, default=fields.Datetime.now)
    reason_id = fields.Many2one('sawa.rental.swap.reason', required=True)
    km_in = fields.Float('Odometer In (old)', required=True)
    fuel_in = fields.Selection(FUEL_LEVELS, string='Fuel In (old)', required=True, default='8')
    old_vehicle_state = fields.Selection([('available', 'Ready to Rent'), ('maintenance', 'Maintenance'),
                                          ('accident', 'Accident / Repair')], required=True, default='available',
                                         string='Old Vehicle Goes To')
    fault_description = fields.Char('Fault / Damage', help='Recorded on the workshop job of the old vehicle.')
    garage_id = fields.Many2one('res.partner', string='Garage')
    new_vehicle_id = fields.Many2one('fleet.vehicle', required=True, string='New Vehicle',
                                     domain="[('rental_ok', '=', True), ('rental_state', '=', 'available')]")
    km_out = fields.Float('Odometer Out (new)')
    fuel_out = fields.Selection(FUEL_LEVELS, string='Fuel Out (new)', required=True, default='8')
    new_rate = fields.Float('New Price / Day', compute='_compute_new_rate', store=True, readonly=False, digits=(16, 6))
    new_monthly_rate = fields.Monetary('New Price / Month', compute='_compute_new_rate', store=True, readonly=False,
                                       help='Agreed price per month from the swap on. Months already invoiced '
                                            'are adjusted on the next invoice.')
    new_vehicle_list_price = fields.Monetary(compute='_compute_list_price', string='List Price of New Vehicle')
    notes = fields.Text()

    @api.depends('contract_id')
    def _compute_old_line(self):
        for w in self:
            w.old_line_id = w.contract_id.line_ids.filtered(lambda l: l.state == 'open')[:1]
            w.is_periodic = w.contract_id.billing_mode == 'periodic'
            w.old_monthly_rate = w.old_line_id.monthly_rate or w.contract_id.monthly_rate

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        contract = self.env['sawa.rental.contract'].browse(res.get('contract_id') or self.env.context.get('default_contract_id'))
        line = contract.line_ids.filtered(lambda l: l.state == 'open')[:1]
        if line:
            res.setdefault('km_in', line.vehicle_id.odometer or line.km_out)
        return res

    @api.onchange('reason_id')
    def _onchange_reason(self):
        if self.reason_id:
            self.old_vehicle_state = self.reason_id.old_vehicle_state

    @api.onchange('new_vehicle_id')
    def _onchange_new_vehicle(self):
        if self.new_vehicle_id:
            self.km_out = self.new_vehicle_id.odometer

    @api.depends('reason_id', 'new_vehicle_id', 'old_line_id')
    def _compute_new_rate(self):
        for w in self:
            policy = w.reason_id.price_policy or 'keep'
            pick = lambda old, new: {'keep': old, 'new': new, 'higher': max(old, new), 'lower': min(old, new)}[policy]
            cat = w.new_vehicle_id.rental_category_id
            ctype = w.contract_id.contract_type
            old = w.old_line_id.daily_rate
            new = cat._daily_rate_for(ctype) if cat else old
            w.new_rate = pick(old, new)
            old_m = w.old_line_id.monthly_rate or w.contract_id.monthly_rate
            new_m = cat._monthly_rate_for(ctype) if cat else old_m
            w.new_monthly_rate = pick(old_m, new_m) if w.contract_id.billing_mode == 'periodic' else 0.0

    @api.depends('new_vehicle_id', 'contract_id')
    def _compute_list_price(self):
        for w in self:
            cat = w.new_vehicle_id.rental_category_id
            ctype = w.contract_id.contract_type
            if not cat:
                w.new_vehicle_list_price = 0.0
            elif w.contract_id.billing_mode == 'periodic':
                w.new_vehicle_list_price = cat._monthly_rate_for(ctype)
            else:
                w.new_vehicle_list_price = cat._daily_rate_for(ctype)

    @api.onchange('new_monthly_rate')
    def _onchange_new_monthly_rate(self):
        if self.is_periodic and self.new_monthly_rate:
            self.new_rate = self.new_monthly_rate / 30.0

    def action_confirm(self):
        self.ensure_one()
        c = self.contract_id
        old = self.old_line_id
        if c.state != 'active' or not old:
            raise UserError(_('Only contracts on rent can swap vehicles.'))
        if self.new_vehicle_id == old.vehicle_id:
            raise UserError(_('Choose a different vehicle.'))
        if self.new_vehicle_id.rental_state != 'available' or self.new_vehicle_id.current_contract_id:
            raise UserError(_('%s is not available.', self.new_vehicle_id.display_name))
        if self.swap_datetime < old.checkout_datetime:
            raise UserError(_('Swap time is before the vehicle was handed over.'))
        periodic = c.billing_mode == 'periodic'
        old_vehicle = old.vehicle_id
        old._close(self.swap_datetime, self.km_in, self.fuel_in, self.notes, None, self.old_vehicle_state)
        old.swap_reason_id = self.reason_id
        km_out = self.km_out or self.new_vehicle_id.odometer
        new_rate = self.new_monthly_rate / 30.0 if periodic and self.new_monthly_rate else self.new_rate
        self.env['sawa.rental.contract.line'].create({
            'contract_id': c.id, 'vehicle_id': self.new_vehicle_id.id, 'checkout_datetime': self.swap_datetime,
            'km_out': km_out, 'fuel_out': self.fuel_out, 'swap_reason_id': self.reason_id.id,
            'daily_rate': new_rate, 'monthly_rate': self.new_monthly_rate if periodic else 0.0,
            'checkout_notes': self.notes,
        })
        self.new_vehicle_id._rental_set_state('rented')
        if self.reason_id.payer == 'customer' and self.reason_id.swap_fee:
            c._add_charge('other', _('Vehicle swap fee (%s)', self.reason_id.name), 1, self.reason_id.swap_fee,
                          vehicle_id=self.new_vehicle_id.id)
        incident = self.env['sawa.rental.incident']
        if self.reason_id.requires_incident:
            incident = incident.create({
                'vehicle_id': old_vehicle.id, 'contract_id': c.id, 'date': self.swap_datetime,
                'incident_type': 'accident' if self.old_vehicle_state == 'accident' else 'breakdown',
                'fault': 'customer' if self.reason_id.payer == 'customer' else 'unknown',
                'description': self.fault_description or self.notes or self.reason_id.name,
            })
        if self.old_vehicle_state in ('maintenance', 'accident'):
            job = self.env['sawa.rental.maintenance'].create({
                'name': self.fault_description or self.reason_id.name,
                'vehicle_id': old_vehicle.id, 'odometer': self.km_in,
                'maintenance_type': 'body' if self.old_vehicle_state == 'accident' else 'repair',
                'date_start': c._local_date(self.swap_datetime), 'vendor_id': self.garage_id.id,
                'incident_id': incident.id, 'state': 'in_progress',
                'notes': _('Opened by the swap on %s.', c.name),
            })
            old_vehicle._rental_set_state(self.old_vehicle_state)
            job.message_post(body=_('Vehicle taken off contract %s.', c.name))
        c._log_amendment('swap', self.reason_id.name, old_vehicle.display_name, self.new_vehicle_id.display_name)
        if periodic and self.new_monthly_rate != self.old_monthly_rate:
            c._log_amendment('price', _('Price per month after swap'), '%.3f' % self.old_monthly_rate,
                             '%.3f' % self.new_monthly_rate)
        elif not periodic and new_rate != old.daily_rate:
            c._log_amendment('price', _('Price per day after swap'), '%.3f' % old.daily_rate, '%.3f' % new_rate)
        if periodic:
            c._adjust_invoiced_periods(self.swap_datetime)
            c._refresh_schedule_amounts()
        c.message_post(body=_('Vehicle swapped: %(o)s → %(n)s (%(r)s).', o=old_vehicle.display_name,
                              n=self.new_vehicle_id.display_name, r=self.reason_id.name))
        return c._open_form()
