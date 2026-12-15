from odoo import _, api, fields, models


class PartsLostSale(models.Model):
    _name = 'parts.lost.sale'
    _description = 'Lost Sale / Part Request'
    _order = 'date desc, id desc'

    date = fields.Date(default=fields.Date.context_today, required=True)
    user_id = fields.Many2one('res.users', default=lambda s: s.env.user, string='Taken By')
    part_request = fields.Char('Part Asked For', required=True)
    part_number = fields.Char()
    product_id = fields.Many2one('product.product', string='Product (if we carry it)')
    vehicle_id = fields.Many2one('parts.vehicle')
    quantity = fields.Float(default=1.0)
    partner_id = fields.Many2one('res.partner', string='Customer')
    phone = fields.Char()
    reason = fields.Selection([('no_stock', 'Out of Stock'), ('not_carried', 'We Don\'t Carry It'),
                               ('price', 'Price Too High'), ('other', 'Other')], default='no_stock', required=True)
    state = fields.Selection([('open', 'Open'), ('ordered', 'Ordered from Supplier'), ('called', 'Customer Called'),
                              ('closed', 'Closed')], default='open', required=True)
    notes = fields.Char()

    def action_ordered(self):
        self.write({'state': 'ordered'})

    def action_called(self):
        self.write({'state': 'called'})

    def action_close(self):
        self.write({'state': 'closed'})
