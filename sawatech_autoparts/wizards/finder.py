from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.osv import expression

from ..models.product import norm


class PartsFinder(models.TransientModel):
    _name = 'parts.finder'
    _description = 'Find Parts by Vehicle or Number'

    make_id = fields.Many2one('parts.make')
    model = fields.Char()
    year = fields.Integer()
    vehicle_id = fields.Many2one('parts.vehicle', string='Or pick the vehicle')
    categ_id = fields.Many2one('product.category', string='Part Category')
    keyword = fields.Char('Part Name or Number')
    in_stock = fields.Boolean('In Stock Only')

    def action_search(self):
        self.ensure_one()
        dom = [('sale_ok', '=', True)]
        if self.vehicle_id:
            dom.append(('part_vehicle_ids', 'in', self.vehicle_id.ids))
        elif self.make_id or self.model or self.year:
            vehicles = self.env['parts.vehicle']._matching(self.make_id, self.model, self.year)
            if not vehicles:
                raise UserError(_('No vehicle matches. Add it under Configuration › Vehicles.'))
            dom.append(('part_vehicle_ids', 'in', vehicles.ids))
        if self.categ_id:
            dom.append(('categ_id', 'child_of', self.categ_id.id))
        if self.keyword:
            k = self.keyword.strip()
            dom = expression.AND([dom, ['|', '|', ('name', 'ilike', k), ('part_numbers_index', 'ilike', k),
                                        ('part_numbers_index', 'ilike', norm(k) or k)]])
        if self.in_stock:
            dom.append(('qty_available', '>', 0))
        action = self.env['ir.actions.act_window']._for_xml_id('sawatech_autoparts.action_parts_products')
        label = self.vehicle_id.display_name or ' '.join(filter(None, [self.make_id.name, self.model, str(self.year or '')]))
        action.update(domain=dom, name=_('Parts %s', ('– ' + label) if label.strip() else ''),
                      context={'search_default_in_stock': 0})
        return action
