from odoo import _, api, fields, models
from odoo.exceptions import UserError


class RentalIncident(models.Model):
    _name = 'sawa.rental.incident'
    _description = 'Accident / Damage Incident'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(default=lambda s: _('New'), copy=False, readonly=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    vehicle_id = fields.Many2one('fleet.vehicle', required=True, tracking=True)
    contract_id = fields.Many2one('sawa.rental.contract', tracking=True, index=True)
    partner_id = fields.Many2one(related='contract_id.partner_id', store=True, string='Customer')
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    incident_type = fields.Selection([
        ('accident', 'Accident'), ('damage', 'Damage Found on Return'), ('theft', 'Theft'),
        ('breakdown', 'Breakdown'), ('other', 'Other'),
    ], required=True, default='damage', tracking=True)
    description = fields.Text(required=True)
    police_report = fields.Char('Police Report No.')
    fault = fields.Selection([
        ('customer', 'Customer at Fault'), ('third_party', 'Third Party at Fault'),
        ('company', 'Company / Wear'), ('unknown', 'Under Investigation'),
    ], default='unknown', required=True, tracking=True)
    estimated_cost = fields.Monetary('Repair Estimate')
    customer_share = fields.Monetary('Customer Pays', tracking=True)
    insurance_claim = fields.Char('Insurance Claim No.')
    photo_ids = fields.Many2many('ir.attachment', 'sawa_rental_incident_photo_rel', 'incident_id',
                                 'attachment_id', string='Photos')
    state = fields.Selection([
        ('reported', 'Reported'), ('assessed', 'Assessed'), ('charged', 'Charged to Customer'),
        ('closed', 'Closed'),
    ], default='reported', required=True, tracking=True)
    charge_ids = fields.One2many('sawa.rental.charge', 'incident_id')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('sawa.rental.incident') or _('New')
        incidents = super().create(vals_list)
        for inc in incidents:
            v = inc.vehicle_id
            if inc.incident_type in ('accident', 'theft') and v.rental_state not in ('rented',):
                v._rental_set_state('accident')
        return incidents

    def action_assess(self):
        self.write({'state': 'assessed'})

    def action_charge_customer(self):
        for inc in self:
            if not inc.contract_id:
                raise UserError(_('Link the incident to a contract first.'))
            if not inc.customer_share:
                raise UserError(_('Set the amount the customer pays.'))
            inc.contract_id._add_charge('damage', _('%s: %s', inc.name, inc.description[:60]), 1,
                                        inc.customer_share, incident_id=inc.id, vehicle_id=inc.vehicle_id.id)
            inc.state = 'charged'

    def action_close(self):
        self.write({'state': 'closed'})

    def action_vehicle_back(self):
        for inc in self:
            if inc.vehicle_id.rental_state in ('accident', 'police'):
                inc.vehicle_id._rental_set_state('available')
