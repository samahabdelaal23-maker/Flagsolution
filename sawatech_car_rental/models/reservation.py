from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .common import CONTRACT_TYPES, billable_days


class RentalReservation(models.Model):
    _name = 'sawa.rental.reservation'
    _description = 'Rental Reservation'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_from desc, id desc'

    name = fields.Char(default=lambda s: _('New'), copy=False, readonly=True)
    state = fields.Selection([
        ('draft', 'Draft'), ('confirmed', 'Confirmed'), ('converted', 'Contract Created'),
        ('no_show', 'No Show'), ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    partner_id = fields.Many2one('res.partner', string='Customer', required=True, tracking=True)
    phone = fields.Char(related='partner_id.phone', readonly=False)
    branch_id = fields.Many2one('sawa.rental.branch', string='Pick-up Branch')
    return_branch_id = fields.Many2one('sawa.rental.branch', string='Return Branch')
    category_id = fields.Many2one('sawa.rental.category', string='Category', required=True, tracking=True)
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle', tracking=True,
                                 domain="[('rental_ok', '=', True), ('rental_category_id', '=', category_id),"
                                        " ('rental_state', 'not in', ('sold', 'out_of_service'))]")
    contract_type = fields.Selection(CONTRACT_TYPES, default='daily', required=True)
    date_from = fields.Datetime('Pick-up', required=True, default=fields.Datetime.now, tracking=True)
    date_to = fields.Datetime('Return', required=True, tracking=True,
                              default=lambda s: fields.Datetime.now() + timedelta(days=1))
    days = fields.Integer(compute='_compute_estimate')
    estimated_amount = fields.Monetary(compute='_compute_estimate', string='Estimated Rental')
    source = fields.Selection([('walk_in', 'Walk-in'), ('phone', 'Phone'), ('whatsapp', 'WhatsApp'),
                               ('website', 'Website'), ('corporate', 'Corporate')], default='walk_in')
    contract_id = fields.Many2one('sawa.rental.contract', readonly=True, copy=False)
    notes = fields.Text()

    @api.depends('date_from', 'date_to', 'category_id', 'contract_type')
    def _compute_estimate(self):
        grace = self.env.company.rental_grace_minutes
        for r in self:
            if r.date_from and r.date_to and r.date_to > r.date_from and r.category_id:
                r.days = billable_days(r.date_from, r.date_to, grace)
                r.estimated_amount = r.days * r.category_id._daily_rate_for(r.contract_type)
            else:
                r.days = 0
                r.estimated_amount = 0.0

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for r in self:
            if r.date_to <= r.date_from:
                raise ValidationError(_('Return must be after pick-up.'))

    @api.onchange('vehicle_id')
    def _onchange_vehicle(self):
        if self.vehicle_id.rental_category_id:
            self.category_id = self.vehicle_id.rental_category_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('sawa.rental.reservation') or _('New')
        return super().create(vals_list)

    # ------------------------------------------------------------ availability
    def _overlapping_domain(self, model):
        self.ensure_one()
        if model == 'reservation':
            return [('id', '!=', self.id), ('state', '=', 'confirmed'),
                    ('date_from', '<', self.date_to), ('date_to', '>', self.date_from)]
        return [('state', '=', 'active'), ('date_start', '<', self.date_to), ('date_end', '>', self.date_from)]

    def _check_availability(self):
        Res = self.env['sawa.rental.reservation']
        Contract = self.env['sawa.rental.contract']
        for r in self:
            if r.vehicle_id:
                if r.vehicle_id.rental_state in ('sold', 'out_of_service'):
                    raise UserError(_('%s is not available for rent.', r.vehicle_id.display_name))
                if Res.search_count(r._overlapping_domain('reservation') + [('vehicle_id', '=', r.vehicle_id.id)]):
                    raise UserError(_('%s is already reserved for these dates.', r.vehicle_id.display_name))
                busy = Contract.search(r._overlapping_domain('contract') + [('vehicle_id', '=', r.vehicle_id.id)], limit=1)
                if busy:
                    raise UserError(_('%s is on rent under %s until %s.', r.vehicle_id.display_name,
                                      busy.name, fields.Datetime.to_string(busy.date_end)))
            fleet = r.category_id.vehicle_count
            taken = Res.search_count(r._overlapping_domain('reservation') + [('category_id', '=', r.category_id.id)])
            taken += Contract.search_count(r._overlapping_domain('contract') + [('category_id', '=', r.category_id.id)])
            if fleet and taken >= fleet:
                raise UserError(_('No %s vehicles are free for these dates (%s of %s booked).',
                                  r.category_id.name, taken, fleet))

    # ----------------------------------------------------------------- actions
    def action_confirm(self):
        for r in self:
            if r.partner_id.rental_blacklisted:
                raise UserError(_('%s is blacklisted: %s', r.partner_id.name, r.partner_id.rental_blacklist_reason or ''))
        self._check_availability()
        self.write({'state': 'confirmed'})

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_no_show(self):
        self.write({'state': 'no_show'})

    def action_reset_draft(self):
        self.write({'state': 'draft'})

    def action_create_contract(self):
        self.ensure_one()
        if self.state != 'confirmed':
            raise UserError(_('Confirm the reservation first.'))
        contract = self.env['sawa.rental.contract'].create({
            'partner_id': self.partner_id.id,
            'reservation_id': self.id,
            'branch_id': self.branch_id.id,
            'return_branch_id': (self.return_branch_id or self.branch_id).id,
            'category_id': self.category_id.id,
            'contract_type': self.contract_type,
            'date_start': max(self.date_from, fields.Datetime.now()),
            'date_end': self.date_to,
            'checkout_vehicle_id': self.vehicle_id.id,
        })
        self.write({'state': 'converted', 'contract_id': contract.id})
        return contract._open_form()

    def action_open_contract(self):
        self.ensure_one()
        return self.contract_id._open_form()

    @api.model
    def _cron_no_show(self):
        limit = fields.Datetime.now() - timedelta(hours=24)
        self.search([('state', '=', 'confirmed'), ('date_from', '<', limit)]).action_no_show()
