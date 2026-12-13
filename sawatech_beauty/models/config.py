from odoo import api, fields, models


class BeautySkill(models.Model):
    _name = 'beauty.skill'
    _description = 'Skill'

    name = fields.Char(required=True, translate=True)


class BeautyResource(models.Model):
    _name = 'beauty.resource'
    _description = 'Room / Chair / Device'
    _order = 'kind, name'

    name = fields.Char(required=True)
    kind = fields.Selection([('room', 'Room'), ('chair', 'Chair / Station'), ('device', 'Device')],
                            default='chair', required=True)
    active = fields.Boolean(default=True)


class BeautyService(models.Model):
    _name = 'beauty.service'
    _description = 'Beauty Service'
    _order = 'category, sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    color = fields.Integer()
    category = fields.Selection([('hair', 'Hair'), ('nails', 'Nails'), ('skin', 'Skin / Facial'), ('laser', 'Laser'),
                                 ('makeup', 'Makeup'), ('massage', 'Massage / Spa'), ('other', 'Other')],
                                default='hair', required=True)
    duration = fields.Float('Duration (h)', default=1.0, required=True)
    buffer = fields.Integer('Cleaning Time (min)', default=10)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    price = fields.Monetary(required=True)
    senior_extra = fields.Monetary('Extra with Senior Staff')
    skill_id = fields.Many2one('beauty.skill', string='Skill Needed')
    resource_kind = fields.Selection([('none', 'Nothing'), ('room', 'Room'), ('chair', 'Chair / Station'),
                                      ('device', 'Device')], default='chair', string='Needs')
    resource_ids = fields.Many2many('beauty.resource', string='Allowed Rooms / Devices')
    needs_consent = fields.Boolean('Consent Form Required')
    consent_questions = fields.Text()
    description = fields.Text()


class BeautyStaff(models.Model):
    _name = 'beauty.staff'
    _description = 'Staff Member'
    _order = 'name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    user_id = fields.Many2one('res.users')
    color = fields.Integer()
    image_128 = fields.Image(max_width=128, max_height=128)
    phone = fields.Char()
    skill_ids = fields.Many2many('beauty.skill', string='Skills')
    level = fields.Selection([('junior', 'Junior'), ('senior', 'Senior'), ('expert', 'Expert')], default='senior',
                             required=True)
    commission = fields.Float('Commission %', default=10.0)
    work_from = fields.Float(default=10.0)
    work_to = fields.Float(default=22.0)
    day_off = fields.Selection([('0', 'Monday'), ('1', 'Tuesday'), ('2', 'Wednesday'), ('3', 'Thursday'),
                                ('4', 'Friday'), ('5', 'Saturday'), ('6', 'Sunday')], string='Weekly Day Off')
    leave_ids = fields.One2many('beauty.staff.leave', 'staff_id')


class BeautyStaffLeave(models.Model):
    _name = 'beauty.staff.leave'
    _description = 'Staff Leave'

    staff_id = fields.Many2one('beauty.staff', required=True, ondelete='cascade')
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    reason = fields.Char()
