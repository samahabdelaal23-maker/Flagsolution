from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PharmaIngredient(models.Model):
    _name = 'pharma.ingredient'
    _description = 'Active Ingredient'
    _order = 'name'

    name = fields.Char(required=True)
    atc_code = fields.Char('ATC Code')
    active = fields.Boolean(default=True)
    product_count = fields.Integer(compute='_compute_product_count')

    _sql_constraints = [('name_uniq', 'unique(name)', 'This ingredient already exists.')]

    def _compute_product_count(self):
        Product = self.env['product.template']
        for ing in self:
            ing.product_count = Product.search_count([('pharma_ingredient_ids', 'in', ing.id)])


class PharmaInteraction(models.Model):
    _name = 'pharma.interaction'
    _description = 'Drug Interaction'
    _order = 'severity desc, id'

    ingredient_a_id = fields.Many2one('pharma.ingredient', required=True, ondelete='cascade', string='Ingredient A')
    ingredient_b_id = fields.Many2one('pharma.ingredient', required=True, ondelete='cascade', string='Ingredient B')
    severity = fields.Selection([('1_minor', 'Minor'), ('2_moderate', 'Moderate'), ('3_major', 'Major')],
                                required=True, default='2_moderate')
    note = fields.Char('Effect / Advice', required=True)
    active = fields.Boolean(default=True)

    @api.constrains('ingredient_a_id', 'ingredient_b_id')
    def _check_pair(self):
        for r in self:
            if r.ingredient_a_id == r.ingredient_b_id:
                raise ValidationError(_('An interaction needs two different ingredients.'))

    @api.model
    def _find(self, ingredients):
        """Interactions between any two of the given ingredients."""
        if len(ingredients) < 2:
            return self.browse()
        return self.search([('ingredient_a_id', 'in', ingredients.ids), ('ingredient_b_id', 'in', ingredients.ids)])


class PharmaInsurance(models.Model):
    _name = 'pharma.insurance'
    _description = 'Insurance Company / Plan'
    _order = 'name'

    name = fields.Char('Plan', required=True)
    partner_id = fields.Many2one('res.partner', string='Bill To (Insurer)', required=True,
                                 help='The insurance company that receives the claim invoice.')
    coverage_percent = fields.Float('Insurer Pays (%)', default=80.0)
    max_per_claim = fields.Float('Max per Prescription', help='0 = no limit')
    covers_otc = fields.Boolean('Covers Non-Prescription Items')
    active = fields.Boolean(default=True)
    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        plans = super().create(vals_list)
        plans.mapped('partner_id').write({'pharma_insurer': True})
        return plans

    def write(self, vals):
        res = super().write(vals)
        if vals.get('partner_id'):
            self.mapped('partner_id').write({'pharma_insurer': True})
        return res
