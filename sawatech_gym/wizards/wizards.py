from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class GymFreezeWizard(models.TransientModel):
    _name = 'gym.freeze.wizard'
    _description = 'Freeze Membership'

    membership_id = fields.Many2one('gym.membership', required=True)
    days_left = fields.Integer(related='membership_id.freeze_days_left', string='Freeze Days Left')
    date_from = fields.Date(required=True, default=fields.Date.context_today)
    days = fields.Integer(required=True, default=7)
    reason = fields.Char()

    def action_confirm(self):
        m = self.membership_id
        if m.state != 'active':
            raise UserError(_('Only active memberships can be frozen.'))
        if self.days <= 0:
            raise UserError(_('Enter the number of days.'))
        if self.days > m.freeze_days_left and not self.env.user.has_group('sawatech_gym.group_gym_manager'):
            raise UserError(_('Only %s freeze days are left on this plan. A manager can override.', m.freeze_days_left))
        date_to = self.date_from + timedelta(days=self.days - 1)
        today = fields.Date.context_today(self)
        self.env['gym.freeze'].create({
            'membership_id': m.id, 'date_from': self.date_from, 'date_to': date_to, 'reason': self.reason,
            'state': 'running' if self.date_from <= today else 'planned'})
        m.date_end = m.date_end + timedelta(days=self.days)
        if self.date_from <= today:
            m.state = 'frozen'
        m.message_post(body=_('Frozen %s days from %s. New end date %s.', self.days, self.date_from, m.date_end))


class GymUpgradeWizard(models.TransientModel):
    _name = 'gym.upgrade.wizard'
    _description = 'Change Membership Plan'

    membership_id = fields.Many2one('gym.membership', required=True)
    currency_id = fields.Many2one(related='membership_id.currency_id')
    new_plan_id = fields.Many2one('gym.plan', required=True)
    credit = fields.Monetary(compute='_compute_credit', string='Credit from Current Plan')
    new_price = fields.Monetary(related='new_plan_id.price')
    to_pay = fields.Monetary(compute='_compute_credit')

    @api.depends('membership_id', 'new_plan_id')
    def _compute_credit(self):
        for w in self:
            w.credit = w.membership_id._remaining_value() if w.membership_id else 0.0
            w.to_pay = max((w.new_plan_id.price or 0.0) - w.credit, 0.0)

    def action_confirm(self):
        m = self.membership_id
        if m.state not in ('active', 'frozen'):
            raise UserError(_('Only running memberships can change plan.'))
        new = self.env['gym.membership'].create({
            'member_id': m.member_id.id, 'plan_id': self.new_plan_id.id,
            'date_start': fields.Date.context_today(self), 'previous_id': m.id,
            'credit_from_previous': self.credit,
        })
        new.action_activate()
        return {'type': 'ir.actions.act_window', 'res_model': 'gym.membership', 'res_id': new.id,
                'view_mode': 'form', 'views': [(False, 'form')]}
