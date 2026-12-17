from odoo import api, fields, models

ICONS = [
    ('car_rental', 'Car rental'), ('realestate', 'Real estate'), ('pharmacy', 'Pharmacy'), ('autoparts', 'Auto parts'),
    ('gym', 'Gym'), ('beauty', 'Beauty'), ('laundry', 'Laundry'), ('flower', 'Flowers'), ('clothing', 'Clothing'),
    ('accessories', 'Accessories'),
]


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

    def action_contacted(self):
        self.state = 'contacted'

    def action_done(self):
        self.state = 'done'
