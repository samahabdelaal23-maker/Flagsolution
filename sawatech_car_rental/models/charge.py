from odoo import _, api, fields, models
from odoo.exceptions import UserError

CHARGE_TYPES = [
    ('rental', 'Rent'), ('insurance', 'Insurance'), ('late_return', 'Late Return'),
    ('extra_km', 'Extra km'), ('fuel', 'Fuel'), ('damage', 'Damage'), ('fine', 'Traffic Fine'),
    ('admin_fee', 'Admin Fee'), ('delivery', 'Delivery / Collection'), ('extra', 'Extras (GPS, child seat…)'),
    ('discount', 'Discount'), ('other', 'Other'),
]


class RentalCharge(models.Model):
    _name = 'sawa.rental.charge'
    _description = 'Rental Charge'
    _order = 'date desc, id desc'

    contract_id = fields.Many2one('sawa.rental.contract', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='contract_id.company_id', store=True)
    currency_id = fields.Many2one(related='contract_id.currency_id')
    partner_id = fields.Many2one(related='contract_id.partner_id', store=True, string='Customer')
    branch_id = fields.Many2one(related='contract_id.branch_id', store=True)
    category_id = fields.Many2one(related='contract_id.category_id', store=True)
    vehicle_id = fields.Many2one('fleet.vehicle', index=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    charge_type = fields.Selection(CHARGE_TYPES, string='Type', required=True, default='other')
    name = fields.Char('Description', required=True)
    quantity = fields.Float(default=1.0, digits=(16, 2))
    price_unit = fields.Monetary('Unit Price')
    taxable = fields.Boolean('VAT', default=True)
    amount = fields.Monetary(compute='_compute_amounts', store=True, string='Amount')
    tax_amount = fields.Monetary(compute='_compute_amounts', store=True, string='VAT Amount')
    amount_total = fields.Monetary(compute='_compute_amounts', store=True, string='Total')
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    invoiced = fields.Boolean(compute='_compute_invoiced', store=True)
    fine_id = fields.Many2one('sawa.rental.fine', readonly=True)
    incident_id = fields.Many2one('sawa.rental.incident', readonly=True)
    schedule_id = fields.Many2one('sawa.rental.schedule', readonly=True, index=True)

    @api.depends('quantity', 'price_unit', 'taxable', 'charge_type', 'company_id.rental_tax_id')
    def _compute_amounts(self):
        for ch in self:
            amount = ch.quantity * ch.price_unit
            if ch.charge_type == 'discount' and amount > 0:
                amount = -amount
            rate = ch.company_id.rental_tax_id.amount / 100.0 if ch.taxable and ch.company_id.rental_tax_id else 0.0
            ch.amount = amount
            ch.tax_amount = ch.currency_id.round(amount * rate) if ch.currency_id else amount * rate
            ch.amount_total = ch.amount + ch.tax_amount

    @api.depends('invoice_id', 'invoice_id.state')
    def _compute_invoiced(self):
        for ch in self:
            ch.invoiced = bool(ch.invoice_id) and ch.invoice_id.state != 'cancel'

    @api.onchange('charge_type')
    def _onchange_charge_type(self):
        if self.charge_type == 'fine':
            self.taxable = False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('charge_type') == 'discount' and vals.get('price_unit', 0) > 0:
                vals['price_unit'] = -vals['price_unit']
        return super().create(vals_list)

    def write(self, vals):
        if self.filtered('invoiced') and set(vals) & {'quantity', 'price_unit', 'taxable', 'contract_id'}:
            raise UserError(_('Invoiced charges cannot be changed. Issue a credit note instead.'))
        return super().write(vals)

    def unlink(self):
        if self.filtered('invoiced'):
            raise UserError(_('Invoiced charges cannot be deleted.'))
        return super().unlink()
