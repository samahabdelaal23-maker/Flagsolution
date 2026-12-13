from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class GymMembership(models.Model):
    _name = 'gym.membership'
    _description = 'Membership'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'sawa.dashboard.mixin']
    _order = 'date_start desc, id desc'

    name = fields.Char(default=lambda s: _('New'), readonly=True, copy=False)
    member_id = fields.Many2one('res.partner', string='Member', required=True, tracking=True,
                                domain=[('gym_member', '=', True)])
    member_code = fields.Char(related='member_id.gym_code')
    plan_id = fields.Many2one('gym.plan', required=True, tracking=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_start = fields.Date('Start', required=True, default=fields.Date.context_today, tracking=True)
    date_end = fields.Date('End', compute='_compute_date_end', store=True, readonly=False, tracking=True)
    price = fields.Monetary(compute='_compute_price', store=True, readonly=False)
    discount = fields.Float('Discount %')
    amount = fields.Monetary(compute='_compute_amount', store=True, string='To Pay')
    visits_total = fields.Integer(compute='_compute_price', store=True, readonly=False, string='Visits Included')
    visits_used = fields.Integer(readonly=True, copy=False)
    visits_left = fields.Integer(compute='_compute_visits_left')
    freeze_ids = fields.One2many('gym.freeze', 'membership_id', string='Freezes')
    freeze_days_used = fields.Integer(compute='_compute_freeze_days')
    freeze_days_left = fields.Integer(compute='_compute_freeze_days')
    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('frozen', 'Frozen'),
                              ('expired', 'Expired'), ('cancel', 'Cancelled')], default='draft', required=True,
                             tracking=True, copy=False)
    auto_renew = fields.Boolean()
    previous_id = fields.Many2one('gym.membership', string='Renewed / Upgraded From', readonly=True, copy=False)
    credit_from_previous = fields.Monetary('Credit from Previous', readonly=True, copy=False)
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    payment_state = fields.Selection(related='invoice_id.payment_state', string='Payment')
    days_left = fields.Integer(compute='_compute_days_left')
    notes = fields.Text()

    @api.depends('plan_id', 'date_start')
    def _compute_date_end(self):
        for m in self:
            if m.plan_id and m.date_start and m.state in ('draft', False):
                m.date_end = m.plan_id._end_date(m.date_start)
            else:
                m.date_end = m.date_end

    @api.depends('plan_id')
    def _compute_price(self):
        for m in self:
            if m.plan_id and m.state in ('draft', False):
                m.price = m.plan_id.price
                m.visits_total = m.plan_id.visits
            else:
                m.price = m.price
                m.visits_total = m.visits_total

    @api.depends('price', 'discount', 'credit_from_previous')
    def _compute_amount(self):
        for m in self:
            m.amount = max(m.price * (1 - (m.discount or 0) / 100.0) - (m.credit_from_previous or 0.0), 0.0)

    @api.depends('visits_total', 'visits_used')
    def _compute_visits_left(self):
        for m in self:
            m.visits_left = max(m.visits_total - m.visits_used, 0) if m.visits_total else -1

    @api.depends('freeze_ids.days', 'freeze_ids.state', 'plan_id.freeze_days')
    def _compute_freeze_days(self):
        for m in self:
            used = sum(m.freeze_ids.filtered(lambda f: f.state != 'cancel').mapped('days'))
            m.freeze_days_used = used
            m.freeze_days_left = max((m.plan_id.freeze_days or 0) - used, 0)

    @api.depends('date_end')
    def _compute_days_left(self):
        today = fields.Date.context_today(self)
        for m in self:
            m.days_left = (m.date_end - today).days if m.date_end and m.state in ('active', 'frozen') else 0

    @api.constrains('date_start', 'date_end')
    def _check_dates(self):
        for m in self:
            if m.date_end and m.date_end < m.date_start:
                raise ValidationError(_('End date must be after the start date.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('gym.membership') or _('New')
        records = super().create(vals_list)
        records.member_id.filtered(lambda p: not p.gym_member).write({'gym_member': True})
        return records

    # ----------------------------------------------------------------- actions
    def action_activate(self):
        for m in self:
            if m.state != 'draft':
                continue
            if m.plan_id.gender != 'all' and m.member_id.gym_gender and m.member_id.gym_gender != m.plan_id.gender:
                raise UserError(_('Plan %s is for %s only.', m.plan_id.name,
                                  dict(m.plan_id._fields['gender'].selection)[m.plan_id.gender]))
            if not m.invoice_id and m.amount:
                m.invoice_id = self.env['res.company']._sawa_invoice(
                    m.member_id, [{'name': _('%(plan)s membership %(a)s → %(b)s', plan=m.plan_id.name,
                                             a=m.date_start, b=m.date_end),
                                   'quantity': 1, 'price_unit': m.amount}], m.name)
            m.state = 'active'
            if m.previous_id and m.previous_id.state in ('active', 'frozen'):
                m.previous_id.state = 'expired'
        return True

    def action_view_invoice(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': self.invoice_id.id,
                'view_mode': 'form', 'views': [(False, 'form')]}

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_renew(self):
        self.ensure_one()
        start = max(self.date_end + timedelta(days=1), fields.Date.context_today(self))
        new = self.copy({'date_start': start, 'previous_id': self.id, 'state': 'draft', 'discount': self.discount})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': new.id, 'view_mode': 'form',
                'views': [(False, 'form')]}

    def action_open_freeze(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Freeze Membership'), 'res_model': 'gym.freeze.wizard',
                'view_mode': 'form', 'target': 'new', 'context': {'default_membership_id': self.id}}

    def action_open_upgrade(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Upgrade / Change Plan'), 'res_model': 'gym.upgrade.wizard',
                'view_mode': 'form', 'target': 'new', 'context': {'default_membership_id': self.id}}

    def action_unfreeze(self):
        today = fields.Date.context_today(self)
        for m in self.filtered(lambda r: r.state == 'frozen'):
            for f in m.freeze_ids.filtered(lambda r: r.state == 'running'):
                unused = (f.date_to - today).days
                if unused > 0:
                    m.date_end -= timedelta(days=unused)
                    f.date_to = today
                f.state = 'done'
            m.state = 'active'

    def _remaining_value(self):
        """Unused value of this membership today (for upgrades)."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        total = (self.date_end - self.date_start).days + 1
        left = (self.date_end - max(today, self.date_start)).days + 1
        if total <= 0 or left <= 0:
            return 0.0
        paid = self.amount + (self.credit_from_previous or 0.0)
        return round(paid * left / total, 3)

    # ------------------------------------------------------------------- crons
    @api.model
    def _cron_daily(self):
        today = fields.Date.context_today(self)
        for f in self.env['gym.freeze'].search([('state', '=', 'running'), ('date_to', '<', today)]):
            f.state = 'done'
            if f.membership_id.state == 'frozen':
                f.membership_id.state = 'active'
        for f in self.env['gym.freeze'].search([('state', '=', 'planned'), ('date_from', '<=', today)]):
            f.state = 'running'
            f.membership_id.state = 'frozen'
        expired = self.search([('state', '=', 'active'), ('date_end', '<', today)])
        for m in expired:
            m.state = 'expired'
            if m.auto_renew:
                m.action_renew()
        soon = self.search([('state', '=', 'active'), ('date_end', '>=', today),
                            ('date_end', '<=', today + timedelta(days=7))])
        for m in soon:
            summary = _('Membership expiring')
            if not m.activity_ids.filtered(lambda a: a.summary == summary):
                m.activity_schedule('mail.mail_activity_data_call', summary=summary,
                                    note=_('Call %s to renew before %s.', m.member_id.name, m.date_end))

    # --------------------------------------------------------------- dashboard
    @api.model
    def _sawa_dashboard_data(self):
        today = fields.Date.context_today(self)
        day_start, day_end = self._sawa_day_bounds()
        dt = fields.Datetime.to_string
        month_start, prev = self._sawa_month_starts()
        states = dict(self._fields['state'].selection)
        counts = {g['state']: g['state_count'] for g in self.read_group([], ['state'], ['state'])}
        colors = {'draft': '#9aa9bd', 'active': '#22b07d', 'frozen': '#5aa9e6', 'expired': '#e2525c',
                  'cancel': '#b7c0cc'}
        Check = self.env['gym.checkin']
        chk_dom = [('check_time', '>=', dt(day_start)), ('check_time', '<', dt(day_end))]
        exp_dom = [('state', '=', 'active'), ('date_end', '>=', today), ('date_end', '<=', today + timedelta(days=7))]
        expiring = self.search(exp_dom, order='date_end', limit=8)
        cls_dom = [('start', '>=', dt(day_start)), ('start', '<', dt(day_end)), ('state', '!=', 'cancel')]
        classes = self.env['gym.class'].search(cls_dom, order='start', limit=8)
        denied = Check.search(chk_dom + [('allowed', '=', False)], order='check_time desc', limit=6)
        rev = self._sawa_invoiced_revenue(month_start) + self._sawa_pos_revenue(month_start)
        rev_prev = self._sawa_invoiced_revenue(prev, month_start) + self._sawa_pos_revenue(prev, month_start)
        members = self.env['res.partner'].search_count([('gym_member', '=', True)])
        active = counts.get('active', 0)
        return {
            'title': _('Gym'), 'subtitle': _('Members, visits and revenue at a glance'),
            'quick': [{'label': _('Check-in'), 'icon': 'fa-sign-in',
                       'action': 'sawatech_gym.action_gym_kiosk'},
                      {'label': _('New Membership'), 'icon': 'fa-id-card', 'model': 'gym.membership'},
                      {'label': _('New Member'), 'icon': 'fa-user-plus', 'model': 'res.partner',
                       'context': {'default_gym_member': True}}],
            'ring': {'value': round(100.0 * active / members, 1) if members else 0, 'label': _('Active members'),
                     'sub': _('%s of %s members', active, members)},
            'strip': [{'key': k, 'label': states[k], 'count': counts.get(k, 0), 'color': colors[k],
                       'action': self._sawa_action(self._name, states[k], [('state', '=', k)])}
                      for k in ('active', 'frozen', 'expired', 'draft')],
            'kpis': [
                {'key': 'checkins', 'label': _('Check-ins Today'), 'icon': 'fa-sign-in',
                 'value': Check.search_count(chk_dom + [('allowed', '=', True)]),
                 'action': self._sawa_action('gym.checkin', _('Check-ins Today'), chk_dom)},
                {'key': 'expiring', 'label': _('Expiring in 7 Days'), 'icon': 'fa-hourglass-half',
                 'value': self.search_count(exp_dom), 'alert': bool(expiring),
                 'action': self._sawa_action(self._name, _('Expiring Soon'), exp_dom)},
                {'key': 'classes', 'label': _('Classes Today'), 'icon': 'fa-users',
                 'value': len(self.env['gym.class'].search(cls_dom)),
                 'action': self._sawa_action('gym.class', _('Classes Today'), cls_dom)},
                {'key': 'revenue', 'label': _('Revenue This Month'), 'icon': 'fa-line-chart', 'money': True,
                 'value': rev, 'delta': self._sawa_delta(rev, rev_prev),
                 'action': self._sawa_action('account.move', _('Invoices'),
                                             [('move_type', '=', 'out_invoice'),
                                              ('invoice_date', '>=', fields.Date.to_string(month_start))])},
                {'key': 'unpaid', 'label': _('Unpaid Memberships'), 'icon': 'fa-money',
                 'value': self.search_count([('state', 'in', ('active', 'frozen')),
                                             ('payment_state', 'in', ('not_paid', 'partial'))]),
                 'action': self._sawa_action(self._name, _('Unpaid'), [('state', 'in', ('active', 'frozen')),
                                                                       ('payment_state', 'in', ('not_paid', 'partial'))])},
                {'key': 'pt', 'label': _('PT Sessions Left'), 'icon': 'fa-heartbeat',
                 'value': int(self._sawa_sum('gym.pt.package', [('state', '=', 'active')], 'sessions_left')),
                 'action': self._sawa_action('gym.pt.package', _('Active PT Packages'), [('state', '=', 'active')])},
            ],
            'lists': [
                {'title': _('Expiring soon'), 'icon': 'fa-hourglass-half', 'tone': 'danger', 'empty': _('Nobody expiring'),
                 'rows': [{'id': m.id, 'model': self._name, 'title': m.member_id.name,
                           'subtitle': '%s · %s' % (m.plan_id.name, m.member_id.phone or ''),
                           'badge': _('%s d', m.days_left), 'badge_tone': 'warning'} for m in expiring]},
                {'title': _("Today's classes"), 'icon': 'fa-calendar', 'empty': _('No classes today'),
                 'rows': [{'id': c.id, 'model': 'gym.class', 'title': c.name,
                           'subtitle': '%s · %s' % (fields.Datetime.context_timestamp(self, c.start).strftime('%H:%M'),
                                                    c.trainer_id.name or ''),
                           'badge': '%s/%s' % (c.booked_count, c.capacity),
                           'badge_tone': 'danger' if c.booked_count >= c.capacity else 'info'} for c in classes]},
                {'title': _('Refused at the door'), 'icon': 'fa-ban', 'tone': 'danger', 'empty': _('No refusals today'),
                 'rows': [{'id': c.id, 'model': 'gym.checkin', 'title': c.member_id.name or c.code,
                           'subtitle': c.reason or '', 'badge': fields.Datetime.context_timestamp(
                               self, c.check_time).strftime('%H:%M')} for c in denied]},
            ],
        }


class GymFreeze(models.Model):
    _name = 'gym.freeze'
    _description = 'Membership Freeze'
    _order = 'date_from desc'

    membership_id = fields.Many2one('gym.membership', required=True, ondelete='cascade')
    member_id = fields.Many2one(related='membership_id.member_id', store=True)
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    days = fields.Integer(compute='_compute_days', store=True)
    reason = fields.Char()
    state = fields.Selection([('planned', 'Planned'), ('running', 'Running'), ('done', 'Done'),
                              ('cancel', 'Cancelled')], default='planned', required=True)

    @api.depends('date_from', 'date_to')
    def _compute_days(self):
        for f in self:
            f.days = (f.date_to - f.date_from).days + 1 if f.date_from and f.date_to else 0
