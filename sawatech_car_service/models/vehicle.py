from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models


class CarServiceVehicle(models.Model):
    _name = 'carservice.vehicle'
    _description = 'Customer Vehicle'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'plate'
    _rec_names_search = ['plate', 'make', 'model', 'vin', 'partner_id']

    plate = fields.Char('Plate Number', required=True, tracking=True)
    partner_id = fields.Many2one('res.partner', 'Owner', required=True, tracking=True)
    phone = fields.Char(related='partner_id.phone', readonly=False)
    make = fields.Char('Make', required=True, help='e.g. Toyota')
    model = fields.Char('Model', help='e.g. Camry')
    year = fields.Integer()
    color = fields.Char()
    vin = fields.Char('VIN / Chassis No.')
    fuel = fields.Selection([('petrol', 'Petrol'), ('diesel', 'Diesel'), ('hybrid', 'Hybrid'), ('electric', 'Electric')],
                            default='petrol')
    odometer = fields.Integer('Last Odometer (km)', tracking=True)
    last_service_date = fields.Date(tracking=True)
    next_service_date = fields.Date(tracking=True)
    next_service_km = fields.Integer('Next Service (km)', tracking=True)
    reminder_sent_for = fields.Date(copy=False, help='Next service date the owner was last reminded of.')
    service_due = fields.Boolean(compute='_compute_service_due', search='_search_service_due')
    job_ids = fields.One2many('carservice.job', 'vehicle_id', 'Service History')
    job_count = fields.Integer(compute='_compute_job_count')
    total_spent = fields.Monetary(compute='_compute_job_count', currency_field='currency_id')
    currency_id = fields.Many2one(related='company_id.currency_id')
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    note = fields.Text()
    active = fields.Boolean(default=True)

    _sql_constraints = [('plate_uniq', 'unique(plate, company_id)', 'This plate number is already registered.')]

    @api.depends('plate', 'make', 'model')
    def _compute_display_name(self):
        for v in self:
            v.display_name = ' '.join(p for p in (v.plate, '·', v.make, v.model) if p) if v.make else v.plate

    @api.depends('next_service_date')
    def _compute_service_due(self):
        limit = fields.Date.context_today(self) + relativedelta(days=self.env.company.carservice_reminder_days)
        for v in self:
            v.service_due = bool(v.next_service_date and v.next_service_date <= limit)

    def _search_service_due(self, operator, value):
        limit = fields.Date.context_today(self) + relativedelta(days=self.env.company.carservice_reminder_days)
        dom = [('next_service_date', '!=', False), ('next_service_date', '<=', limit)]
        if (operator == '=') == bool(value):
            return dom
        return ['|', ('next_service_date', '=', False), ('next_service_date', '>', limit)]

    def _compute_job_count(self):
        for v in self:
            jobs = v.job_ids.filtered(lambda j: j.state != 'cancel')
            v.job_count = len(jobs)
            v.total_spent = sum(jobs.mapped('amount_total'))

    def action_view_jobs(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Service History'), 'res_model': 'carservice.job',
                'view_mode': 'list,form', 'domain': [('vehicle_id', '=', self.id)],
                'context': {'default_vehicle_id': self.id, 'default_partner_id': self.partner_id.id}}

    def action_new_job(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('New Job Card'), 'res_model': 'carservice.job',
                'view_mode': 'form', 'target': 'current',
                'context': {'default_vehicle_id': self.id, 'default_partner_id': self.partner_id.id}}

    @api.model
    def _cron_service_reminders(self):
        """Tell owners their car is due for a service, once per due date."""
        for company in self.env['res.company'].search([]):
            limit = fields.Date.context_today(self) + relativedelta(days=company.carservice_reminder_days)
            vehicles = self.search([('company_id', '=', company.id), ('next_service_date', '!=', False),
                                    ('next_service_date', '<=', limit), ('active', '=', True)])
            for v in vehicles:
                if v.reminder_sent_for == v.next_service_date:
                    continue
                ar = (v.partner_id.lang or '').startswith('ar')
                text = ('مرحبا %(n)s، موعد الصيانة الدورية لسيارتك %(c)s يوم %(d)s. احجز موعدك معنا.'
                        if ar else 'Hello %(n)s, your car %(c)s is due for its regular service on %(d)s. '
                                   'Book your visit with us.') % {
                    'n': v.partner_id.name, 'c': v.display_name, 'd': v.next_service_date}
                v.message_post(body=text, partner_ids=v.partner_id.ids if v.partner_id.email else [],
                               message_type='comment', subtype_xmlid='mail.mt_comment')
                v.reminder_sent_for = v.next_service_date
                v.activity_schedule('mail.mail_activity_data_call', date_deadline=fields.Date.context_today(self),
                                    summary=_('Call %s to book the next service', v.partner_id.name),
                                    user_id=self.env.ref('base.user_admin').id)
