from odoo import _, api, fields, models
from odoo.exceptions import UserError


class AccRepair(models.Model):
    _name = 'acc.repair'
    _description = 'Repair Order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(default=lambda s: _('New'), readonly=True, copy=False)
    state = fields.Selection([('received', 'Received'), ('diagnosing', 'Diagnosing'),
                              ('waiting_approval', 'Waiting Approval'), ('repairing', 'In Repair'), ('ready', 'Ready'),
                              ('delivered', 'Delivered'), ('cancel', 'Cancelled')], default='received', required=True,
                             tracking=True, group_expand=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    partner_id = fields.Many2one('res.partner', string='Customer', required=True, tracking=True)
    phone = fields.Char(related='partner_id.phone', readonly=False)
    product_id = fields.Many2one('product.product', string='Product')
    item_description = fields.Char('Item (if not ours)')
    lot_name = fields.Char('Serial Number')
    warranty_id = fields.Many2one('acc.warranty', compute='_compute_warranty', store=True, readonly=False)
    in_warranty = fields.Boolean(compute='_compute_warranty', store=True)
    problem = fields.Text(required=True)
    photo = fields.Image(max_width=1024, max_height=1024)
    diagnosis = fields.Text()
    estimate = fields.Monetary('Estimate')
    approved_on = fields.Datetime(readonly=True)
    where = fields.Selection([('inhouse', 'In-house'), ('agent', 'Brand Agent'), ('external', 'External Workshop')],
                             default='inhouse', string='Repaired at')
    vendor_id = fields.Many2one('res.partner', string='Workshop / Agent')
    cost = fields.Monetary('Our Cost')
    price = fields.Monetary('Customer Pays', compute='_compute_price', store=True, readonly=False)
    date_promised = fields.Date('Promised For')
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    payment_state = fields.Selection(related='invoice_id.payment_state')

    @api.depends('lot_name', 'product_id')
    def _compute_warranty(self):
        Warranty = self.env['acc.warranty']
        for r in self:
            w = Warranty.browse()
            if r.lot_name:
                w = Warranty.search([('lot_name', '=', r.lot_name), ('state', '=', 'active')], limit=1)
            r.warranty_id = w
            r.in_warranty = bool(w)

    @api.depends('in_warranty', 'estimate')
    def _compute_price(self):
        for r in self:
            r.price = 0.0 if r.in_warranty else r.estimate

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('acc.repair') or _('New')
        return super().create(vals_list)

    def action_diagnose(self):
        self.write({'state': 'diagnosing'})

    def action_ask_approval(self):
        for r in self:
            if not r.in_warranty and not r.estimate:
                raise UserError(_('Enter the estimate first.'))
            r.state = 'waiting_approval' if not r.in_warranty else 'repairing'

    def action_approved(self):
        self.write({'state': 'repairing', 'approved_on': fields.Datetime.now()})

    def action_ready(self):
        self.write({'state': 'ready'})

    def action_deliver(self):
        for r in self:
            if r.price and not r.invoice_id:
                r.invoice_id = self.env['res.company']._sawa_invoice(
                    r.partner_id, [{'name': _('Repair %s – %s', r.name, r.product_id.display_name or r.item_description or ''),
                                    'quantity': 1, 'price_unit': r.price}], r.name)
            r.state = 'delivered'

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_view_invoice(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': self.invoice_id.id,
                'view_mode': 'form', 'views': [(False, 'form')]}
