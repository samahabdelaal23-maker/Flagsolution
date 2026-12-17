import logging

from odoo import api, fields, models

ICONS = [
    ('car_rental', 'Car rental'), ('car_service', 'Car service'), ('realestate', 'Real estate'), ('pharmacy', 'Pharmacy'), ('autoparts', 'Auto parts'),
    ('gym', 'Gym'), ('beauty', 'Beauty'), ('laundry', 'Laundry'), ('flower', 'Flowers'), ('clothing', 'Clothing'),
    ('accessories', 'Accessories'),
]


_logger = logging.getLogger(__name__)


class SawaSiteProduct(models.Model):
    _name = 'sawatech.site.product'
    _description = 'Website Product (ready-made system)'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    name_en = fields.Char('Name (English)', required=True)
    name_ar = fields.Char('Name (Arabic)', required=True)
    tagline_en = fields.Char('Tagline (English)')
    tagline_ar = fields.Char('Tagline (Arabic)')
    description_en = fields.Text('Description (English)')
    description_ar = fields.Text('Description (Arabic)')
    features_en = fields.Text('Features (English)', help='One feature per line.')
    features_ar = fields.Text('Features (Arabic)', help='One feature per line.')
    icon = fields.Selection(ICONS, default='car_rental', required=True)
    video_en_url = fields.Char('Video URL (English)', help='A file of the site (/sawatech_site/...) or any '
                                                          'video link such as YouTube.')
    video_ar_url = fields.Char('Video URL (Arabic)')
    pdf_url = fields.Char('User Guide (PDF) URL')
    poster_url = fields.Char('Video Poster Image URL', help='Shown on the large card at the top of the products.')
    has_video = fields.Boolean(compute='_compute_has_video')

    @api.depends('video_en_url', 'video_ar_url')
    def _compute_has_video(self):
        for p in self:
            p.has_video = bool(p.video_en_url or p.video_ar_url)

    @api.depends('name_en', 'name_ar')
    def _compute_display_name(self):
        for p in self:
            p.display_name = p.name_en or p.name_ar

    def _lines(self, lang):
        text = self.features_ar if lang == 'ar' else self.features_en
        return [line.strip() for line in (text or '').splitlines() if line.strip()]

    @staticmethod
    def _is_embed(url):
        return bool(url) and not url.lower().split('?')[0].endswith(('.mp4', '.webm', '.mov'))


class SawaSiteInquiry(models.Model):
    _name = 'sawatech.site.inquiry'
    _description = 'Website Inquiry'
    _inherit = ['mail.thread']
    _order = 'create_date desc'

    name = fields.Char('Name', required=True, tracking=True)
    company = fields.Char()
    email = fields.Char()
    phone = fields.Char()
    product_id = fields.Many2one('sawatech.site.product', string='Interested In')
    message = fields.Text()
    language = fields.Selection([('en', 'English'), ('ar', 'Arabic')], default='en')
    state = fields.Selection([('new', 'New'), ('contacted', 'Contacted'), ('done', 'Closed')], default='new',
                             tracking=True, required=True)

    lead_id = fields.Many2one('crm.lead', string='CRM Lead', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            try:
                with self.env.cr.savepoint():
                    rec._create_crm_lead()
            except Exception:  # the visitor's message is kept even if the lead could not be made
                _logger.exception('SawaTech: could not create a CRM lead for website inquiry %s', rec.id)
        return records

    def _create_crm_lead(self):
        """Every message from the website contact form becomes a lead in CRM."""
        self.ensure_one()
        if self.lead_id:
            return self.lead_id
        env = self.env(su=True)
        use_leads = env.ref('crm.group_use_lead', raise_if_not_found=False)
        internal = env.ref('base.group_user')
        lead_type = 'lead' if use_leads and use_leads in internal.implied_ids else 'opportunity'
        interest = self.product_id.name_en or 'IT team / ERP / website'
        source = env['utm.source'].search([('name', '=', 'SawaTech Website')], limit=1) or \
            env['utm.source'].create({'name': 'SawaTech Website'})
        tag = env['crm.tag'].search([('name', '=', 'Website')], limit=1) or env['crm.tag'].create({'name': 'Website'})
        medium = env.ref('utm.utm_medium_website', raise_if_not_found=False)
        lang = env['res.lang']._lang_get('ar_001' if self.language == 'ar' else 'en_US')
        partner = env['res.partner']
        if self.email:
            partner = env['res.partner'].search([('email', '=ilike', self.email.strip())], limit=1)
        description = '<br/>'.join(filter(None, [
            'Interested in: %s' % interest,
            ('Message: %s' % self.message).replace('\n', '<br/>') if self.message else '',
            'Language: %s' % dict(self._fields['language'].selection).get(self.language),
        ]))
        lead = env['crm.lead'].create({
            'type': lead_type,
            'name': '%s - %s' % (interest, self.company or self.name),
            'contact_name': self.name,
            'partner_name': self.company or False,
            'partner_id': partner.id or False,
            'email_from': self.email or False,
            'phone': self.phone or False,
            'description': description,
            'source_id': source.id,
            'medium_id': medium.id if medium else False,
            'tag_ids': [(4, tag.id)],
            'lang_id': lang.id if lang else False,
        })
        self.lead_id = lead
        return lead

    def action_create_lead(self):
        for rec in self:
            rec._create_crm_lead()
        return self.action_open_lead() if len(self) == 1 else True

    def action_open_lead(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'crm.lead', 'res_id': self.lead_id.id,
                'views': [(False, 'form')]}

    def action_contacted(self):
        self.state = 'contacted'

    def action_done(self):
        self.state = 'done'
