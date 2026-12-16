from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .common import VEHICLE_STATES


class FleetVehicle(models.Model):
    _inherit = 'fleet.vehicle'

    rental_ok = fields.Boolean('Available for Rent', default=True)
    rental_category_id = fields.Many2one('sawa.rental.category', string='Rental Category', tracking=True)
    rental_state = fields.Selection(VEHICLE_STATES, string='Rental Status', default='available',
                                    required=True, tracking=True, copy=False)
    rental_branch_id = fields.Many2one('sawa.rental.branch', string='Branch', tracking=True)
    registration_expiry = fields.Date('Registration (Mulkiya) Expiry', tracking=True)
    insurance_company = fields.Char('Insurance Company')
    insurance_policy = fields.Char('Insurance Policy No.')
    insurance_expiry = fields.Date('Insurance Expiry', tracking=True)
    next_service_km = fields.Float('Next Service at (km)')
    rental_line_ids = fields.One2many('sawa.rental.contract.line', 'vehicle_id', string='Rental History')
    current_contract_id = fields.Many2one('sawa.rental.contract', compute='_compute_current_contract',
                                          string='Current Contract')
    current_customer_id = fields.Many2one('res.partner', compute='_compute_current_contract',
                                          string='Current Customer')
    rental_revenue = fields.Monetary(compute='_compute_rental_kpis', string='Rental Revenue',
                                     currency_field='currency_id')
    rental_fine_count = fields.Integer(compute='_compute_rental_kpis')
    rental_incident_count = fields.Integer(compute='_compute_rental_kpis')
    rental_maintenance_count = fields.Integer(compute='_compute_rental_kpis')
    rental_maintenance_cost = fields.Monetary(compute='_compute_rental_kpis', string='Maintenance Cost',
                                              currency_field='currency_id')
    rental_doc_alert = fields.Boolean(compute='_compute_rental_doc_alert', search='_search_rental_doc_alert',
                                      string='Documents Expiring')
    rental_service_due = fields.Boolean(compute='_compute_rental_service_due', string='Service Due')

    @api.depends('rental_line_ids.state', 'rental_line_ids.contract_id')
    def _compute_current_contract(self):
        lines = self.env['sawa.rental.contract.line'].search([
            ('vehicle_id', 'in', self.ids), ('state', '=', 'open')])
        by_vehicle = {l.vehicle_id.id: l.contract_id for l in lines}
        for v in self:
            contract = by_vehicle.get(v.id, self.env['sawa.rental.contract'])
            v.current_contract_id = contract
            v.current_customer_id = contract.partner_id

    def _compute_rental_kpis(self):
        Charge = self.env['sawa.rental.charge']
        revenue = {g['vehicle_id'][0]: g['amount'] for g in Charge.read_group(
            [('vehicle_id', 'in', self.ids)], ['amount:sum'], ['vehicle_id']) if g['vehicle_id']}
        def counts(model):
            return {g['vehicle_id'][0]: g['vehicle_id_count'] for g in self.env[model].read_group(
                [('vehicle_id', 'in', self.ids)], ['vehicle_id'], ['vehicle_id']) if g['vehicle_id']}
        fines, incidents, maint = (counts('sawa.rental.fine'), counts('sawa.rental.incident'),
                                   counts('sawa.rental.maintenance'))
        costs = {g['vehicle_id'][0]: g['cost'] for g in self.env['sawa.rental.maintenance'].read_group(
            [('vehicle_id', 'in', self.ids), ('state', '!=', 'cancel')], ['cost:sum'], ['vehicle_id'])
            if g['vehicle_id']}
        for v in self:
            v.rental_maintenance_cost = costs.get(v.id, 0.0)
            v.rental_revenue = revenue.get(v.id, 0.0)
            v.rental_fine_count = fines.get(v.id, 0)
            v.rental_incident_count = incidents.get(v.id, 0)
            v.rental_maintenance_count = maint.get(v.id, 0)

    def _alert_limit(self):
        days = self.env.company.rental_doc_alert_days or 30
        return fields.Date.context_today(self) + timedelta(days=days)

    @api.depends('registration_expiry', 'insurance_expiry')
    def _compute_rental_doc_alert(self):
        limit = self._alert_limit()
        for v in self:
            v.rental_doc_alert = any(d and d <= limit for d in (v.registration_expiry, v.insurance_expiry))

    def _search_rental_doc_alert(self, operator, value):
        limit = self._alert_limit()
        domain = ['|', ('registration_expiry', '<=', limit), ('insurance_expiry', '<=', limit)]
        positive = (operator == '=' and value) or (operator == '!=' and not value)
        return domain if positive else ['!'] + domain

    @api.depends('odometer', 'next_service_km')
    def _compute_rental_service_due(self):
        margin = self.env.company.rental_service_alert_km or 0
        for v in self:
            v.rental_service_due = bool(v.next_service_km) and v.odometer >= v.next_service_km - margin

    # ----------------------------------------------------------------- actions
    def _rental_set_state(self, state):
        self.sudo().write({'rental_state': state})

    def action_rental_set_available(self):
        for v in self:
            if v.current_contract_id:
                raise UserError(_('%s is on rent (%s). Return it from the contract first.',
                                  v.license_plate or v.name, v.current_contract_id.name))
        self._rental_set_state('available')

    def action_rental_set_out_of_service(self):
        if self.filtered('current_contract_id'):
            raise UserError(_('A vehicle on rent cannot be taken out of service.'))
        self._rental_set_state('out_of_service')

    def _open_related(self, xmlid, extra_context=None):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
        action['domain'] = [('vehicle_id', '=', self.id)]
        action['context'] = dict(default_vehicle_id=self.id, **(extra_context or {}))
        return action

    def action_view_rental_lines(self):
        return self._open_related('sawatech_car_rental.action_rental_contract_line')

    def action_view_rental_fines(self):
        return self._open_related('sawatech_car_rental.action_rental_fine')

    def action_view_rental_incidents(self):
        return self._open_related('sawatech_car_rental.action_rental_incident')

    def action_view_rental_maintenance(self):
        return self._open_related('sawatech_car_rental.action_rental_maintenance')

    def action_view_rental_charges(self):
        return self._open_related('sawatech_car_rental.action_rental_charge')
