from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

WEEKDAYS = [('5', 'Saturday'), ('6', 'Sunday'), ('0', 'Monday'), ('1', 'Tuesday'), ('2', 'Wednesday'),
            ('3', 'Thursday'), ('4', 'Friday')]
MUSCLES = [('chest', 'Chest'), ('back', 'Back'), ('shoulders', 'Shoulders'), ('arms', 'Arms'), ('legs', 'Legs'),
           ('glutes', 'Glutes'), ('core', 'Core / Abs'), ('cardio', 'Cardio'), ('full', 'Full Body'),
           ('mobility', 'Stretching / Mobility')]
GOALS = [('weight_loss', 'Weight Loss'), ('muscle', 'Muscle Gain'), ('fitness', 'General Fitness'),
         ('strength', 'Strength'), ('endurance', 'Endurance'), ('rehab', 'Rehab / Seniors')]
LEVELS = [('beginner', 'Beginner'), ('intermediate', 'Intermediate'), ('advanced', 'Advanced')]


class GymMachine(models.Model):
    _name = 'gym.machine'
    _description = 'Gym Machine / Equipment'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(required=True, tracking=True)
    code = fields.Char('Serial / Tag')
    kind = fields.Selection([('cardio', 'Cardio'), ('strength', 'Strength Machine'), ('free', 'Free Weights'),
                             ('functional', 'Functional'), ('other', 'Other')], default='strength', required=True)
    zone = fields.Char('Zone / Area')
    image_128 = fields.Image(max_width=128, max_height=128)
    state = fields.Selection([('working', 'Working'), ('maintenance', 'Under Maintenance'),
                              ('broken', 'Out of Order')], default='working', required=True, tracking=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    # fixed asset
    asset_id = fields.Many2one('sawa.asset', 'Fixed Asset', copy=False, tracking=True)
    purchase_date = fields.Date(default=fields.Date.context_today)
    purchase_value = fields.Monetary()
    useful_life_months = fields.Integer('Useful Life (months)', default=60)
    paid_from_journal_id = fields.Many2one('account.journal', 'Paid From', domain="[('type', 'in', ('bank', 'cash'))]")
    vendor_id = fields.Many2one('res.partner', 'Vendor')
    book_value = fields.Monetary(related='asset_id.book_value', string='Book Value')
    asset_state = fields.Selection(related='asset_id.state', string='Asset Status')
    exercise_ids = fields.Many2many('gym.exercise', string='Exercises')
    note = fields.Text('Maintenance Notes')
    active = fields.Boolean(default=True)

    def _asset_category(self):
        cat = self.env.ref('sawatech_gym.asset_category_gym', raise_if_not_found=False)
        if not cat:
            cat = self.env['sawa.asset.category'].search([('company_id', '=', self.env.company.id)], limit=1) or \
                self.env['sawa.asset.category'].create({'name': _('Gym Equipment')})
        return cat

    def action_register_asset(self):
        """Record the machine as a fixed asset: purchase entry + monthly depreciation."""
        for m in self.filtered(lambda r: not r.asset_id):
            if m.purchase_value <= 0:
                raise UserError(_('Enter the purchase value of %s first.', m.name))
            asset = self.env['sawa.asset'].create({
                'name': m.name, 'code': m.code, 'category_id': m._asset_category().id,
                'acquisition_date': m.purchase_date or fields.Date.context_today(m),
                'original_value': m.purchase_value, 'useful_life_months': m.useful_life_months or 60,
                'purchase_mode': 'credit' if m.vendor_id and not m.paid_from_journal_id else 'paid',
                'payment_journal_id': m.paid_from_journal_id.id, 'partner_id': m.vendor_id.id,
                'image_128': m.image_128,
            })
            asset.action_confirm()
            m.asset_id = asset

    def action_open_asset(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'sawa.asset', 'res_id': self.asset_id.id,
                'view_mode': 'form'}


class GymExercise(models.Model):
    _name = 'gym.exercise'
    _description = 'Exercise'
    _order = 'muscle, name'

    name = fields.Char(required=True, translate=True)
    muscle = fields.Selection(MUSCLES, 'Muscle Group', required=True, default='full')
    machine_ids = fields.Many2many('gym.machine', string='Machines / Equipment Needed')
    level = fields.Selection(LEVELS, default='beginner')
    default_sets = fields.Integer('Sets', default=3)
    default_reps = fields.Char('Reps / Time', default='12')
    rest_seconds = fields.Integer('Rest (sec)', default=60)
    instructions = fields.Text(translate=True)
    video_url = fields.Char('Video Link')
    image_128 = fields.Image(max_width=128, max_height=128)
    active = fields.Boolean(default=True)
    machine_ready = fields.Boolean(compute='_compute_machine_ready',
                                   help='All needed machines are working.')

    @api.depends('machine_ids.state')
    def _compute_machine_ready(self):
        for e in self:
            e.machine_ready = all(m.state == 'working' for m in e.machine_ids)


class GymWorkoutPlan(models.Model):
    _name = 'gym.workout.plan'
    _description = 'Workout Plan'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(required=True, translate=True, tracking=True)
    goal = fields.Selection(GOALS, default='fitness', required=True)
    level = fields.Selection(LEVELS, default='beginner', required=True)
    weeks = fields.Integer('Duration (weeks)', default=8, required=True)
    trainer_id = fields.Many2one('gym.trainer', 'Designed By')
    line_ids = fields.One2many('gym.workout.plan.line', 'plan_id', 'Weekly Schedule', copy=True)
    days_per_week = fields.Integer(compute='_compute_days')
    machine_ids = fields.Many2many('gym.machine', compute='_compute_days', string='Machines Used')
    member_count = fields.Integer(compute='_compute_member_count')
    description = fields.Text(translate=True)
    active = fields.Boolean(default=True)

    @api.depends('line_ids.weekday', 'line_ids.exercise_id.machine_ids')
    def _compute_days(self):
        for p in self:
            p.days_per_week = len(set(p.line_ids.mapped('weekday')))
            p.machine_ids = p.line_ids.exercise_id.machine_ids

    def _compute_member_count(self):
        data = {g['workout_plan_id'][0]: g['workout_plan_id_count'] for g in self.env['gym.membership'].read_group(
            [('workout_plan_id', 'in', self.ids), ('state', 'in', ('active', 'frozen'))],
            ['workout_plan_id'], ['workout_plan_id'])}
        for p in self:
            p.member_count = data.get(p.id, 0)


class GymWorkoutPlanLine(models.Model):
    _name = 'gym.workout.plan.line'
    _description = 'Workout Plan Exercise'
    _order = 'plan_id, day_order, sequence, id'

    plan_id = fields.Many2one('gym.workout.plan', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    weekday = fields.Selection(WEEKDAYS, 'Day', required=True, default='5')
    day_order = fields.Integer(compute='_compute_day_order', store=True)
    focus = fields.Char('Day Focus', help='e.g. Chest & Triceps')
    exercise_id = fields.Many2one('gym.exercise', required=True)
    muscle = fields.Selection(related='exercise_id.muscle')
    machine_ids = fields.Many2many(related='exercise_id.machine_ids', string='Machines')
    sets = fields.Integer(default=3)
    reps = fields.Char('Reps / Time', default='12')
    rest_seconds = fields.Integer('Rest (sec)', default=60)
    note = fields.Char()

    @api.depends('weekday')
    def _compute_day_order(self):
        order = [k for k, _v in WEEKDAYS]
        for l in self:
            l.day_order = order.index(l.weekday) if l.weekday in order else 0

    @api.onchange('exercise_id')
    def _onchange_exercise(self):
        if self.exercise_id:
            self.sets = self.exercise_id.default_sets
            self.reps = self.exercise_id.default_reps
            self.rest_seconds = self.exercise_id.rest_seconds


class GymMemberSession(models.Model):
    """One training day of a member's schedule, generated from the workout plan."""
    _name = 'gym.member.session'
    _description = 'Member Training Day'
    _order = 'date, id'

    membership_id = fields.Many2one('gym.membership', required=True, ondelete='cascade', index=True)
    member_id = fields.Many2one('res.partner', required=True, index=True)
    plan_id = fields.Many2one('gym.workout.plan', required=True)
    trainer_id = fields.Many2one('gym.trainer')
    date = fields.Date(required=True, index=True)
    weekday = fields.Selection(WEEKDAYS, 'Day')
    week = fields.Integer()
    name = fields.Char(compute='_compute_name', store=True)
    line_ids = fields.Many2many('gym.workout.plan.line', string='Exercises')
    exercises_text = fields.Text(compute='_compute_name', store=True)
    state = fields.Selection([('planned', 'Planned'), ('done', 'Done'), ('missed', 'Missed')], default='planned')

    @api.depends('line_ids', 'member_id', 'week')
    def _compute_name(self):
        for s in self:
            focus = s.line_ids[:1].focus or ', '.join(dict(MUSCLES).get(m, '') for m in set(s.line_ids.mapped('muscle')))
            s.name = '%s – %s' % (s.member_id.name or '', focus)
            s.exercises_text = '\n'.join('%s: %s × %s' % (l.exercise_id.name, l.sets, l.reps) for l in s.line_ids)

    def action_done(self):
        self.write({'state': 'done'})

    @api.model
    def _cron_mark_missed(self):
        self.search([('state', '=', 'planned'), ('date', '<', fields.Date.context_today(self))]).write(
            {'state': 'missed'})


class GymDietPlan(models.Model):
    _name = 'gym.diet.plan'
    _description = 'Diet / Nutrition Plan'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(required=True, translate=True, tracking=True)
    goal = fields.Selection(GOALS, default='weight_loss', required=True)
    calories = fields.Integer('Calories / day', compute='_compute_totals', store=True, readonly=False)
    protein = fields.Integer('Protein (g)', compute='_compute_totals', store=True, readonly=False)
    carbs = fields.Integer('Carbs (g)', compute='_compute_totals', store=True, readonly=False)
    fat = fields.Integer('Fat (g)', compute='_compute_totals', store=True, readonly=False)
    water_liters = fields.Float('Water (liters / day)', default=3.0)
    line_ids = fields.One2many('gym.diet.plan.line', 'plan_id', 'Meals', copy=True)
    trainer_id = fields.Many2one('gym.trainer', 'Prepared By')
    notes = fields.Text('Guidelines', translate=True)
    member_count = fields.Integer(compute='_compute_member_count')
    active = fields.Boolean(default=True)

    @api.depends('line_ids.calories', 'line_ids.protein', 'line_ids.carbs', 'line_ids.fat')
    def _compute_totals(self):
        for p in self:
            if p.line_ids:
                p.calories = sum(p.line_ids.mapped('calories'))
                p.protein = sum(p.line_ids.mapped('protein'))
                p.carbs = sum(p.line_ids.mapped('carbs'))
                p.fat = sum(p.line_ids.mapped('fat'))

    def _compute_member_count(self):
        data = {g['diet_plan_id'][0]: g['diet_plan_id_count'] for g in self.env['gym.membership'].read_group(
            [('diet_plan_id', 'in', self.ids), ('state', 'in', ('active', 'frozen'))], ['diet_plan_id'],
            ['diet_plan_id'])}
        for p in self:
            p.member_count = data.get(p.id, 0)


class GymDietPlanLine(models.Model):
    _name = 'gym.diet.plan.line'
    _description = 'Diet Plan Meal Item'
    _order = 'plan_id, meal_order, sequence, id'

    plan_id = fields.Many2one('gym.diet.plan', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    meal = fields.Selection([('breakfast', 'Breakfast'), ('snack1', 'Morning Snack'), ('lunch', 'Lunch'),
                             ('snack2', 'Afternoon Snack'), ('pre', 'Pre-workout'), ('post', 'Post-workout'),
                             ('dinner', 'Dinner')], required=True, default='breakfast')
    meal_order = fields.Integer(compute='_compute_meal_order', store=True)
    food = fields.Char(required=True, translate=True)
    quantity = fields.Char()
    calories = fields.Integer()
    protein = fields.Integer('Protein (g)')
    carbs = fields.Integer('Carbs (g)')
    fat = fields.Integer('Fat (g)')

    @api.depends('meal')
    def _compute_meal_order(self):
        order = [k for k, _v in self._fields['meal'].selection]
        for l in self:
            l.meal_order = order.index(l.meal) if l.meal in order else 0


class GymMembershipTraining(models.Model):
    _inherit = 'gym.membership'

    workout_plan_id = fields.Many2one('gym.workout.plan', 'Workout Plan', tracking=True)
    diet_plan_id = fields.Many2one('gym.diet.plan', 'Diet Plan', tracking=True)
    session_ids = fields.One2many('gym.member.session', 'membership_id', 'Training Schedule')
    session_count = fields.Integer(compute='_compute_session_count')

    def _compute_session_count(self):
        for m in self:
            m.session_count = len(m.session_ids)

    @api.onchange('plan_id')
    def _onchange_plan_training(self):
        if self.plan_id.workout_plan_id and not self.workout_plan_id:
            self.workout_plan_id = self.plan_id.workout_plan_id
        if self.plan_id.diet_plan_id and not self.diet_plan_id:
            self.diet_plan_id = self.plan_id.diet_plan_id

    def action_generate_schedule(self):
        """Lay the workout plan's weekly days on the calendar, from the start date for the plan's weeks
        (or until the membership ends)."""
        Session = self.env['gym.member.session']
        for m in self:
            if not m.workout_plan_id:
                raise UserError(_('Choose a workout plan for %s first.', m.member_id.name))
            today = fields.Date.context_today(m)
            kept = m.session_ids.filtered(lambda s: s.state != 'planned' or s.date < today)
            (m.session_ids - kept).unlink()
            start = max(m.date_start, today) if kept else m.date_start
            end = m.date_start + timedelta(weeks=m.workout_plan_id.weeks) - timedelta(days=1)
            if m.date_end:
                end = min(end, m.date_end)
            by_day = {}
            for line in m.workout_plan_id.line_ids:
                by_day.setdefault(line.weekday, self.env['gym.workout.plan.line'])
                by_day[line.weekday] |= line
            vals, d = [], start
            first = m.date_start
            while d <= end:
                lines = by_day.get(str(d.weekday()))
                if lines:
                    vals.append({'membership_id': m.id, 'member_id': m.member_id.id, 'plan_id': m.workout_plan_id.id,
                                 'trainer_id': m.trainer_id.id, 'date': d, 'weekday': str(d.weekday()),
                                 'week': (d - first).days // 7 + 1, 'line_ids': [(6, 0, lines.ids)]})
                d += timedelta(days=1)
            Session.create(vals)
            m.message_post(body=_('Training schedule created: %(n)s training days from %(a)s to %(b)s (%(p)s).',
                                  n=len(vals), a=start, b=end, p=m.workout_plan_id.name))
        return True

    def action_activate(self):
        res = super().action_activate()
        for m in self.filtered(lambda r: r.state == 'active' and r.workout_plan_id and not r.session_ids):
            m.action_generate_schedule()
        return res

    def action_view_schedule(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Training Schedule'), 'res_model': 'gym.member.session',
                'view_mode': 'calendar,list', 'domain': [('membership_id', '=', self.id)],
                'context': {'default_membership_id': self.id}}

    def action_print_program(self):
        return self.env.ref('sawatech_gym.report_member_program').report_action(self)


class GymPlanTraining(models.Model):
    _inherit = 'gym.plan'

    workout_plan_id = fields.Many2one('gym.workout.plan', 'Default Workout Plan')
    diet_plan_id = fields.Many2one('gym.diet.plan', 'Default Diet Plan')


class GymCheckinTraining(models.Model):
    _inherit = 'gym.checkin'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        today = fields.Date.context_today(self)
        for c in records.filtered(lambda r: r.allowed and r.member_id):
            self.env['gym.member.session'].search([('member_id', '=', c.member_id.id), ('date', '=', today),
                                                   ('state', '=', 'planned')]).write({'state': 'done'})
        return records
