from odoo import api, fields, models


class LaundryItemType(models.Model):
    _name = 'laundry.item.type'
    _description = 'Garment Type'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    category = fields.Selection([('men', 'Men'), ('women', 'Women'), ('kids', 'Kids'), ('household', 'Household')],
                                default='men')
    active = fields.Boolean(default=True)


class LaundryService(models.Model):
    _name = 'laundry.service'
    _description = 'Laundry Service'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    by_kg = fields.Boolean('Priced by kg')
    price_per_kg = fields.Float('Price per kg')
    express_per_kg = fields.Float('Express per kg')
    stages = fields.Char(default='washing,drying,ironing', help='Comma separated stages this service goes through')


class LaundryPrice(models.Model):
    _name = 'laundry.price'
    _description = 'Laundry Price'
    _order = 'type_id, service_id'

    type_id = fields.Many2one('laundry.item.type', required=True, ondelete='cascade')
    service_id = fields.Many2one('laundry.service', required=True, ondelete='cascade')
    price = fields.Float('Normal', required=True)
    price_express = fields.Float('Express')
    price_same_day = fields.Float('Same Day')

    _sql_constraints = [('type_service_uniq', 'unique(type_id, service_id)', 'Price already defined.')]

    @api.model
    def _lookup(self, item_type, service, speed):
        rec = self.search([('type_id', '=', item_type.id), ('service_id', '=', service.id)], limit=1)
        if not rec:
            return 0.0
        if speed == 'same_day':
            return rec.price_same_day or rec.price_express * 1.5 or rec.price * 2
        if speed == 'express':
            return rec.price_express or rec.price * 1.5
        return rec.price


class LaundryDefect(models.Model):
    _name = 'laundry.defect'
    _description = 'Garment Condition'

    name = fields.Char(required=True, translate=True)
    color = fields.Integer()


class LaundryRack(models.Model):
    _name = 'laundry.rack'
    _description = 'Rack'
    _order = 'name'

    name = fields.Char(required=True)
    capacity = fields.Integer(default=20)
    order_ids = fields.One2many('laundry.order', 'rack_id', domain=[('state', '=', 'ready')])
    used = fields.Integer(compute='_compute_used')

    def _compute_used(self):
        for r in self:
            r.used = len(r.order_ids)

    @api.model
    def _free_rack(self):
        for rack in self.search([]):
            if rack.used < rack.capacity:
                return rack
        return self.browse()


class ResPartner(models.Model):
    _inherit = 'res.partner'

    laundry_starch = fields.Selection([('none', 'No Starch'), ('light', 'Light'), ('heavy', 'Heavy')],
                                      string='Starch')
    laundry_finish = fields.Selection([('hang', 'On Hanger'), ('fold', 'Folded')], string='Finish')
    laundry_perfume = fields.Boolean('Perfume')
    laundry_notes = fields.Text('Laundry Preferences')
    laundry_order_ids = fields.One2many('laundry.order', 'partner_id')
    laundry_order_count = fields.Integer(compute='_compute_laundry_count')

    def _compute_laundry_count(self):
        for p in self:
            p.laundry_order_count = len(p.laundry_order_ids)


class ResCompanyLaundry(models.Model):
    _inherit = 'res.company'

    laundry_apply_tax = fields.Boolean('Laundry: add VAT to invoices', default=False,
                                       help='When off, laundry invoices are made without tax.')
