from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class GymClassType(models.Model):
    _name = 'gym.class.type'
    _description = 'Class Type'

    name = fields.Char(required=True, translate=True)
    color = fields.Integer()
    description = fields.Text()


class GymClass(models.Model):
    _name = 'gym.class'
    _description = 'Group Class'
    _order = 'start'

    name = fields.Char(compute='_compute_name', store=True)
    type_id = fields.Many2one('gym.class.type', required=True)
    trainer_id = fields.Many2one('gym.trainer')
    room = fields.Char()
    start = fields.Datetime(required=True)
    duration = fields.Float('Duration (h)', default=1.0)
    stop = fields.Datetime(compute='_compute_stop', store=True)
    capacity = fields.Integer(default=20)
    gender = fields.Selection([('mixed', 'Mixed'), ('male', 'Men'), ('female', 'Women')], default='mixed')
    booking_required = fields.Boolean(default=True)
    booking_ids = fields.One2many('gym.booking', 'class_id')
    booked_count = fields.Integer(compute='_compute_booked', store=True)
    seats_left = fields.Integer(compute='_compute_booked', store=True)
    state = fields.Selection([('scheduled', 'Scheduled'), ('done', 'Done'), ('cancel', 'Cancelled')],
                             default='scheduled')
    color = fields.Integer(related='type_id.color')

    @api.depends('type_id', 'trainer_id')
    def _compute_name(self):
        for c in self:
            c.name = '%s%s' % (c.type_id.name or '', (' – %s' % c.trainer_id.name) if c.trainer_id else '')

    @api.depends('start', 'duration')
    def _compute_stop(self):
        for c in self:
            c.stop = c.start + timedelta(hours=c.duration or 1.0) if c.start else False

    @api.depends('booking_ids.state', 'capacity')
    def _compute_booked(self):
        for c in self:
            c.booked_count = len(c.booking_ids.filtered(lambda b: b.state in ('booked', 'attended')))
            c.seats_left = max(c.capacity - c.booked_count, 0)

    def action_done(self):
        for c in self:
            c.booking_ids.filtered(lambda b: b.state == 'booked').write({'state': 'no_show'})
        self.write({'state': 'done'})

    def action_cancel(self):
        self.booking_ids.write({'state': 'cancel'})
        self.write({'state': 'cancel'})

    def action_repeat_week(self):
        """Copy this class to the same time next week."""
        for c in self:
            c.copy({'start': c.start + timedelta(days=7), 'state': 'scheduled'})


class GymBooking(models.Model):
    _name = 'gym.booking'
    _description = 'Class Booking'
    _order = 'id desc'

    class_id = fields.Many2one('gym.class', required=True, ondelete='cascade')
    member_id = fields.Many2one('res.partner', required=True, domain=[('gym_member', '=', True)])
    start = fields.Datetime(related='class_id.start', store=True)
    state = fields.Selection([('booked', 'Booked'), ('attended', 'Attended'), ('no_show', 'No Show'),
                              ('cancel', 'Cancelled')], default='booked', required=True)

    _sql_constraints = [('member_class_uniq', 'unique(class_id, member_id)', 'Member already booked in this class.')]

    @api.model_create_multi
    def create(self, vals_list):
        bookings = super().create(vals_list)
        for b in bookings:
            c = b.class_id
            if c.state != 'scheduled':
                raise UserError(_('This class is not open for booking.'))
            if c.booked_count > c.capacity:
                raise UserError(_('%s is full (%s seats).', c.name, c.capacity))
            m = b.member_id.gym_current_membership_id
            if not m or m.state != 'active' or not m.plan_id.includes_classes:
                raise UserError(_('%s has no active membership that includes classes.', b.member_id.name))
            if c.gender != 'mixed' and b.member_id.gym_gender and b.member_id.gym_gender != c.gender:
                raise UserError(_('This class is for %s only.', dict(c._fields['gender'].selection)[c.gender]))
        return bookings

    def action_attended(self):
        self.write({'state': 'attended'})

    def action_cancel(self):
        self.write({'state': 'cancel'})
