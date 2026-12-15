from odoo import _, api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    part_vehicle_id = fields.Many2one('parts.vehicle', string='Vehicle')
    part_plate = fields.Char('Plate No.')
    part_vin = fields.Char('VIN / Chassis')
    part_customer_type = fields.Selection(related='partner_id.part_customer_type')

    def action_confirm(self):
        if not self.env.user.has_group('sawatech_autoparts.group_parts_manager'):
            for so in self:
                partner = so.partner_id.commercial_partner_id
                limit = partner.part_credit_limit
                if limit and partner.part_balance + so.amount_total > limit:
                    raise UserError(_('Credit limit exceeded for %(n)s: open balance %(b).3f + this order %(o).3f '
                                      '> limit %(l).3f. A manager must confirm this order.', n=partner.name,
                                      b=partner.part_balance, o=so.amount_total, l=limit))
        return super().action_confirm()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    part_number = fields.Char(related='product_id.part_number')
    part_brand_id = fields.Many2one(related='product_id.part_brand_id')
    part_available = fields.Float(related='product_id.qty_available', string='In Stock')
    part_shelf = fields.Char(related='product_id.part_shelf')
