import re

from odoo import api, fields, models
from odoo.osv import expression


def norm(number):
    return re.sub(r'[^0-9A-Za-z]', '', number or '').upper()


class PartsAltNumber(models.Model):
    _name = 'parts.alt.number'
    _description = 'Cross-Reference Part Number'

    product_tmpl_id = fields.Many2one('product.template', required=True, ondelete='cascade', index=True)
    number = fields.Char(required=True)
    brand_id = fields.Many2one('parts.brand')
    note = fields.Char()


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    part_number = fields.Char('Part Number (OEM)', index=True)
    part_alt_ids = fields.One2many('parts.alt.number', 'product_tmpl_id', string='Cross References')
    part_numbers_index = fields.Char(compute='_compute_part_numbers_index', store=True, index=True)
    part_brand_id = fields.Many2one('parts.brand', string='Part Brand')
    part_quality = fields.Selection(related='part_brand_id.quality', store=True)
    part_condition = fields.Selection([('new', 'New'), ('used', 'Used'), ('refurbished', 'Refurbished')],
                                      default='new', string='Condition')
    part_vehicle_ids = fields.Many2many('parts.vehicle', string='Fits Vehicles')
    part_position = fields.Selection([('front', 'Front'), ('rear', 'Rear'), ('left', 'Left'), ('right', 'Right'),
                                      ('fl', 'Front Left'), ('fr', 'Front Right'), ('rl', 'Rear Left'), ('rr', 'Rear Right'),
                                      ('na', 'N/A')], string='Position')
    part_shelf = fields.Char('Bin / Shelf')
    part_warranty_months = fields.Integer('Warranty (months)')
    part_alternative_ids = fields.Many2many('product.template', 'parts_alternative_rel', 'src_id', 'dst_id',
                                            string='Same Part, Other Brands')

    @api.depends('part_number', 'default_code', 'part_alt_ids.number')
    def _compute_part_numbers_index(self):
        for t in self:
            raw = [t.part_number, t.default_code] + t.part_alt_ids.mapped('number')
            raw = [n for n in raw if n]
            t.part_numbers_index = ' '.join(sorted(set(raw + [norm(n) for n in raw]))) or False

    @api.onchange('part_number')
    def _onchange_part_number(self):
        if self.part_number and not self.default_code:
            self.default_code = self.part_number

    @api.model
    def _search_display_name(self, operator, value):
        domain = super()._search_display_name(operator, value)
        if isinstance(value, str) and value and operator in ('ilike', 'like', '=ilike', '=like', '='):
            extra = [('part_numbers_index', 'ilike', v) for v in {value.strip(), norm(value)} if v]
            domain = expression.OR([domain] + [[d] for d in extra])
        return domain

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('part_number') and not vals.get('default_code'):
                vals['default_code'] = vals['part_number']
        return super().create(vals_list)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    part_numbers_index = fields.Char(related='product_tmpl_id.part_numbers_index')

    @api.model
    def _search_display_name(self, operator, value):
        domain = super()._search_display_name(operator, value)
        if isinstance(value, str) and value and operator in ('ilike', 'like', '=ilike', '=like', '='):
            extra = [('product_tmpl_id.part_numbers_index', 'ilike', v) for v in {value.strip(), norm(value)} if v]
            domain = expression.OR([domain] + [[d] for d in extra])
        return domain

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        res = super().name_search(name, args, operator, limit)
        if name and operator in ('ilike', 'like', '=ilike', '=like', '=') and (not limit or len(res) < limit):
            found = {r[0] for r in res}
            extra = self.search_fetch(expression.AND([args or [], expression.OR(
                [[('part_numbers_index', 'ilike', v)] for v in {name.strip(), norm(name)} if v])]),
                ['display_name'], limit=limit and limit - len(res))
            res += [(p.id, p.display_name) for p in extra if p.id not in found]
        return res

    @api.model
    def _load_pos_data_fields(self, config_id):
        fields_list = super()._load_pos_data_fields(config_id)
        return fields_list + ['part_numbers_index']
