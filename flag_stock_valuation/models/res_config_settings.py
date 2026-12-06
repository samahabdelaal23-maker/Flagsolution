from odoo import models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    def set_values(self):
        group = 'stock_account.group_stock_accounting_automatic'
        was_enabled = self.env.user.has_group(group)
        super().set_values()
        # Just switched ON: make every product category use automated valuation,
        # so the interim accounts (Stock Input / Stock Output) are used right away.
        if not was_enabled and self.env.user.has_group(group):
            self.env['product.category'].sudo().with_context(active_test=False).search([
                ('property_valuation', '!=', 'real_time'),
            ]).property_valuation = 'real_time'
