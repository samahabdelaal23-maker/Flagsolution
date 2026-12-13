from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models


class AccWarranty(models.Model):
    _name = 'acc.warranty'
    _description = 'Warranty'
    _inherit = ['mail.thread']
    _order = 'date_end'

    name = fields.Char(default=lambda s: _('New'), readonly=True, copy=False)
    product_id = fields.Many2one('product.product', required=True)
    lot_name = fields.Char('Serial Number', index=True)
    partner_id = fields.Many2one('res.partner', string='Customer')
    pos_order_id = fields.Many2one('pos.order', string='Sale')
    date_start = fields.Date(default=fields.Date.context_today, required=True)
    date_end = fields.Date(required=True)
    provider = fields.Selection([('shop', 'Shop'), ('agent', 'Brand Agent')], default='shop')
    terms = fields.Text()
    state = fields.Selection([('active', 'Active'), ('expired', 'Expired'), ('void', 'Void')],
                             compute='_compute_state', store=True)
    void = fields.Boolean()
    repair_ids = fields.One2many('acc.repair', 'warranty_id')

    @api.depends('date_end', 'void')
    def _compute_state(self):
        today = fields.Date.context_today(self)
        for w in self:
            w.state = 'void' if w.void else ('expired' if w.date_end < today else 'active')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('acc.warranty') or _('New')
        return super().create(vals_list)

    @api.model
    def _cron_refresh(self):
        self.search([('state', '=', 'active')])._compute_state()

    @api.model
    def _create_for_pos_order(self, order):
        vals = []
        for line in order.lines.filtered(lambda l: l.qty > 0 and l.product_id.warranty_months):
            tmpl = line.product_id.product_tmpl_id
            start = fields.Date.context_today(self)
            lots = line.pack_lot_ids.mapped('lot_name') or [False] * int(line.qty)
            for lot in lots:
                vals.append({'product_id': line.product_id.id, 'lot_name': lot, 'partner_id': order.partner_id.id,
                             'pos_order_id': order.id, 'date_start': start,
                             'date_end': start + relativedelta(months=tmpl.warranty_months),
                             'provider': tmpl.warranty_provider, 'terms': tmpl.warranty_terms})
        return self.create(vals) if vals else self.browse()
