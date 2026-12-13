from odoo import api, fields, models


class FlowerOccasion(models.Model):
    _name = 'flower.occasion'
    _description = 'Occasion'

    name = fields.Char(required=True, translate=True)
    color = fields.Integer()


class FlowerRecipeLine(models.Model):
    _name = 'flower.recipe.line'
    _description = 'Bouquet Recipe Line'

    product_tmpl_id = fields.Many2one('product.template', required=True, ondelete='cascade')
    material_id = fields.Many2one('flower.material', required=True)
    qty = fields.Float(default=1.0, required=True)
    currency_id = fields.Many2one(related='material_id.currency_id')
    cost = fields.Monetary(compute='_compute_cost')

    @api.depends('qty', 'material_id.unit_cost')
    def _compute_cost(self):
        for l in self:
            l.cost = l.qty * l.material_id.unit_cost


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    flower_occasion_ids = fields.Many2many('flower.occasion', string='Occasions')
    flower_recipe_ids = fields.One2many('flower.recipe.line', 'product_tmpl_id', string='Recipe')
    flower_is_addon = fields.Boolean('Add-on (chocolate, balloon…)')
    flower_size = fields.Selection([('s', 'Small'), ('m', 'Medium'), ('l', 'Large'), ('xl', 'Extra Large')],
                                   string='Size')
    flower_recipe_cost = fields.Float(compute='_compute_recipe_cost', string='Recipe Cost')
    flower_margin = fields.Float(compute='_compute_recipe_cost', string='Margin %')

    @api.depends('flower_recipe_ids.cost', 'list_price')
    def _compute_recipe_cost(self):
        for t in self:
            t.flower_recipe_cost = sum(t.flower_recipe_ids.mapped('cost'))
            t.flower_margin = (100.0 * (t.list_price - t.flower_recipe_cost) / t.list_price) if t.list_price else 0.0
