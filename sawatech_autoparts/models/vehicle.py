from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PartsMake(models.Model):
    _name = 'parts.make'
    _description = 'Car Make'
    _order = 'sequence, name'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    vehicle_ids = fields.One2many('parts.vehicle', 'make_id')
    active = fields.Boolean(default=True)

    _sql_constraints = [('name_uniq', 'unique(name)', 'This make already exists.')]


class PartsVehicle(models.Model):
    _name = 'parts.vehicle'
    _description = 'Vehicle (fitment)'
    _order = 'make_id, model, year_from'

    make_id = fields.Many2one('parts.make', required=True, ondelete='restrict')
    model = fields.Char(required=True)
    year_from = fields.Integer('From Year', required=True, default=2015)
    year_to = fields.Integer('To Year', help='Empty = still produced')
    engine = fields.Char(help='e.g. 2.7L 2TR-FE, 4.0L V6')
    body = fields.Char('Body / Trim')
    active = fields.Boolean(default=True)
    product_count = fields.Integer(compute='_compute_product_count', string='Parts')

    @api.constrains('year_from', 'year_to')
    def _check_years(self):
        for v in self:
            if v.year_to and v.year_to < v.year_from:
                raise ValidationError(_('"To Year" must be after "From Year".'))

    @api.depends('make_id.name', 'model', 'year_from', 'year_to', 'engine')
    def _compute_display_name(self):
        for v in self:
            years = '%s–%s' % (v.year_from, v.year_to or '') if v.year_to != v.year_from else str(v.year_from)
            v.display_name = ' '.join(filter(None, [v.make_id.name, v.model, years, v.engine]))

    def _compute_product_count(self):
        T = self.env['product.template']
        for v in self:
            v.product_count = T.search_count([('part_vehicle_ids', 'in', v.id)])

    def action_view_parts(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('sawatech_autoparts.action_parts_products')
        action.update(domain=[('part_vehicle_ids', 'in', self.id)], name=_('Parts for %s', self.display_name))
        return action

    @api.model
    def _matching(self, make=None, model=None, year=None):
        dom = []
        if make:
            dom.append(('make_id', '=', make.id))
        if model:
            dom.append(('model', 'ilike', model))
        if year:
            dom += [('year_from', '<=', year), '|', ('year_to', '=', False), ('year_to', '>=', year)]
        return self.search(dom)


class PartsBrand(models.Model):
    _name = 'parts.brand'
    _description = 'Part Brand'
    _order = 'name'

    name = fields.Char(required=True)
    quality = fields.Selection([('genuine', 'Genuine (OEM)'), ('oem', 'OE Supplier'), ('aftermarket', 'Aftermarket')],
                               default='aftermarket', required=True)
    country = fields.Char('Made In')
    active = fields.Boolean(default=True)
