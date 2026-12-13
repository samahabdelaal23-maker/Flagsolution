from odoo import _, api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    gym_member = fields.Boolean('Gym Member')
    gym_code = fields.Char('Member Card / QR', copy=False, index=True)
    gym_gender = fields.Selection([('male', 'Male'), ('female', 'Female')], string='Gender')
    gym_birthdate = fields.Date('Date of Birth')
    gym_emergency_name = fields.Char('Emergency Contact')
    gym_emergency_phone = fields.Char('Emergency Phone')
    gym_source = fields.Selection([('walk_in', 'Walk-in'), ('referral', 'Referral'), ('social', 'Social Media'),
                                   ('ad', 'Advertising'), ('corporate', 'Corporate')], string='Source')
    gym_notes = fields.Text('Trainer Notes')
    gym_membership_ids = fields.One2many('gym.membership', 'member_id', string='Memberships')
    gym_current_membership_id = fields.Many2one('gym.membership', compute='_compute_gym_status',
                                                string='Current Membership')
    gym_status = fields.Selection([('none', 'No Membership'), ('active', 'Active'), ('frozen', 'Frozen'),
                                   ('expired', 'Expired')], compute='_compute_gym_status', string='Gym Status')
    gym_valid_until = fields.Date(compute='_compute_gym_status', string='Valid Until')
    gym_checkin_count = fields.Integer(compute='_compute_gym_counts')
    gym_pt_left = fields.Integer(compute='_compute_gym_counts', string='PT Sessions Left')

    _sql_constraints = [('gym_code_uniq', 'unique(gym_code)', 'This member card is already used.')]

    @api.depends('gym_membership_ids.state', 'gym_membership_ids.date_end')
    def _compute_gym_status(self):
        for p in self:
            ms = p.gym_membership_ids
            current = ms.filtered(lambda m: m.state in ('active', 'frozen')).sorted('date_end', reverse=True)[:1]
            p.gym_current_membership_id = current
            if current:
                p.gym_status = current.state
                p.gym_valid_until = current.date_end
            elif ms.filtered(lambda m: m.state == 'expired'):
                p.gym_status = 'expired'
                p.gym_valid_until = max(ms.mapped('date_end'))
            else:
                p.gym_status = 'none'
                p.gym_valid_until = False

    def _compute_gym_counts(self):
        Checkin = self.env['gym.checkin']
        for p in self:
            p.gym_checkin_count = Checkin.search_count([('member_id', '=', p.id), ('allowed', '=', True)])
            p.gym_pt_left = sum(self.env['gym.pt.package'].search(
                [('member_id', '=', p.id), ('state', '=', 'active')]).mapped('sessions_left'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('gym_member') and not vals.get('gym_code'):
                vals['gym_code'] = self.env['ir.sequence'].next_by_code('gym.member.code')
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)
        if vals.get('gym_member'):
            for p in self.filtered(lambda r: not r.gym_code):
                p.gym_code = self.env['ir.sequence'].next_by_code('gym.member.code')
        return res

    def _gym_open(self, model, name):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': name, 'res_model': model, 'view_mode': 'list,form',
                'domain': [('member_id', '=', self.id)], 'context': {'default_member_id': self.id}}

    def action_gym_memberships(self):
        return self._gym_open('gym.membership', _('Memberships'))

    def action_gym_checkins(self):
        return self._gym_open('gym.checkin', _('Check-ins'))

    def action_gym_measurements(self):
        return self._gym_open('gym.measurement', _('Measurements'))

    def action_gym_pt(self):
        return self._gym_open('gym.pt.package', _('Personal Training'))

    def action_gym_new_membership(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'gym.membership', 'view_mode': 'form',
                'context': {'default_member_id': self.id}}
