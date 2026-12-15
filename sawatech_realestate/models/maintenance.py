from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ReMaintenance(models.Model):
    _name = 're.maintenance'
    _description = 'Maintenance Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'priority desc, date_request desc, id desc'

    name = fields.Char(default=lambda s: _('New'), copy=False, readonly=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    unit_id = fields.Many2one('re.unit', required=True, tracking=True)
    property_id = fields.Many2one(related='unit_id.property_id', store=True)
    owner_id = fields.Many2one(related='unit_id.owner_id', store=True)
    tenant_id = fields.Many2one('res.partner', string='Reported By (Tenant)', compute='_compute_tenant',
                                store=True, readonly=False)
    category = fields.Selection([('plumbing', 'Plumbing'), ('electrical', 'Electrical'), ('ac', 'Air Conditioning'),
                                 ('painting', 'Painting'), ('carpentry', 'Carpentry / Doors'), ('appliance', 'Appliance'),
                                 ('cleaning', 'Cleaning'), ('pest', 'Pest Control'), ('other', 'Other')],
                                default='other', required=True)
    priority = fields.Selection([('0', 'Normal'), ('1', 'Urgent'), ('2', 'Emergency')], default='0')
    description = fields.Text(required=True)
    date_request = fields.Date(default=fields.Date.context_today, required=True)
    date_done = fields.Date(readonly=True)
    vendor_id = fields.Many2one('res.partner', string='Contractor')
    cost = fields.Monetary()
    paid_by = fields.Selection([('owner', 'Owner'), ('tenant', 'Tenant'), ('company', 'Company')],
                               default='owner', required=True)
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    state = fields.Selection([('new', 'New'), ('assigned', 'Assigned'), ('in_progress', 'In Progress'),
                              ('done', 'Done'), ('cancel', 'Cancelled')], default='new', required=True, tracking=True)
    photo_ids = fields.Many2many('ir.attachment', string='Photos')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('re.maintenance') or _('New')
        return super().create(vals_list)

    @api.depends('unit_id')
    def _compute_tenant(self):
        for m in self:
            m.tenant_id = m.unit_id.tenant_id

    def action_assign(self):
        if self.filtered(lambda m: not m.vendor_id):
            raise UserError(_('Choose the contractor first.'))
        self.write({'state': 'assigned'})

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_done(self):
        self.write({'state': 'done', 'date_done': fields.Date.context_today(self)})

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_bill_tenant(self):
        for m in self:
            if m.paid_by != 'tenant' or not m.cost or not m.tenant_id:
                raise UserError(_('Only jobs paid by the tenant with a cost can be billed.'))
            if m.invoice_id:
                continue
            inv = self.env['res.company']._sawa_invoice(m.tenant_id, [{
                'name': _('%(n)s – %(c)s repair, %(u)s', n=m.name, c=dict(self._fields['category'].selection)[m.category],
                          u=m.unit_id.display_name), 'quantity': 1, 'price_unit': m.cost, 'taxable': True}], m.name)
            inv.action_post()
            m.invoice_id = inv
        return True
