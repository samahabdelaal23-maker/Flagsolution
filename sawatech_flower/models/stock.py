from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class FlowerMaterial(models.Model):
    _name = 'flower.material'
    _description = 'Raw Material (flowers, greenery, wrapping)'
    _order = 'kind, name'

    name = fields.Char(required=True, translate=True)
    kind = fields.Selection([('flower', 'Flower'), ('greenery', 'Greenery'), ('wrapping', 'Wrapping'),
                             ('accessory', 'Accessory')], default='flower', required=True)
    color = fields.Char()
    unit = fields.Selection([('stem', 'Stem'), ('bunch', 'Bunch'), ('piece', 'Piece'), ('meter', 'Meter')],
                            default='stem', required=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    unit_cost = fields.Monetary('Unit Cost')
    shelf_life = fields.Integer('Shelf Life (days)', default=7)
    min_qty = fields.Float('Reorder Level')
    supplier_id = fields.Many2one('res.partner', string='Main Supplier')
    batch_ids = fields.One2many('flower.batch', 'material_id')
    qty_available = fields.Float(compute='_compute_qty', string='In Stock')
    qty_expiring = fields.Float(compute='_compute_qty', string='Expiring ≤ 2 days')
    low_stock = fields.Boolean(compute='_compute_qty', search='_search_low_stock')

    def _compute_qty(self):
        limit = fields.Date.context_today(self) + timedelta(days=2)
        for m in self:
            live = m.batch_ids.filtered(lambda b: b.state in ('fresh', 'expiring'))
            m.qty_available = sum(live.mapped('qty_left'))
            m.qty_expiring = sum(live.filtered(lambda b: b.date_expiry and b.date_expiry <= limit).mapped('qty_left'))
            m.low_stock = m.min_qty and m.qty_available < m.min_qty

    def _search_low_stock(self, operator, value):
        ids = self.search([('min_qty', '>', 0)]).filtered(lambda m: m.qty_available < m.min_qty).ids
        positive = (operator == '=' and value) or (operator == '!=' and not value)
        return [('id', 'in' if positive else 'not in', ids)]

    def _consume(self, qty, origin=''):
        """Take `qty` from the oldest-expiring batches first (FEFO). Returns cost."""
        self.ensure_one()
        batches = self.batch_ids.filtered(lambda b: b.state in ('fresh', 'expiring') and b.qty_left > 0).sorted(
            lambda b: (b.date_expiry or fields.Date.today(), b.id))
        if sum(batches.mapped('qty_left')) + 1e-6 < qty:
            raise UserError(_('Not enough %(m)s in stock: need %(n)s, have %(h)s.', m=self.name, n=qty,
                              h=sum(batches.mapped('qty_left'))))
        cost, left = 0.0, qty
        for b in batches:
            take = min(b.qty_left, left)
            b.qty_left -= take
            cost += take * (b.unit_cost or self.unit_cost)
            left -= take
            if b.qty_left <= 0:
                b.state = 'finished'
            if left <= 0:
                break
        return cost


class FlowerBatch(models.Model):
    _name = 'flower.batch'
    _description = 'Received Batch'
    _order = 'date_expiry, id'

    name = fields.Char(default=lambda s: _('New'), readonly=True, copy=False)
    material_id = fields.Many2one('flower.material', required=True)
    kind = fields.Selection(related='material_id.kind', store=True)
    supplier_id = fields.Many2one('res.partner', string='Supplier')
    currency_id = fields.Many2one(related='material_id.currency_id')
    qty_received = fields.Float('Received', required=True)
    qty_left = fields.Float('Left')
    unit_cost = fields.Monetary()
    date_received = fields.Date(default=fields.Date.context_today, required=True)
    date_expiry = fields.Date('Best Before')
    state = fields.Selection([('fresh', 'Fresh'), ('expiring', 'Expiring Soon'), ('expired', 'Expired'),
                              ('finished', 'Used Up')], default='fresh', required=True)

    @api.onchange('material_id', 'date_received')
    def _onchange_material(self):
        if self.material_id:
            self.date_expiry = self.date_received + timedelta(days=self.material_id.shelf_life or 7)
            self.unit_cost = self.unit_cost or self.material_id.unit_cost
            self.supplier_id = self.supplier_id or self.material_id.supplier_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('flower.batch') or _('New')
            vals.setdefault('qty_left', vals.get('qty_received', 0))
            mat = self.env['flower.material'].browse(vals.get('material_id'))
            if not vals.get('date_expiry') and mat:
                received = fields.Date.to_date(vals.get('date_received')) or fields.Date.context_today(self)
                vals['date_expiry'] = received + timedelta(days=mat.shelf_life or 7)
            if not vals.get('unit_cost') and mat:
                vals['unit_cost'] = mat.unit_cost
        return super().create(vals_list)

    @api.model
    def _cron_freshness(self):
        today = fields.Date.context_today(self)
        live = self.search([('state', 'in', ('fresh', 'expiring'))])
        for b in live:
            if b.date_expiry and b.date_expiry < today:
                if b.qty_left > 0:
                    self.env['flower.waste'].create({
                        'material_id': b.material_id.id, 'batch_id': b.id, 'qty': b.qty_left,
                        'reason': 'expired', 'cost': b.qty_left * (b.unit_cost or b.material_id.unit_cost)})
                b.write({'state': 'expired', 'qty_left': 0})
            elif b.date_expiry and b.date_expiry <= today + timedelta(days=2):
                b.state = 'expiring'


class FlowerWaste(models.Model):
    _name = 'flower.waste'
    _description = 'Wastage'
    _order = 'date desc'

    date = fields.Date(default=fields.Date.context_today, required=True)
    material_id = fields.Many2one('flower.material', required=True)
    batch_id = fields.Many2one('flower.batch')
    currency_id = fields.Many2one(related='material_id.currency_id')
    qty = fields.Float(required=True)
    cost = fields.Monetary()
    reason = fields.Selection([('expired', 'Expired'), ('damaged', 'Damaged'), ('quality', 'Quality'),
                               ('other', 'Other')], default='damaged', required=True)
    note = fields.Char()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for w in records:
            if w.reason != 'expired' and w.batch_id and w.batch_id.qty_left:
                w.batch_id.qty_left = max(w.batch_id.qty_left - w.qty, 0)
            if not w.cost:
                w.cost = w.qty * (w.batch_id.unit_cost or w.material_id.unit_cost)
        return records
