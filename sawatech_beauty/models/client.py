from odoo import _, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    beauty_staff_id = fields.Many2one('beauty.staff', string='Preferred Staff')
    beauty_birthdate = fields.Date('Birthday')
    beauty_source = fields.Selection([('walk_in', 'Walk-in'), ('instagram', 'Instagram'), ('referral', 'Referral'),
                                      ('google', 'Google'), ('other', 'Other')], string='Found us via')
    beauty_warning = fields.Text('Warnings (products / treatments to avoid)')
    beauty_color_formula = fields.Text('Colour Formula')
    beauty_notes = fields.Text('Stylist Notes')
    beauty_appointment_ids = fields.One2many('beauty.appointment', 'partner_id')
    beauty_visit_count = fields.Integer(compute='_compute_beauty_visits')

    def _compute_beauty_visits(self):
        for p in self:
            p.beauty_visit_count = len(p.beauty_appointment_ids.filtered(lambda a: a.state == 'done'))

    def action_beauty_appointments(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Appointments'), 'res_model': 'beauty.appointment',
                'view_mode': 'list,form', 'domain': [('partner_id', '=', self.id)],
                'context': {'default_partner_id': self.id}}
