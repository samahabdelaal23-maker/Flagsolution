from odoo import api, fields, models


class GymMeasurement(models.Model):
    _name = 'gym.measurement'
    _description = 'Body Measurement'
    _order = 'date desc'

    member_id = fields.Many2one('res.partner', required=True, domain=[('gym_member', '=', True)])
    date = fields.Date(default=fields.Date.context_today, required=True)
    weight = fields.Float('Weight (kg)')
    height = fields.Float('Height (cm)')
    bmi = fields.Float('BMI', compute='_compute_bmi', store=True, digits=(16, 1))
    body_fat = fields.Float('Body Fat %')
    muscle_mass = fields.Float('Muscle Mass (kg)')
    waist = fields.Float('Waist (cm)')
    chest = fields.Float('Chest (cm)')
    notes = fields.Text()

    @api.depends('weight', 'height')
    def _compute_bmi(self):
        for r in self:
            r.bmi = r.weight / ((r.height / 100.0) ** 2) if r.weight and r.height else 0.0


class GymLocker(models.Model):
    _name = 'gym.locker'
    _description = 'Locker'
    _order = 'name'

    name = fields.Char('Number', required=True)
    area = fields.Selection([('men', 'Men'), ('women', 'Women'), ('mixed', 'Mixed')], default='mixed')
    state = fields.Selection([('free', 'Free'), ('rented', 'Rented'), ('maintenance', 'Maintenance')],
                             default='free', required=True)
    member_id = fields.Many2one('res.partner', domain=[('gym_member', '=', True)])
    date_to = fields.Date('Rented Until')

    @api.onchange('member_id')
    def _onchange_member(self):
        self.state = 'rented' if self.member_id else 'free'

    @api.model
    def _cron_release(self):
        self.search([('state', '=', 'rented'), ('date_to', '<', fields.Date.context_today(self))]).write(
            {'state': 'free', 'member_id': False, 'date_to': False})
