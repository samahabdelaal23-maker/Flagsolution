import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = 'res.company'

    sawa_sale_tax_id = fields.Many2one('account.tax', string='Default VAT',
                                       domain="[('type_tax_use', '=', 'sale'), ('company_id', '=', id)]")

    def _sawa_ensure_accounting(self):
        """Load a chart of accounts if missing and pick the 5% sales VAT."""
        Tax = self.env['account.tax'].sudo()
        Chart = self.env['account.chart.template'].sudo()
        for company in self:
            if not company.chart_template:
                try:
                    with self.env.cr.savepoint():
                        Chart.try_loading(Chart._guess_chart_template(company.country_id), company, install_demo=False)
                except Exception:  # noqa: BLE001
                    _logger.warning('SawaTech: no chart of accounts for %s', company.name, exc_info=True)
            if not company.sawa_sale_tax_id:
                tax = Tax.search([('company_id', '=', company.id), ('type_tax_use', '=', 'sale'),
                                  ('amount_type', '=', 'percent'), ('amount', '=', 5.0)], limit=1)
                if not tax:
                    group = self.env['account.tax.group'].sudo().search([('company_id', '=', company.id)], limit=1) \
                        or self.env['account.tax.group'].sudo().create({'name': 'VAT 5%', 'company_id': company.id})
                    tax = Tax.create({'name': 'VAT 5%', 'amount': 5.0, 'amount_type': 'percent',
                                      'type_tax_use': 'sale', 'company_id': company.id, 'tax_group_id': group.id})
                company.sudo().sawa_sale_tax_id = tax

    @api.model
    def _sawa_invoice(self, partner, lines, origin, extra=None):
        """Create a customer invoice. lines: list of dicts (name, quantity, price_unit, product_id?, taxable?)."""
        company = self.env.company
        if not company.sawa_sale_tax_id:
            company._sawa_ensure_accounting()
        vals_lines = []
        for line in lines:
            line = dict(line)
            taxable = line.pop('taxable', True)
            if taxable and company.sawa_sale_tax_id:
                line['tax_ids'] = [(6, 0, company.sawa_sale_tax_id.ids)]
            else:
                line['tax_ids'] = [(6, 0, [])]
            vals_lines.append((0, 0, line))
        vals = {'move_type': 'out_invoice', 'partner_id': partner.commercial_partner_id.id,
                'invoice_origin': origin, 'ref': origin, 'invoice_line_ids': vals_lines}
        vals.update(extra or {})
        return self.env['account.move'].create(vals)
