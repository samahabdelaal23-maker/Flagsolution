from odoo import _, api, fields, models
from odoo.exceptions import UserError


class GymPtPackage(models.Model):
    _name = 'gym.pt.package'
    _description = 'Personal Training Package'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(default=lambda s: _('New'), readonly=True, copy=False)
    member_id = fields.Many2one('res.partner', required=True, domain=[('gym_member', '=', True)], tracking=True)
    trainer_id = fields.Many2one('gym.trainer', required=True, tracking=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    sessions_total = fields.Integer('Sessions', required=True, default=10)
    sessions_used = fields.Integer(compute='_compute_used', store=True)
    sessions_left = fields.Integer(compute='_compute_used', store=True)
    price = fields.Monetary(required=True)
    date_expiry = fields.Date('Valid Until')
    session_ids = fields.One2many('gym.pt.session', 'package_id')
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('finished', 'Finished'),
                              ('expired', 'Expired')], default='draft', tracking=True)

    @api.depends('session_ids.state', 'sessions_total')
    def _compute_used(self):
        for p in self:
            p.sessions_used = len(p.session_ids.filtered(lambda s: s.state == 'done'))
            p.sessions_left = max(p.sessions_total - p.sessions_used, 0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('gym.pt.package') or _('New')
        return super().create(vals_list)

    def action_activate(self):
        for p in self.filtered(lambda r: r.state == 'draft'):
            if p.price and not p.invoice_id:
                p.invoice_id = self.env['res.company']._sawa_invoice(
                    p.member_id, [{'name': _('Personal training: %s sessions with %s', p.sessions_total,
                                             p.trainer_id.name), 'quantity': 1, 'price_unit': p.price}], p.name)
            p.state = 'active'

    def action_log_session(self):
        self.ensure_one()
        if self.state != 'active' or not self.sessions_left:
            raise UserError(_('No sessions left on this package.'))
        self.env['gym.pt.session'].create({'package_id': self.id, 'trainer_id': self.trainer_id.id})
        if not self.sessions_left:
            self.state = 'finished'

    @api.model
    def _cron_expire(self):
        self.search([('state', '=', 'active'), ('date_expiry', '<', fields.Date.context_today(self))]).write(
            {'state': 'expired'})


class GymPtSession(models.Model):
    _name = 'gym.pt.session'
    _description = 'Personal Training Session'
    _order = 'date desc'

    package_id = fields.Many2one('gym.pt.package', required=True, ondelete='cascade')
    member_id = fields.Many2one(related='package_id.member_id', store=True)
    trainer_id = fields.Many2one('gym.trainer', required=True)
    currency_id = fields.Many2one(related='package_id.currency_id')
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    state = fields.Selection([('done', 'Done'), ('no_show', 'No Show (counted)'), ('cancel', 'Cancelled')],
                             default='done', required=True)
    commission = fields.Monetary(compute='_compute_commission', store=True)
    notes = fields.Text()

    @api.depends('state', 'package_id.price', 'package_id.sessions_total', 'trainer_id.pt_commission')
    def _compute_commission(self):
        for s in self:
            per = s.package_id.price / s.package_id.sessions_total if s.package_id.sessions_total else 0.0
            s.commission = per * (s.trainer_id.pt_commission or 0) / 100.0 if s.state in ('done', 'no_show') else 0.0
