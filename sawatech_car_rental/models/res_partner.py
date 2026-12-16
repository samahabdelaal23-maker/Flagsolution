from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    rental_id_type = fields.Selection([
        ('national_id', 'National ID'), ('resident', 'Resident Card'),
        ('gcc', 'GCC ID'), ('passport', 'Passport'),
    ], string='ID Type')
    rental_id_number = fields.Char('ID Number')
    rental_id_expiry = fields.Date('ID Expiry')
    rental_nationality_id = fields.Many2one('res.country', string='Nationality')
    rental_birthdate = fields.Date('Date of Birth')
    rental_license_number = fields.Char('Driving Licence No.')
    rental_license_country_id = fields.Many2one('res.country', string='Licence Country')
    rental_license_expiry = fields.Date('Licence Expiry')
    rental_id_image = fields.Image('ID Card Image', max_width=1600, max_height=1600)
    rental_license_image = fields.Image('Driving Licence Image', max_width=1600, max_height=1600)
    rental_docs_complete = fields.Boolean(compute='_compute_rental_docs_complete', string='Documents Complete')
    rental_credit_limit = fields.Monetary(
        'Rental Credit Limit', currency_field='currency_id',
        help='Maximum outstanding balance allowed. 0 = no limit.')
    rental_blacklisted = fields.Boolean('Blacklisted', tracking=True)
    rental_blacklist_reason = fields.Text('Blacklist Reason')
    rental_contract_ids = fields.One2many('sawa.rental.contract', 'partner_id', string='Rental Contracts')
    rental_contract_count = fields.Integer(compute='_compute_rental_stats')
    rental_amount_due = fields.Monetary(compute='_compute_rental_stats', currency_field='currency_id',
                                        string='Rental Balance')

    @api.depends('rental_id_image', 'rental_license_image')
    def _compute_rental_docs_complete(self):
        for partner in self:
            partner.rental_docs_complete = bool(partner.rental_id_image and partner.rental_license_image)

    @api.depends('rental_contract_ids.amount_due', 'rental_contract_ids.state')
    def _compute_rental_stats(self):
        for partner in self:
            contracts = partner.rental_contract_ids.filtered(lambda c: c.state != 'cancel')
            partner.rental_contract_count = len(contracts)
            partner.rental_amount_due = sum(contracts.mapped('amount_due'))

    def action_view_rental_contracts(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('sawatech_car_rental.action_rental_contract')
        action['domain'] = [('partner_id', '=', self.id)]
        action['context'] = {'default_partner_id': self.id}
        return action
