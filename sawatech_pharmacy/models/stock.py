from odoo import _, fields, models
from odoo.exceptions import UserError


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    def action_pharma_scrap(self):
        quants = self.filtered(lambda q: q.location_id.usage == 'internal' and q.quantity > 0)
        if not quants:
            raise UserError(_('Select stock lines with quantity to remove.'))
        Scrap = self.env['stock.scrap']
        for q in quants:
            scrap = Scrap.create({'product_id': q.product_id.id, 'lot_id': q.lot_id.id, 'scrap_qty': q.quantity,
                                  'product_uom_id': q.product_id.uom_id.id, 'location_id': q.location_id.id,
                                  'origin': _('Expired / damaged stock')})
            scrap.action_validate()
        return {'type': 'ir.actions.client', 'tag': 'reload'}
