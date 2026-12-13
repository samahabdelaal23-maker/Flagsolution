import math
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .common import (CONTRACT_TYPES, FUEL_LEVELS, PERIODIC_TYPES, billable_days,
                     days_between, utc_day_bounds)


class RentalContract(models.Model):
    _name = 'sawa.rental.contract'
    _description = 'Rental Contract'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_start desc, id desc'

    name = fields.Char(default=lambda s: _('New'), copy=False, readonly=True, tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'On Rent'),
        ('returned', 'Returned'),
        ('closed', 'Closed'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    user_id = fields.Many2one('res.users', string='Responsible', default=lambda s: s.env.user, tracking=True)
    branch_id = fields.Many2one('sawa.rental.branch', string='Pick-up Branch', tracking=True)
    return_branch_id = fields.Many2one('sawa.rental.branch', string='Return Branch')
    reservation_id = fields.Many2one('sawa.rental.reservation', readonly=True, copy=False)

    partner_id = fields.Many2one('res.partner', string='Customer', required=True, tracking=True)
    partner_is_company = fields.Boolean(related='partner_id.is_company')
    partner_blacklisted = fields.Boolean(related='partner_id.rental_blacklisted')
    driver_ids = fields.Many2many('res.partner', 'sawa_rental_contract_driver_rel', 'contract_id', 'partner_id',
                                  string='Authorised Drivers')

    contract_type = fields.Selection(CONTRACT_TYPES, default='daily', required=True, tracking=True)
    billing_mode = fields.Selection([('on_return', 'On Return'), ('periodic', 'Every 30 Days')],
                                    compute='_compute_billing_mode', store=True)
    category_id = fields.Many2one('sawa.rental.category', string='Category', required=True, tracking=True)
    date_start = fields.Datetime('Pick-up', required=True, default=fields.Datetime.now, tracking=True)
    date_end = fields.Datetime('Planned Return', required=True, tracking=True,
                               default=lambda s: fields.Datetime.now() + timedelta(days=1))
    date_returned = fields.Datetime('Returned On', readonly=True, copy=False, tracking=True)
    planned_days = fields.Integer(compute='_compute_planned_days')
    is_overdue = fields.Boolean(compute='_compute_is_overdue', search='_search_is_overdue', string='Overdue')
    overdue_hours = fields.Integer(compute='_compute_is_overdue')

    # pricing
    daily_rate = fields.Float('Price / Day', compute='_compute_pricing', store=True, readonly=False,
                              tracking=True, digits=(16, 6))
    km_limit_per_day = fields.Integer('Free km / Day', compute='_compute_pricing', store=True, readonly=False,
                                      help='0 = unlimited')
    extra_km_price = fields.Monetary('Extra km Price', compute='_compute_pricing', store=True, readonly=False)
    insurance_type = fields.Selection([('basic', 'Basic (included)'), ('full', 'Full Cover'),
                                       ('premium', 'Premium / Zero Excess')], default='basic', required=True)
    insurance_daily = fields.Monetary('Insurance / Day', compute='_compute_pricing', store=True, readonly=False)
    estimated_amount = fields.Monetary(compute='_compute_planned_days', string='Estimated Rental')

    # deposit
    deposit_amount = fields.Monetary('Deposit', compute='_compute_pricing', store=True, readonly=False)
    deposit_method = fields.Selection([('cash', 'Cash'), ('card_hold', 'Card Pre-authorisation'),
                                       ('cheque', 'Cheque'), ('transfer', 'Bank Transfer'),
                                       ('none', 'Waived')], default='card_hold')
    deposit_reference = fields.Char('Deposit Reference')
    deposit_state = fields.Selection([
        ('none', 'Not Taken'), ('held', 'Held'), ('refunded', 'Refunded'),
        ('partial', 'Partially Refunded'), ('forfeited', 'Fully Deducted'),
    ], default='none', tracking=True, copy=False)
    deposit_release_date = fields.Date('Deposit Release On', copy=False)
    deposit_deducted = fields.Monetary(copy=False)
    deposit_refunded = fields.Monetary(copy=False)

    # hand-over data (used when the contract is activated)
    checkout_vehicle_id = fields.Many2one(
        'fleet.vehicle', string='Vehicle to Hand Over',
        domain="[('rental_ok', '=', True), ('rental_state', 'in', ('available', 'reserved'))]")
    checkout_km = fields.Float('Odometer Out')
    checkout_fuel = fields.Selection(FUEL_LEVELS, string='Fuel Out', default='8')
    checkout_notes = fields.Text('Hand-over Notes')
    checkout_photo_ids = fields.Many2many('ir.attachment', 'sawa_rental_contract_checkout_photo_rel',
                                          'contract_id', 'attachment_id', string='Hand-over Photos')

    line_ids = fields.One2many('sawa.rental.contract.line', 'contract_id', string='Vehicles')
    vehicle_id = fields.Many2one('fleet.vehicle', compute='_compute_vehicle', store=True, string='Current Vehicle')
    vehicle_count = fields.Integer(compute='_compute_vehicle', store=True, string='Swaps')
    km_driven = fields.Float(compute='_compute_vehicle', store=True)

    charge_ids = fields.One2many('sawa.rental.charge', 'contract_id', string='Charges')
    fine_ids = fields.One2many('sawa.rental.fine', 'contract_id', string='Traffic Fines')
    incident_ids = fields.One2many('sawa.rental.incident', 'contract_id', string='Incidents')
    amendment_ids = fields.One2many('sawa.rental.amendment', 'contract_id', string='Amendments')
    invoice_ids = fields.One2many('account.move', 'rental_contract_id', string='Invoices')
    billed_until = fields.Datetime(copy=False, readonly=True)

    fine_pending_count = fields.Integer(compute='_compute_counts')
    incident_count = fields.Integer(compute='_compute_counts')
    invoice_count = fields.Integer(compute='_compute_counts')

    amount_untaxed = fields.Monetary(compute='_compute_amounts', store=True, string='Untaxed Amount')
    amount_tax = fields.Monetary(compute='_compute_amounts', store=True, string='VAT')
    amount_total = fields.Monetary(compute='_compute_amounts', store=True, string='Total')
    amount_uninvoiced = fields.Monetary(compute='_compute_amounts', store=True, string='Not Invoiced')
    amount_due = fields.Monetary(compute='_compute_amounts', store=True, string='Balance Due')

    notes = fields.Text('Internal Notes')

    _sql_constraints = [('name_company_uniq', 'unique(name, company_id)', 'Contract number must be unique.')]

    # ---------------------------------------------------------------- computes
    @api.depends('contract_type')
    def _compute_billing_mode(self):
        for c in self:
            c.billing_mode = 'periodic' if c.contract_type in PERIODIC_TYPES else 'on_return'

    @api.depends('category_id', 'contract_type', 'insurance_type')
    def _compute_pricing(self):
        for c in self:
            cat = c.category_id
            if not cat or c.state not in ('draft', False):
                # keep what is on the contract once it is running
                c.daily_rate = c.daily_rate
                c.km_limit_per_day = c.km_limit_per_day
                c.extra_km_price = c.extra_km_price
                c.insurance_daily = c.insurance_daily
                c.deposit_amount = c.deposit_amount
                continue
            c.daily_rate = cat._daily_rate_for(c.contract_type)
            c.km_limit_per_day = cat.km_per_day
            c.extra_km_price = cat.extra_km_price
            c.insurance_daily = cat._insurance_daily_for(c.insurance_type)
            c.deposit_amount = c.deposit_amount or cat.deposit_amount

    @api.depends('date_start', 'date_end', 'daily_rate', 'insurance_daily')
    def _compute_planned_days(self):
        grace = self.env.company.rental_grace_minutes
        for c in self:
            if c.date_start and c.date_end and c.date_end > c.date_start:
                c.planned_days = billable_days(c.date_start, c.date_end, grace)
            else:
                c.planned_days = 0
            c.estimated_amount = c.planned_days * ((c.daily_rate or 0.0) + (c.insurance_daily or 0.0))

    @api.depends('state', 'date_end')
    def _compute_is_overdue(self):
        now = fields.Datetime.now()
        for c in self:
            late = c.state == 'active' and c.date_end and c.date_end < now
            c.is_overdue = bool(late)
            c.overdue_hours = int((now - c.date_end).total_seconds() // 3600) if late else 0

    def _search_is_overdue(self, operator, value):
        domain = [('state', '=', 'active'), ('date_end', '<', fields.Datetime.now())]
        positive = (operator == '=' and value) or (operator == '!=' and not value)
        return domain if positive else ['!', '&'] + domain

    @api.depends('line_ids.state', 'line_ids.vehicle_id', 'line_ids.km_driven')
    def _compute_vehicle(self):
        for c in self:
            open_lines = c.line_ids.filtered(lambda l: l.state == 'open')
            last = open_lines[:1] or c.line_ids.sorted('checkout_datetime')[-1:]
            c.vehicle_id = last.vehicle_id
            c.vehicle_count = len(c.line_ids)
            c.km_driven = sum(c.line_ids.mapped('km_driven'))

    def _compute_counts(self):
        for c in self:
            c.fine_pending_count = len(c.fine_ids.filtered(lambda f: f.state in ('new', 'linked')))
            c.incident_count = len(c.incident_ids)
            c.invoice_count = len(c.invoice_ids)

    @api.depends('charge_ids.amount', 'charge_ids.tax_amount', 'charge_ids.invoiced',
                 'invoice_ids.state', 'invoice_ids.amount_residual', 'invoice_ids.amount_total')
    def _compute_amounts(self):
        for c in self:
            charges = c.charge_ids
            c.amount_untaxed = sum(charges.mapped('amount'))
            c.amount_tax = sum(charges.mapped('tax_amount'))
            c.amount_total = c.amount_untaxed + c.amount_tax
            pending = charges.filtered(lambda ch: not ch.invoiced)
            c.amount_uninvoiced = sum(pending.mapped('amount_total'))
            invoices = c.invoice_ids.filtered(lambda m: m.state != 'cancel')
            due = 0.0
            for inv in invoices:
                sign = -1 if inv.move_type == 'out_refund' else 1
                due += sign * (inv.amount_residual if inv.state == 'posted' else inv.amount_total)
            c.amount_due = due + c.amount_uninvoiced

    @api.constrains('date_start', 'date_end')
    def _check_dates(self):
        for c in self:
            if c.date_end <= c.date_start:
                raise ValidationError(_('Planned return must be after pick-up.'))

    @api.onchange('checkout_vehicle_id')
    def _onchange_checkout_vehicle(self):
        v = self.checkout_vehicle_id
        if v:
            self.checkout_km = v.odometer
            if v.rental_category_id and v.rental_category_id != self.category_id:
                self.category_id = v.rental_category_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('sawa.rental.contract') or _('New')
        return super().create(vals_list)

    def unlink(self):
        if self.filtered(lambda c: c.state not in ('draft', 'cancel')):
            raise UserError(_('Only draft or cancelled contracts can be deleted.'))
        return super().unlink()

    def _open_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
            'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current',
        }

    # ------------------------------------------------------------- eligibility
    def _drivers_to_check(self):
        self.ensure_one()
        drivers = self.driver_ids
        if not self.partner_id.is_company:
            drivers |= self.partner_id
        return drivers

    def _check_eligibility(self):
        today = fields.Date.context_today(self)
        for c in self:
            p = c.partner_id
            if p.rental_blacklisted:
                raise UserError(_('%s is blacklisted: %s', p.name, p.rental_blacklist_reason or ''))
            drivers = c._drivers_to_check()
            if not drivers:
                raise UserError(_('Add at least one authorised driver for a company customer.'))
            end_day = c.date_end.date()
            for d in drivers:
                if not d.rental_license_number:
                    raise UserError(_('Driving licence number is missing for %s.', d.name))
                if d.rental_license_expiry and d.rental_license_expiry < end_day:
                    raise UserError(_('The driving licence of %(name)s expires on %(date)s, before the planned return.',
                                      name=d.name, date=d.rental_license_expiry))
                if d.rental_id_expiry and d.rental_id_expiry < today:
                    raise UserError(_('The ID of %s has expired.', d.name))
            limit = p.commercial_partner_id.rental_credit_limit or p.rental_credit_limit
            if limit and not self.env.user.has_group('sawatech_car_rental.group_rental_manager'):
                exposure = p.commercial_partner_id.rental_amount_due + c.estimated_amount
                if exposure > limit:
                    raise UserError(_('Credit limit exceeded for %(name)s: %(exp).3f > %(lim).3f. '
                                      'A manager must approve this contract.',
                                      name=p.name, exp=exposure, lim=limit))

    # ------------------------------------------------------------- life cycle
    def action_activate(self):
        Line = self.env['sawa.rental.contract.line']
        for c in self:
            if c.state != 'draft':
                continue
            c._check_eligibility()
            v = c.checkout_vehicle_id
            if not v:
                raise UserError(_('Choose the vehicle to hand over.'))
            if v.rental_state not in ('available', 'reserved') or v.current_contract_id:
                raise UserError(_('%s is not available (%s).', v.display_name,
                                  dict(v._fields['rental_state'].selection).get(v.rental_state)))
            km_out = c.checkout_km or v.odometer
            if km_out + 0.5 < v.odometer:
                raise UserError(_('Odometer out (%(out)s) is lower than the last reading (%(last)s).',
                                  out=km_out, last=v.odometer))
            start = c.date_start if c.date_start <= fields.Datetime.now() else fields.Datetime.now()
            Line.create({
                'contract_id': c.id, 'vehicle_id': v.id, 'checkout_datetime': start,
                'km_out': km_out, 'fuel_out': c.checkout_fuel, 'checkout_notes': c.checkout_notes,
                'photo_out_ids': [(6, 0, c.checkout_photo_ids.ids)], 'daily_rate': c.daily_rate,
            })
            if km_out > v.odometer:
                v.sudo().odometer = km_out
            v._rental_set_state('rented')
            vals = {'state': 'active', 'billed_until': start, 'date_start': start}
            if c.deposit_amount and c.deposit_method != 'none':
                vals['deposit_state'] = 'held'
            c.write(vals)
            if c.reservation_id and c.reservation_id.state == 'confirmed':
                c.reservation_id.write({'state': 'converted', 'contract_id': c.id})
            c.message_post(body=_('Vehicle %(v)s handed over at %(km)s km.', v=v.display_name, km=km_out))
        return True

    def action_cancel(self):
        for c in self:
            if c.state not in ('draft',):
                raise UserError(_('Only draft contracts can be cancelled. Return the vehicle instead.'))
        self.write({'state': 'cancel'})

    def action_reset_draft(self):
        self.filtered(lambda c: c.state == 'cancel').write({'state': 'draft'})

    def _open_wizard(self, model, name):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': name, 'res_model': model,
            'view_mode': 'form', 'target': 'new',
            'context': {'default_contract_id': self.id},
        }

    def action_open_return(self):
        return self._open_wizard('sawa.rental.return.wizard', _('Return Vehicle'))

    def action_open_swap(self):
        return self._open_wizard('sawa.rental.swap.wizard', _('Swap Vehicle'))

    def action_open_extend(self):
        return self._open_wizard('sawa.rental.extend.wizard', _('Extend Contract'))

    def action_close(self):
        today = fields.Date.context_today(self)
        for c in self:
            if c.state != 'returned':
                raise UserError(_('Only returned contracts can be closed.'))
            if c.fine_pending_count and not self.env.context.get('force_close'):
                raise UserError(_('%s still has %s traffic fine(s) to settle.', c.name, c.fine_pending_count))
            if c.deposit_release_date and c.deposit_release_date > today and not self.env.context.get('force_close') \
                    and c.deposit_state == 'held':
                raise UserError(_('The deposit hold period ends on %s (waiting for late traffic fines).',
                                  c.deposit_release_date))
            vals = {'state': 'closed'}
            if c.deposit_state == 'held':
                deducted = min(c.deposit_amount, max(c.amount_due, 0.0))
                refunded = c.deposit_amount - deducted
                vals.update(deposit_deducted=deducted, deposit_refunded=refunded,
                            deposit_state='refunded' if not deducted else ('forfeited' if not refunded else 'partial'))
                c.message_post(body=_('Deposit settled: %(ded).3f deducted against the balance, %(ref).3f to refund '
                                      'to the customer.', ded=deducted, ref=refunded))
            c.write(vals)
        return True

    def action_force_close(self):
        return self.with_context(force_close=True).action_close()

    # ----------------------------------------------------------------- billing
    def _rate_amount(self, dt_from, dt_to, rate_field='daily_rate'):
        """Time-weighted price of the vehicles used between two datetimes."""
        self.ensure_one()
        total = 0.0
        for line in self.line_ids:
            start = max(dt_from, line.checkout_datetime)
            end = min(dt_to, line.checkin_datetime or dt_to)
            if end > start:
                total += days_between(start, end) * line[rate_field]
        return total

    def _vehicle_at(self, when):
        self.ensure_one()
        for line in self.line_ids.sorted('checkout_datetime', reverse=True):
            if line.checkout_datetime <= when:
                return line.vehicle_id
        return self.vehicle_id

    def _add_charge(self, charge_type, name, quantity, price_unit, **extra):
        self.ensure_one()
        if not quantity or not price_unit:
            return self.env['sawa.rental.charge']
        vals = {
            'contract_id': self.id, 'charge_type': charge_type, 'name': name,
            'quantity': quantity, 'price_unit': price_unit,
            'date': fields.Date.context_today(self),
        }
        vals.update(extra)
        if 'vehicle_id' not in vals:
            vals['vehicle_id'] = self.vehicle_id.id
        return self.env['sawa.rental.charge'].create(vals)

    def _bill_rental(self, end, exact=False):
        """Bill rent (and insurance) from billed_until to `end`."""
        self.ensure_one()
        start = self.billed_until or self.date_start
        if end <= start:
            return
        exact_days = days_between(start, end)
        amount = self._rate_amount(start, end)
        if exact:
            days = round(exact_days, 2)
        else:
            days = billable_days(start, end, self.company_id.rental_grace_minutes)
        label = _('Rent %(a)s → %(b)s', a=fields.Date.to_string(start.date()), b=fields.Date.to_string(end.date()))
        vehicle = self._vehicle_at(end - timedelta(seconds=1))
        insurance = _('%s insurance', dict(self._fields['insurance_type'].selection)[self.insurance_type])
        if exact:
            # one line per period so monthly prices stay exact (400.000, not 30 x 13.333)
            self._add_charge('rental', _('%(l)s (%(d)s days)', l=label, d=days), 1, amount, vehicle_id=vehicle.id)
            if self.insurance_daily:
                self._add_charge('insurance', _('%(l)s (%(d)s days)', l=insurance, d=days), 1,
                                 self.insurance_daily * exact_days, vehicle_id=vehicle.id)
        else:
            unit = amount / exact_days if exact_days else self.daily_rate
            self._add_charge('rental', label, days, unit, vehicle_id=vehicle.id)
            if self.insurance_daily:
                self._add_charge('insurance', insurance, days, self.insurance_daily, vehicle_id=vehicle.id)
        self.billed_until = end

    def _bill_late_return(self, returned):
        self.ensure_one()
        company = self.company_id
        late_minutes = (returned - self.date_end).total_seconds() / 60.0
        if late_minutes <= (company.rental_grace_minutes or 0):
            return 0
        hours = math.ceil(late_minutes / 60.0)
        last = self.line_ids.sorted('checkout_datetime')[-1:]
        rate = last.daily_rate or self.daily_rate
        hourly = self.category_id.hourly_late_price or (rate / 6.0)
        if hours >= (company.rental_late_full_day_hours or 4) or hours * hourly >= rate:
            days = math.ceil(hours / 24.0)
            self._add_charge('late_return', _('Late return: %s day(s)', days), days, rate + (self.insurance_daily or 0.0))
            return days
        self._add_charge('late_return', _('Late return: %s hour(s)', hours), hours, hourly)
        return 0

    def _bill_extra_km(self, returned):
        self.ensure_one()
        if not self.km_limit_per_day or not self.extra_km_price:
            return
        days = billable_days(self.date_start, returned, self.company_id.rental_grace_minutes)
        allowed = days * self.km_limit_per_day
        extra = self.km_driven - allowed
        if extra > 0:
            self._add_charge('extra_km', _('Extra km: %(d)s driven, %(a)s included', d=int(self.km_driven), a=allowed),
                             round(extra), self.extra_km_price)

    def _create_invoice(self):
        """Invoice every charge not yet invoiced. Returns the invoices."""
        moves = self.env['account.move']
        for c in self:
            charges = c.charge_ids.filtered(lambda ch: not ch.invoiced)
            if not charges:
                continue
            company = c.company_id
            product = company.rental_product_id
            lines = []
            for ch in charges:
                taxes = company.rental_tax_id if ch.taxable and company.rental_tax_id else self.env['account.tax']
                line = {
                    'name': '%s – %s' % (c.name, ch.name) + (' [%s]' % ch.vehicle_id.license_plate
                                                              if ch.vehicle_id.license_plate else ''),
                    'quantity': ch.quantity, 'price_unit': ch.price_unit,
                    'tax_ids': [(6, 0, taxes.ids)],
                }
                if product:
                    line['product_id'] = product.id
                lines.append((0, 0, line))
            move = self.env['account.move'].with_company(company).create({
                'move_type': 'out_invoice', 'partner_id': c.partner_id.commercial_partner_id.id,
                'invoice_origin': c.name, 'rental_contract_id': c.id, 'invoice_line_ids': lines,
                'ref': c.name,
            })
            charges.write({'invoice_id': move.id})
            moves |= move
        return moves

    def action_create_invoice(self):
        moves = self._create_invoice()
        if not moves:
            raise UserError(_('There are no charges to invoice.'))
        return self._action_open_invoices(moves)

    def _action_open_invoices(self, moves):
        action = self.env['ir.actions.act_window']._for_xml_id('account.action_move_out_invoice_type')
        if len(moves) == 1:
            action.update(views=[(self.env.ref('account.view_move_form').id, 'form')], res_id=moves.id)
        else:
            action['domain'] = [('id', 'in', moves.ids)]
        return action

    def action_view_invoices(self):
        self.ensure_one()
        return self._action_open_invoices(self.invoice_ids)

    def action_view_fines(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('sawatech_car_rental.action_rental_fine')
        action.update(domain=[('contract_id', '=', self.id)], context={'default_contract_id': self.id})
        return action

    def action_view_incidents(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('sawatech_car_rental.action_rental_incident')
        action.update(domain=[('contract_id', '=', self.id)],
                      context={'default_contract_id': self.id, 'default_vehicle_id': self.vehicle_id.id})
        return action

    def action_add_charge(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _('Add Charge'), 'res_model': 'sawa.rental.charge',
            'view_mode': 'form', 'target': 'new',
            'context': {'default_contract_id': self.id, 'default_vehicle_id': self.vehicle_id.id,
                        'default_charge_type': 'other'},
        }

    def _log_amendment(self, amendment_type, description, old='', new=''):
        self.ensure_one()
        self.env['sawa.rental.amendment'].create({
            'contract_id': self.id, 'amendment_type': amendment_type, 'description': description,
            'old_value': old, 'new_value': new,
        })

    # ------------------------------------------------------------------- crons
    @api.model
    def _cron_periodic_billing(self):
        now = fields.Datetime.now()
        for c in self.search([('state', '=', 'active'), ('billing_mode', '=', 'periodic')]):
            start = c.billed_until or c.date_start
            billed = False
            while start + timedelta(days=30) <= now:
                c._bill_rental(start + timedelta(days=30), exact=True)
                start = c.billed_until
                billed = True
            if billed and c.company_id.rental_auto_invoice_periodic:
                c._create_invoice()

    def _schedule_once(self, summary, note, user):
        for rec in self:
            if not rec.activity_ids.filtered(lambda a: a.summary == summary):
                rec.activity_schedule('mail.mail_activity_data_todo', summary=summary, note=note,
                                      user_id=(user or rec.env.user).id)

    @api.model
    def _cron_alerts(self):
        today = fields.Date.context_today(self)
        for c in self.search([('is_overdue', '=', True)]):
            c._schedule_once(_('Overdue return'), _('Vehicle %s was due back on %s.', c.vehicle_id.display_name,
                                                     fields.Datetime.to_string(c.date_end)),
                             c.branch_id.manager_id or c.user_id)
        for c in self.search([('state', '=', 'returned'), ('deposit_state', '=', 'held'),
                              ('deposit_release_date', '<=', today)]):
            c._schedule_once(_('Release deposit'), _('Hold period ended: settle the deposit and close.'),
                             c.user_id)
        Vehicle = self.env['fleet.vehicle']
        for v in Vehicle.search([('rental_doc_alert', '=', True), ('rental_state', '!=', 'sold')]):
            if not v.activity_ids.filtered(lambda a: a.summary == _('Renew documents')):
                v.activity_schedule('mail.mail_activity_data_todo', summary=_('Renew documents'),
                                    note=_('Registration: %s – Insurance: %s',
                                           v.registration_expiry or '-', v.insurance_expiry or '-'),
                                    user_id=(v.manager_id or self.env.user).id)
        for v in Vehicle.search([('rental_ok', '=', True), ('next_service_km', '>', 0)]):
            if v.rental_service_due and not v.activity_ids.filtered(lambda a: a.summary == _('Service due')):
                v.activity_schedule('mail.mail_activity_data_todo', summary=_('Service due'),
                                    note=_('Odometer %s km, service planned at %s km.', v.odometer, v.next_service_km),
                                    user_id=(v.manager_id or self.env.user).id)

    # --------------------------------------------------------------- dashboard
    @api.model
    def get_dashboard_data(self):
        env = self.env
        now = fields.Datetime.now()
        today = fields.Date.context_today(self)
        day_start, day_end = utc_day_bounds(env, today)
        tomorrow_end = day_end + timedelta(days=1)
        month_start = today.replace(day=1)
        prev_month_start = (month_start - timedelta(days=1)).replace(day=1)
        dt = fields.Datetime.to_string
        Vehicle = env['fleet.vehicle']
        Charge = env['sawa.rental.charge']
        Fine = env['sawa.rental.fine']
        Res = env['sawa.rental.reservation']

        vdom = [('rental_ok', '=', True)]
        states = dict(Vehicle._fields['rental_state'].selection)
        by_state = {g['rental_state']: g['rental_state_count']
                    for g in Vehicle.read_group(vdom, ['rental_state'], ['rental_state'])}
        fleet_total = sum(v for k, v in by_state.items() if k not in ('sold',))
        usable = sum(v for k, v in by_state.items() if k not in ('sold', 'out_of_service'))
        rented = by_state.get('rented', 0)

        def revenue(d_from, d_to=None):
            dom = [('date', '>=', d_from)] + ([('date', '<', d_to)] if d_to else [])
            return sum(g['amount'] for g in Charge.read_group(dom, ['amount:sum'], []))

        rev_month = revenue(month_start)
        rev_prev = revenue(prev_month_start, month_start)
        overdue = self.search([('is_overdue', '=', True)], order='date_end asc')
        returns_dom = [('state', '=', 'active'), ('date_end', '>=', dt(now)), ('date_end', '<', dt(tomorrow_end))]
        returns = self.search(returns_dom, order='date_end asc', limit=8)
        pickups_dom = [('state', '=', 'confirmed'), ('date_from', '>=', dt(day_start)), ('date_from', '<', dt(day_end))]
        fines_dom = [('state', 'in', ('new', 'linked'))]
        fines_open = Fine.search(fines_dom)
        held_dom = [('deposit_state', '=', 'held')]
        due_dom = [('state', 'in', ('active', 'returned', 'closed')), ('amount_due', '>', 0.001)]

        def contract_rows(records):
            return [{
                'id': r.id, 'name': r.name, 'customer': r.partner_id.display_name,
                'vehicle': r.vehicle_id.license_plate or r.vehicle_id.display_name or '',
                'date_end': dt(r.date_end), 'overdue_hours': r.overdue_hours,
            } for r in records]

        by_cat = Charge.read_group([('date', '>=', month_start)], ['amount:sum'], ['category_id'],
                                   orderby='amount desc', limit=6)
        cur = env.company.currency_id
        win = lambda model, name, domain, views=None: {
            'res_model': model, 'name': name, 'domain': domain, 'views': views or [[False, 'list'], [False, 'form']]}
        board = [[False, 'kanban'], [False, 'list'], [False, 'form']]
        return {
            'currency': {'symbol': cur.symbol, 'position': cur.position, 'digits': cur.decimal_places},
            'fleet': {
                'total': fleet_total, 'utilisation': round(100.0 * rented / usable, 1) if usable else 0.0,
                'states': [{'key': k, 'label': states[k], 'count': by_state.get(k, 0),
                            'action': win('fleet.vehicle', states[k], vdom + [('rental_state', '=', k)], board)}
                           for k in states if k != 'sold'],
            },
            'kpis': [
                {'key': 'active', 'label': _('On Rent'), 'value': self.search_count([('state', '=', 'active')]),
                 'icon': 'fa-key', 'action': win(self._name, _('On Rent'), [('state', '=', 'active')])},
                {'key': 'overdue', 'label': _('Overdue Returns'), 'value': len(overdue), 'icon': 'fa-clock-o',
                 'alert': bool(overdue), 'action': win(self._name, _('Overdue'), [('id', 'in', overdue.ids)])},
                {'key': 'pickups', 'label': _('Pick-ups Today'), 'value': Res.search_count(pickups_dom),
                 'icon': 'fa-calendar-check-o', 'action': win(Res._name, _('Pick-ups Today'), pickups_dom)},
                {'key': 'returns', 'label': _('Returns (48h)'), 'value': self.search_count(returns_dom),
                 'icon': 'fa-undo', 'action': win(self._name, _('Due Back'), returns_dom)},
                {'key': 'revenue', 'label': _('Revenue This Month'), 'value': rev_month, 'money': True,
                 'icon': 'fa-line-chart', 'delta': round(100.0 * (rev_month - rev_prev) / rev_prev, 1) if rev_prev else None,
                 'action': win(Charge._name, _('Revenue This Month'), [('date', '>=', fields.Date.to_string(month_start))],
                               [[False, 'pivot'], [False, 'graph'], [False, 'list']])},
                {'key': 'due', 'label': _('Balance Due'), 'value': sum(self.search(due_dom).mapped('amount_due')),
                 'money': True, 'icon': 'fa-money', 'action': win(self._name, _('Balance Due'), due_dom)},
                {'key': 'fines', 'label': _('Fines to Settle'), 'value': sum(fines_open.mapped('amount')), 'money': True,
                 'sub': _('%s fine(s)', len(fines_open)), 'icon': 'fa-exclamation-triangle', 'alert': bool(fines_open),
                 'action': win(Fine._name, _('Fines to Settle'), fines_dom)},
                {'key': 'deposits', 'label': _('Deposits Held'), 'value': sum(self.search(held_dom).mapped('deposit_amount')),
                 'money': True, 'icon': 'fa-shield', 'action': win(self._name, _('Deposits Held'), held_dom)},
                {'key': 'docs', 'label': _('Documents Expiring'),
                 'value': Vehicle.search_count(vdom + [('rental_doc_alert', '=', True)]), 'icon': 'fa-id-card-o',
                 'action': win('fleet.vehicle', _('Documents Expiring'), vdom + [('rental_doc_alert', '=', True)], board)},
            ],
            'overdue': contract_rows(overdue[:8]),
            'returns': contract_rows(returns),
            'by_category': [{'name': g['category_id'][1] if g['category_id'] else _('Other'), 'amount': g['amount']}
                            for g in by_cat],
        }
