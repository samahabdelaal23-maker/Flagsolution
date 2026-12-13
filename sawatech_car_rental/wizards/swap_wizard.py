from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.common import FUEL_LEVELS


class RentalSwapWizard(models.TransientModel):
    _name = 'sawa.rental.swap.wizard'
    _description = 'Swap Rental Vehicle'

    contract_id = fields.Many2one('sawa.rental.contract', required=True)
    currency_id = fields.Many2one(related='contract_id.currency_id')
    old_line_id = fields.Many2one('sawa.rental.contract.line', compute='_compute_old_line')
    old_vehicle_id = fields.Many2one(related='old_line_id.vehicle_id', string='Current Vehicle')
    old_rate = fields.Float(related='old_line_id.daily_rate', string='Current Price / Day')
    swap_datetime = fields.Datetime('Swap Time', required=True, default=fields.Datetime.now)
    reason_id = fields.Many2one('sawa.rental.swap.reason', required=True)
    km_in = fields.Float('Odometer In (old)', required=True)
    fuel_in = fields.Selection(FUEL_LEVELS, string='Fuel In (old)', required=True, default='8')
    old_vehicle_state = fields.Selection([('available', 'Ready to Rent'), ('maintenance', 'Maintenance'),
                                          ('accident', 'Accident / Repair')], required=True, default='available',
                                         string='Old Vehicle Goes To')
    new_vehicle_id = fields.Many2one('fleet.vehicle', required=True, string='New Vehicle',
                                     domain="[('rental_ok', '=', True), ('rental_state', '=', 'available')]")
    km_out = fields.Float('Odometer Out (new)')
    fuel_out = fields.Selection(FUEL_LEVELS, string='Fuel Out (new)', required=True, default='8')
    new_rate = fields.Float('New Price / Day', compute='_compute_new_rate', store=True, readonly=False, digits=(16, 6))
    notes = fields.Text()

    @api.depends('contract_id')
    def _compute_old_line(self):
        for w in self:
            w.old_line_id = w.contract_id.line_ids.filtered(lambda l: l.state == 'open')[:1]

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
            old = w.old_line_id.daily_rate
            cat = w.new_vehicle_id.rental_category_id
            new = cat._daily_rate_for(w.contract_id.contract_type) if cat else old
            policy = w.reason_id.price_policy or 'keep'
            w.new_rate = {'keep': old, 'new': new, 'higher': max(old, new), 'lower': min(old, new)}[policy]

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
        old._close(self.swap_datetime, self.km_in, self.fuel_in, self.notes, None, self.old_vehicle_state)
        old.swap_reason_id = self.reason_id
        km_out = self.km_out or self.new_vehicle_id.odometer
        self.env['sawa.rental.contract.line'].create({
            'contract_id': c.id, 'vehicle_id': self.new_vehicle_id.id, 'checkout_datetime': self.swap_datetime,
            'km_out': km_out, 'fuel_out': self.fuel_out, 'swap_reason_id': self.reason_id.id,
            'daily_rate': self.new_rate, 'checkout_notes': self.notes,
        })
        self.new_vehicle_id._rental_set_state('rented')
        if self.reason_id.payer == 'customer' and self.reason_id.swap_fee:
            c._add_charge('other', _('Vehicle swap fee (%s)', self.reason_id.name), 1, self.reason_id.swap_fee,
                          vehicle_id=self.new_vehicle_id.id)
        if self.reason_id.requires_incident:
            self.env['sawa.rental.incident'].create({
                'vehicle_id': old.vehicle_id.id, 'contract_id': c.id, 'date': self.swap_datetime,
                'incident_type': 'accident' if self.old_vehicle_state == 'accident' else 'breakdown',
                'fault': 'customer' if self.reason_id.payer == 'customer' else 'unknown',
                'description': self.notes or self.reason_id.name,
            })
        c._log_amendment('swap', self.reason_id.name, old.vehicle_id.display_name,
                         self.new_vehicle_id.display_name)
        if self.new_rate != old.daily_rate:
            c._log_amendment('price', _('Price per day after swap'), '%.3f' % old.daily_rate, '%.3f' % self.new_rate)
        c.message_post(body=_('Vehicle swapped: %(o)s → %(n)s (%(r)s).', o=old.vehicle_id.display_name,
                              n=self.new_vehicle_id.display_name, r=self.reason_id.name))
        return c._open_form()
