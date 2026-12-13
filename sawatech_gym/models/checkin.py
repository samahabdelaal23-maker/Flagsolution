from odoo import _, api, fields, models


class GymCheckin(models.Model):
    _name = 'gym.checkin'
    _description = 'Gym Check-in'
    _order = 'check_time desc'

    member_id = fields.Many2one('res.partner', index=True)
    code = fields.Char('Scanned Code')
    check_time = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    method = fields.Selection([('card', 'Card / QR'), ('manual', 'Manual'), ('fingerprint', 'Fingerprint')],
                              default='card')
    allowed = fields.Boolean()
    reason = fields.Char()
    membership_id = fields.Many2one('gym.membership')

    @api.model
    def _validate(self, member):
        """Return (allowed, reason, membership)."""
        m = member.gym_current_membership_id
        if not m:
            return False, _('No active membership'), m
        if m.state == 'frozen':
            return False, _('Membership is frozen'), m
        today = fields.Date.context_today(self)
        if m.date_start > today:
            return False, _('Membership starts on %s', m.date_start), m
        if m.visits_total and m.visits_used >= m.visits_total:
            return False, _('No visits left'), m
        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        hour = now.hour + now.minute / 60.0
        if not (m.plan_id.access_from <= hour <= (m.plan_id.access_to or 24)):
            return False, _('Outside allowed hours for %s', m.plan_id.name), m
        if m.payment_state == 'not_paid' and m.invoice_id and m.invoice_id.invoice_date_due \
                and m.invoice_id.invoice_date_due < today:
            return False, _('Payment overdue'), m
        return True, '', m

    @api.model
    def kiosk_checkin(self, code, method='card'):
        code = (code or '').strip()
        member = self.env['res.partner'].search(['|', ('gym_code', '=', code), ('phone', '=', code),
                                                 ('gym_member', '=', True)], limit=1)
        if not member:
            self.create({'code': code, 'allowed': False, 'reason': _('Unknown card'), 'method': method})
            return {'ok': False, 'reason': _('Unknown card: %s', code)}
        allowed, reason, m = self._validate(member)
        self.create({'member_id': member.id, 'code': code, 'allowed': allowed, 'reason': reason,
                     'membership_id': m.id, 'method': method})
        if allowed and m.visits_total:
            m.visits_used += 1
        return {
            'ok': allowed, 'reason': reason, 'name': member.name, 'id': member.id,
            'plan': m.plan_id.name or '', 'until': fields.Date.to_string(m.date_end) if m else '',
            'days_left': m.days_left if m else 0,
            'visits_left': (m.visits_left if m and m.visits_total else None),
            'image': '/web/image/res.partner/%s/avatar_128' % member.id,
            'pt_left': member.gym_pt_left,
        }
