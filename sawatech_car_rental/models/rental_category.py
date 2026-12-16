from odoo import api, fields, models

from .common import PERIODIC_TYPES


class RentalCategory(models.Model):
    _name = 'sawa.rental.category'
    _description = 'Rental Vehicle Category'
    _order = 'sequence, daily_price'

    name = fields.Char(required=True, translate=True)
    code = fields.Char()
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    color = fields.Integer()
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    description = fields.Text(translate=True)
    daily_price = fields.Monetary('Daily Price', required=True)
    weekly_price = fields.Monetary('Weekly Price')
    monthly_price = fields.Monetary('Monthly Price')
    yearly_monthly_price = fields.Monetary('Monthly Price on Yearly Contract',
                                           help='Price per month when the customer signs for a year or more. '
                                                'Empty = the monthly price.')
    hourly_late_price = fields.Monetary('Late Hour Price')
    km_per_day = fields.Integer('Free km / Day', help='0 = unlimited mileage')
    extra_km_price = fields.Monetary('Extra km Price')
    deposit_amount = fields.Monetary('Security Deposit')
    insurance_full_daily = fields.Monetary('Full Insurance / Day')
    insurance_premium_daily = fields.Monetary('Premium Insurance / Day')
    vehicle_ids = fields.One2many('fleet.vehicle', 'rental_category_id', string='Vehicles')
    vehicle_count = fields.Integer(compute='_compute_counts')
    available_count = fields.Integer(compute='_compute_counts')

    @api.depends('vehicle_ids.rental_state')
    def _compute_counts(self):
        for cat in self:
            vehicles = cat.vehicle_ids.filtered(lambda v: v.rental_state not in ('sold', 'out_of_service'))
            cat.vehicle_count = len(vehicles)
            cat.available_count = len(vehicles.filtered(lambda v: v.rental_state == 'available'))

    def _daily_rate_for(self, contract_type):
        """Effective price per day for a contract type."""
        self.ensure_one()
        if contract_type == 'weekly' and self.weekly_price:
            return self.weekly_price / 7.0
        if contract_type in PERIODIC_TYPES and self._monthly_rate_for(contract_type):
            return self._monthly_rate_for(contract_type) / 30.0
        return self.daily_price

    def _monthly_rate_for(self, contract_type):
        """Price per month for monthly / yearly / long-term contracts."""
        self.ensure_one()
        if contract_type in ('yearly', 'long_term', 'lease_to_own') and self.yearly_monthly_price:
            return self.yearly_monthly_price
        return self.monthly_price or self.daily_price * 30.0

    def _insurance_daily_for(self, insurance_type):
        self.ensure_one()
        return {
            'full': self.insurance_full_daily,
            'premium': self.insurance_premium_daily,
        }.get(insurance_type, 0.0)

    def action_view_vehicles(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('sawatech_car_rental.action_rental_fleet_board')
        action['domain'] = [('rental_category_id', '=', self.id)]
        action['context'] = {'default_rental_category_id': self.id}
        return action
