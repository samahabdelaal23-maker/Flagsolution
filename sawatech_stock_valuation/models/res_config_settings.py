from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Anglo-Saxon: the cost of goods sold is booked when the customer invoice is
    # posted, which empties the "Stock Output" interim account.
    sawa_anglo_saxon_accounting = fields.Boolean(
        related='company_id.anglo_saxon_accounting', readonly=False,
        string="Cost of goods sold on invoice (Anglo-Saxon)")

    def set_values(self):
        group = 'stock_account.group_stock_accounting_automatic'
        was_enabled = self.env.user.has_group(group)
        super().set_values()
        # Just switched ON: every product category uses automated valuation and the
        # company uses Anglo-Saxon accounting, so both interim accounts get cleared.
        if not was_enabled and self.env.user.has_group(group):
            self.env['product.category'].sudo().with_context(active_test=False).search([
                ('property_valuation', '!=', 'real_time'),
            ]).property_valuation = 'real_time'
            self.company_id.sudo().anglo_saxon_accounting = True
