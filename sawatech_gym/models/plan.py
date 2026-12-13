from dateutil.relativedelta import relativedelta

from odoo import fields, models


class GymPlan(models.Model):
    _name = 'gym.plan'
    _description = 'Membership Plan'
    _order = 'sequence, price'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    color = fields.Integer()
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    duration_value = fields.Integer('Duration', default=1, required=True)
    duration_unit = fields.Selection([('day', 'Days'), ('week', 'Weeks'), ('month', 'Months'), ('year', 'Years')],
                                     default='month', required=True)
    price = fields.Monetary(required=True)
    visits = fields.Integer('Visits Included', help='0 = unlimited')
    includes_classes = fields.Boolean('Group Classes Included', default=True)
    freeze_days = fields.Integer('Freeze Days Allowed')
    transferable = fields.Boolean()
    access_from = fields.Float('Access From', default=0.0, help='Hour of day, e.g. 6.5 = 06:30')
    access_to = fields.Float('Access Until', default=24.0)
    gender = fields.Selection([('all', 'Everyone'), ('male', 'Men'), ('female', 'Women')], default='all',
                              required=True)
    plan_kind = fields.Selection([('standard', 'Standard'), ('student', 'Student'), ('family', 'Family'),
                                  ('corporate', 'Corporate'), ('offer', 'Offer')], default='standard')
    description = fields.Text(translate=True)
    membership_count = fields.Integer(compute='_compute_membership_count')

    def _compute_membership_count(self):
        data = {g['plan_id'][0]: g['plan_id_count'] for g in self.env['gym.membership'].read_group(
            [('plan_id', 'in', self.ids), ('state', '=', 'active')], ['plan_id'], ['plan_id'])}
        for plan in self:
            plan.membership_count = data.get(plan.id, 0)

    def _end_date(self, start):
        self.ensure_one()
        delta = {'day': relativedelta(days=self.duration_value), 'week': relativedelta(weeks=self.duration_value),
                 'month': relativedelta(months=self.duration_value), 'year': relativedelta(years=self.duration_value)}
        return start + delta[self.duration_unit] - relativedelta(days=1)
