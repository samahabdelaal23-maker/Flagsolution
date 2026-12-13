import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = 'res.company'

    rental_tax_id = fields.Many2one(
        'account.tax', string='Rental VAT',
        domain="[('type_tax_use', '=', 'sale'), ('company_id', '=', id)]",
        help='Tax applied to rental charges (VAT 5% in Oman).')
    rental_product_id = fields.Many2one(
        'product.product', string='Invoice Product',
        help='Service product used on rental invoice lines.')
    rental_grace_minutes = fields.Integer('Grace Period (minutes)', default=60)
    rental_late_full_day_hours = fields.Integer(
        'Late Hours Before Full Day', default=4,
        help='Late returns beyond this many hours are charged as full days.')
    rental_fuel_price_eighth = fields.Float('Fuel Charge per 1/8 Tank', default=2.5)
    rental_fine_admin_fee = fields.Float('Fine Admin Fee', default=2.0)
    rental_deposit_hold_days = fields.Integer('Deposit Hold (days)', default=21)
    rental_doc_alert_days = fields.Integer('Document Expiry Alert (days)', default=30)
    rental_service_alert_km = fields.Integer('Service Alert Before (km)', default=500)
    rental_auto_invoice_periodic = fields.Boolean(
        'Auto-invoice Monthly Contracts', default=True,
        help='Create a draft invoice automatically each time a monthly period is billed.')
    rental_terms = fields.Html('Rental Terms & Conditions', translate=True)

    def _sawa_rental_setup_defaults(self):
        Tax = self.env['account.tax'].sudo()
        ChartTemplate = self.env['account.chart.template'].sudo()
        for company in self:
            if not company.chart_template:
                try:
                    with self.env.cr.savepoint():
                        code = ChartTemplate._guess_chart_template(company.country_id)
                        ChartTemplate.try_loading(code, company, install_demo=False)
                except Exception:  # noqa: BLE001 - never block the install on accounting setup
                    _logger.warning('SawaTech rental: could not load a chart of accounts for %s', company.name,
                                    exc_info=True)
            vals = {}
            if not company.rental_tax_id:
                tax = Tax.search([
                    ('company_id', '=', company.id), ('type_tax_use', '=', 'sale'),
                    ('amount_type', '=', 'percent'), ('amount', '=', 5.0),
                ], limit=1)
                if not tax:
                    group = self.env['account.tax.group'].sudo().search(
                        [('company_id', '=', company.id)], limit=1) or self.env['account.tax.group'].sudo().create(
                        {'name': 'VAT 5%', 'company_id': company.id})
                    tax = Tax.with_company(company).create({
                        'name': 'VAT 5%', 'amount': 5.0, 'amount_type': 'percent',
                        'type_tax_use': 'sale', 'company_id': company.id, 'tax_group_id': group.id,
                        'description': 'VAT 5%', 'invoice_label': 'VAT 5%',
                    })
                vals['rental_tax_id'] = tax.id
            if not company.rental_product_id:
                product = self.env.ref('sawatech_car_rental.product_rental_service',
                                       raise_if_not_found=False)
                if product:
                    vals['rental_product_id'] = product.id
            if vals:
                company.sudo().write(vals)

    @api.model
    def _sawa_rental_tax_rate(self, company):
        tax = company.rental_tax_id
        return tax.amount / 100.0 if tax and tax.amount_type == 'percent' else 0.0
