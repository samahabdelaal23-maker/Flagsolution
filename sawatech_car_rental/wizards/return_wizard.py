from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.common import FUEL_LEVELS


class RentalReturnWizard(models.TransientModel):
    _name = 'sawa.rental.return.wizard'
    _description = 'Return Rental Vehicle'

    contract_id = fields.Many2one('sawa.rental.contract', required=True)
    currency_id = fields.Many2one(related='contract_id.currency_id')
    line_id = fields.Many2one('sawa.rental.contract.line', compute='_compute_line')
    vehicle_id = fields.Many2one(related='line_id.vehicle_id')
    km_out = fields.Float(related='line_id.km_out')
    fuel_out = fields.Selection(related='line_id.fuel_out')
    date_end = fields.Datetime(related='contract_id.date_end')
    return_datetime = fields.Datetime('Returned At', required=True, default=fields.Datetime.now)
    km_in = fields.Float('Odometer In', required=True)
    fuel_in = fields.Selection(FUEL_LEVELS, string='Fuel In', required=True, default='8')
    notes = fields.Text('Condition Notes')
    photo_ids = fields.Many2many('ir.attachment', 'sawa_rental_return_wiz_photo_rel', 'wizard_id',
                                 'attachment_id', string='Return Photos')
    vehicle_state = fields.Selection([('available', 'Ready to Rent'), ('maintenance', 'Send to Maintenance'),
                                      ('accident', 'Damaged – Repair')], default='available', required=True,
                                     string='Vehicle Goes To')
    damage_found = fields.Boolean('Damage Found')
    damage_description = fields.Text()
    damage_charge = fields.Monetary('Charge Customer')
    create_invoice = fields.Boolean('Create Invoice Now', default=True)
    late_info = fields.Char(compute='_compute_late_info')

    @api.depends('contract_id')
    def _compute_line(self):
        for w in self:
            w.line_id = w.contract_id.line_ids.filtered(lambda l: l.state == 'open')[:1]

    @api.depends('return_datetime', 'date_end')
    def _compute_late_info(self):
        for w in self:
            if w.return_datetime and w.date_end and w.return_datetime > w.date_end:
                minutes = int((w.return_datetime - w.date_end).total_seconds() // 60)
                w.late_info = _('Late by %(h)s h %(m)s min (grace %(g)s min)', h=minutes // 60, m=minutes % 60,
                                g=w.contract_id.company_id.rental_grace_minutes)
            else:
                w.late_info = False

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        contract = self.env['sawa.rental.contract'].browse(res.get('contract_id') or self.env.context.get('default_contract_id'))
        if contract:
            line = contract.line_ids.filtered(lambda l: l.state == 'open')[:1]
            res.setdefault('km_in', line.vehicle_id.odometer or line.km_out)
        return res

    def action_confirm(self):
        self.ensure_one()
        c = self.contract_id
        if c.state != 'active' or not self.line_id:
            raise UserError(_('This contract has no vehicle with the customer.'))
        if self.km_in < self.line_id.km_out:
            raise UserError(_('Odometer in cannot be lower than odometer out (%s).', self.line_id.km_out))
        when = self.return_datetime
        if when < self.line_id.checkout_datetime:
            raise UserError(_('Return time is before the hand-over time.'))
        state = 'accident' if self.damage_found and self.vehicle_state == 'available' else self.vehicle_state
        self.line_id._close(when, self.km_in, self.fuel_in, self.notes, self.photo_ids.ids, state)
        # rent up to the planned return (or the actual return if earlier), then late fee
        if c.billing_mode == 'periodic':
            c._bill_periodic_until(min(when, c.date_end))
        else:
            c._bill_rental(min(when, c.date_end))
        if when > c.date_end:
            c._bill_late_return(when)
        c._bill_extra_km(when)
        if self.damage_found:
            incident = self.env['sawa.rental.incident'].create({
                'vehicle_id': self.line_id.vehicle_id.id, 'contract_id': c.id, 'date': when,
                'incident_type': 'damage', 'fault': 'customer' if self.damage_charge else 'unknown',
                'description': self.damage_description or _('Damage found on return'),
                'customer_share': self.damage_charge, 'photo_ids': [(6, 0, self.photo_ids.ids)],
            })
            if self.damage_charge:
                incident.action_charge_customer()
        hold = c.company_id.rental_deposit_hold_days or 0
        c.write({
            'state': 'returned', 'date_returned': when,
            'deposit_release_date': fields.Date.context_today(self) + timedelta(days=hold),
        })
        c.message_post(body=_('Vehicle returned at %(km)s km, fuel %(f)s/8.', km=self.km_in, f=self.fuel_in))
        if self.create_invoice:
            moves = c._create_invoice()
            if moves:
                return c._action_open_invoices(moves)
        return c._open_form()
