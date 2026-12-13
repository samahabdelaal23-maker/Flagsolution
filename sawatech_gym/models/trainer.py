from odoo import fields, models


class GymTrainer(models.Model):
    _name = 'gym.trainer'
    _description = 'Trainer'
    _order = 'name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    color = fields.Integer()
    phone = fields.Char()
    user_id = fields.Many2one('res.users', string='User')
    image_128 = fields.Image(max_width=128, max_height=128)
    specialties = fields.Char()
    pt_commission = fields.Float('PT Commission %', default=40.0)
    class_fee = fields.Float('Fee per Class')
    session_ids = fields.One2many('gym.pt.session', 'trainer_id')
    class_ids = fields.One2many('gym.class', 'trainer_id')
