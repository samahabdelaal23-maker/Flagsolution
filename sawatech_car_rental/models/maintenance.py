from odoo import _, api, fields, models
from odoo.exceptions import UserError


class RentalMaintenance(models.Model):
    _name = 'sawa.rental.maintenance'
    _description = 'Vehicle Maintenance'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_start desc, id desc'

    name = fields.Char('Job', required=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    vehicle_id = fields.Many2one('fleet.vehicle', required=True, tracking=True)
    maintenance_type = fields.Selection([
        ('service', 'Periodic Service'), ('repair', 'Repair'), ('tyres', 'Tyres'), ('body', 'Body Work'),
        ('cleaning', 'Detailing'), ('inspection', 'Inspection / Renewal'), ('other', 'Other'),
    ], default='service', required=True)
    date_start = fields.Date(default=fields.Date.context_today, required=True)
    date_end = fields.Date('Expected Back')
    odometer = fields.Float()
    next_service_km = fields.Float('Next Service at (km)')
    vendor_id = fields.Many2one('res.partner', string='Garage')
    cost = fields.Monetary()
    incident_id = fields.Many2one('sawa.rental.incident')
    notes = fields.Text()
    state = fields.Selection([('planned', 'Planned'), ('in_progress', 'In Workshop'), ('done', 'Done'),
                              ('cancel', 'Cancelled')], default='planned', required=True, tracking=True)

    @api.onchange('vehicle_id')
    def _onchange_vehicle(self):
        if self.vehicle_id:
            self.odometer = self.vehicle_id.odometer

    def action_start(self):
        for m in self:
            if m.vehicle_id.current_contract_id:
                raise UserError(_('%s is on rent. Swap or return it first.', m.vehicle_id.display_name))
            m.vehicle_id._rental_set_state('maintenance')
        self.write({'state': 'in_progress'})

    def action_done(self):
        for m in self:
            v = m.vehicle_id.sudo()
            if m.next_service_km:
                v.next_service_km = m.next_service_km
            if m.odometer and m.odometer > v.odometer:
                v.odometer = m.odometer
            if v.rental_state == 'maintenance':
                v.rental_state = 'available'
            v.activity_ids.filtered(lambda a: a.summary == _('Service due')).action_feedback(feedback='Serviced')
        self.write({'state': 'done', 'date_end': fields.Date.context_today(self)})

    def action_cancel(self):
        for m in self.filtered(lambda r: r.state == 'in_progress'):
            if m.vehicle_id.rental_state == 'maintenance':
                m.vehicle_id._rental_set_state('available')
        self.write({'state': 'cancel'})
