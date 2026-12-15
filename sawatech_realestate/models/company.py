from odoo import api, fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    re_invoice_days_before = fields.Integer('Invoice Rent Days Before Due', default=7)
    re_notice_days = fields.Integer('Renewal Notice (days)', default=60)
    re_municipality_fee_percent = fields.Float('Municipality Fee (%)', default=3.0,
                                               help='Lease registration fee, as a percentage of the annual rent.')
    re_annual_increase_percent = fields.Float('Default Rent Increase on Renewal (%)', default=0.0)
    re_lease_terms = fields.Html('Lease Terms & Conditions', translate=True)

    @api.model
    def action_re_settings(self):
        return {'type': 'ir.actions.act_window', 'res_model': 'res.company', 'res_id': self.env.company.id,
                'view_mode': 'form', 'views': [(self.env.ref('sawatech_realestate.view_company_re_settings').id, 'form')],
                'target': 'current', 'name': 'Real Estate Settings'}
