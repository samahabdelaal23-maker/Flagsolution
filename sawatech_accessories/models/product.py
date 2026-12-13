from odoo import _, api, fields, models


class AccMetalRate(models.Model):
    _name = 'acc.metal.rate'
    _description = 'Metal Rate per Gram'
    _order = 'metal, karat'

    name = fields.Char(compute='_compute_name', store=True)
    metal = fields.Selection([('gold', 'Gold'), ('silver', 'Silver'), ('platinum', 'Platinum')], required=True)
    karat = fields.Selection([('24', '24K'), ('22', '22K'), ('21', '21K'), ('18', '18K'), ('925', '925 Silver'),
                              ('950', '950 Platinum')], required=True)
    rate = fields.Float('Rate per Gram', required=True, digits=(16, 3))
    date = fields.Datetime('Updated', default=fields.Datetime.now)

    _sql_constraints = [('metal_karat_uniq', 'unique(metal, karat)', 'Rate already defined for this metal.')]

    @api.depends('metal', 'karat')
    def _compute_name(self):
        for r in self:
            r.name = '%s %s' % (dict(self._fields['metal'].selection).get(r.metal, ''),
                                dict(self._fields['karat'].selection).get(r.karat, ''))

    def write(self, vals):
        if 'rate' in vals:
            vals['date'] = fields.Datetime.now()
        res = super().write(vals)
        if 'rate' in vals:
            self.env['product.template'].search([('acc_by_weight', '=', True)]).action_update_weight_price()
        return res


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    acc_brand = fields.Char('Brand')
    acc_material = fields.Selection([('gold', 'Gold'), ('silver', 'Silver'), ('steel', 'Stainless Steel'),
                                     ('leather', 'Leather'), ('plated', 'Plated'), ('other', 'Other')], string='Material')
    acc_gender = fields.Selection([('men', 'Men'), ('women', 'Women'), ('unisex', 'Unisex')], string='For')
    acc_display = fields.Selection([('showcase', 'Showcase'), ('shelf', 'Shelf'), ('safe', 'Safe'),
                                    ('store', 'Store Room')], string='Display Location')
    warranty_months = fields.Integer('Warranty (months)')
    warranty_provider = fields.Selection([('shop', 'Shop'), ('agent', 'Brand Agent')], default='shop')
    warranty_terms = fields.Text('Warranty Terms')
    acc_by_weight = fields.Boolean('Priced by Weight')
    acc_rate_id = fields.Many2one('acc.metal.rate', string='Metal / Karat')
    acc_weight = fields.Float('Weight (g)', digits=(16, 3))
    acc_making = fields.Float('Making Charge / g', digits=(16, 3))
    acc_stones = fields.Float('Stones Value', digits=(16, 3))
    acc_weight_price = fields.Float(compute='_compute_weight_price', string='Price from Weight', digits=(16, 3))

    @api.depends('acc_by_weight', 'acc_rate_id.rate', 'acc_weight', 'acc_making', 'acc_stones')
    def _compute_weight_price(self):
        for t in self:
            t.acc_weight_price = ((t.acc_rate_id.rate + t.acc_making) * t.acc_weight + t.acc_stones) \
                if t.acc_by_weight else 0.0

    def action_update_weight_price(self):
        for t in self.filtered('acc_by_weight'):
            t.list_price = t.acc_weight_price

    @api.onchange('acc_by_weight', 'acc_rate_id', 'acc_weight', 'acc_making', 'acc_stones')
    def _onchange_weight(self):
        if self.acc_by_weight:
            self.list_price = self.acc_weight_price
