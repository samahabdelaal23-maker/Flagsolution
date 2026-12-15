from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    part_customer_type = fields.Selection([('retail', 'Retail'), ('workshop', 'Workshop / Garage'),
                                           ('fleet', 'Fleet / Corporate')], string='Customer Type', default='retail')
    part_credit_limit = fields.Monetary('Parts Credit Limit', currency_field='currency_id', help='0 = no limit')
    part_balance = fields.Monetary(compute='_compute_part_balance', string='Open Balance', currency_field='currency_id')

    def _compute_part_balance(self):
        Move = self.env['account.move']
        for p in self:
            moves = Move.search([('partner_id', 'child_of', p.commercial_partner_id.id), ('state', '=', 'posted'),
                                 ('move_type', 'in', ('out_invoice', 'out_refund')),
                                 ('payment_state', 'not in', ('paid', 'reversed', 'in_payment'))])
            p.part_balance = sum(moves.mapped('amount_residual_signed'))

    @api.onchange('part_customer_type')
    def _onchange_part_customer_type(self):
        xmlid = {'workshop': 'sawatech_autoparts.pricelist_workshop', 'fleet': 'sawatech_autoparts.pricelist_fleet'}
        pl = self.env.ref(xmlid[self.part_customer_type], raise_if_not_found=False) if self.part_customer_type in xmlid else False
        if pl:
            self.property_product_pricelist = pl
