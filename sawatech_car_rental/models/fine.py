from odoo import _, api, fields, models
from odoo.exceptions import UserError


class RentalFine(models.Model):
    _name = 'sawa.rental.fine'
    _description = 'Traffic Fine'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'violation_datetime desc, id desc'

    name = fields.Char(default=lambda s: _('New'), copy=False, readonly=True)
    reference = fields.Char('Fine Reference', tracking=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    vehicle_id = fields.Many2one('fleet.vehicle', required=True, tracking=True)
    license_plate = fields.Char(related='vehicle_id.license_plate')
    violation_datetime = fields.Datetime('Violation Date & Time', required=True, tracking=True)
    authority = fields.Selection([
        ('rop', 'Royal Oman Police'), ('municipality', 'Municipality'), ('parking', 'Parking'),
        ('toll', 'Toll / Road'), ('other', 'Other'),
    ], default='rop', required=True)
    violation_type = fields.Char('Violation')
    location = fields.Char()
    amount = fields.Monetary(required=True, tracking=True)
    black_points = fields.Integer('Black Points')
    contract_id = fields.Many2one('sawa.rental.contract', tracking=True, index=True)
    line_id = fields.Many2one('sawa.rental.contract.line', string='Vehicle Assignment')
    partner_id = fields.Many2one(related='contract_id.partner_id', store=True, string='Customer')
    driver_id = fields.Many2one('res.partner', string='Driver')
    state = fields.Selection([
        ('new', 'Not Matched'), ('linked', 'Matched to Contract'), ('charged', 'Charged to Customer'),
        ('company', 'Borne by Company'), ('paid', 'Paid to Authority'), ('disputed', 'Disputed'),
        ('cancel', 'Cancelled'),
    ], default='new', required=True, tracking=True)
    charge_ids = fields.One2many('sawa.rental.charge', 'fine_id')
    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('sawa.rental.fine') or _('New')
        fines = super().create(vals_list)
        fines.filtered(lambda f: not f.contract_id)._auto_link()
        return fines

    def write(self, vals):
        res = super().write(vals)
        if {'vehicle_id', 'violation_datetime'} & set(vals) and 'contract_id' not in vals:
            self.filtered(lambda f: f.state in ('new', 'linked'))._auto_link()
        return res

    def _auto_link(self):
        """Find who had the vehicle at the time of the violation."""
        Line = self.env['sawa.rental.contract.line']
        for fine in self:
            line = Line.search([
                ('vehicle_id', '=', fine.vehicle_id.id),
                ('checkout_datetime', '<=', fine.violation_datetime),
                '|', ('checkin_datetime', '=', False), ('checkin_datetime', '>=', fine.violation_datetime),
            ], limit=1, order='checkout_datetime desc')
            vals = {'line_id': line.id, 'contract_id': line.contract_id.id,
                    'state': 'linked' if line else 'new'}
            if line:
                contract = line.contract_id
                vals['driver_id'] = (contract.driver_ids[:1] or contract.partner_id).id
            super(RentalFine, fine).write(vals)
            if line:
                fine.contract_id.message_post(body=_('Traffic fine %(n)s (%(a).3f) matched to this contract.',
                                                     n=fine.reference or fine.name, a=fine.amount))
                if fine.company_id.rental_fine_auto_charge:
                    fine.action_charge_customer()

    def action_match(self):
        self._auto_link()

    def action_charge_customer(self):
        for fine in self:
            if not fine.contract_id:
                raise UserError(_('Match the fine to a contract first.'))
            if fine.state == 'charged':
                continue
            c = fine.contract_id
            c._add_charge('fine', _('Traffic fine %s – %s', fine.reference or fine.name, fine.violation_type or ''),
                          1, fine.amount, taxable=False, fine_id=fine.id, vehicle_id=fine.vehicle_id.id)
            fee = c.company_id.rental_fine_admin_fee
            if fee:
                c._add_charge('admin_fee', _('Fine handling fee %s', fine.reference or fine.name), 1, fee,
                              fine_id=fine.id, vehicle_id=fine.vehicle_id.id)
            fine.state = 'charged'

    def action_company_pays(self):
        self.write({'state': 'company'})

    def action_mark_paid(self):
        self.write({'state': 'paid'})

    def action_dispute(self):
        self.write({'state': 'disputed'})

    def action_cancel(self):
        if self.charge_ids.filtered('invoiced'):
            raise UserError(_('This fine is already invoiced to the customer. Issue a credit note first.'))
        self.charge_ids.unlink()
        self.write({'state': 'cancel'})
