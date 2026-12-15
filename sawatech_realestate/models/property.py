from odoo import _, api, fields, models
from odoo.exceptions import UserError

RESIDENTIAL = ('apartment', 'villa', 'studio', 'room')


class ReProperty(models.Model):
    _name = 're.property'
    _description = 'Property / Building'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'

    name = fields.Char(required=True, tracking=True)
    code = fields.Char()
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    property_type = fields.Selection([('residential', 'Residential Building'), ('compound', 'Villa Compound'),
                                      ('commercial', 'Commercial Building'), ('mixed', 'Mixed Use'),
                                      ('land', 'Land / Yard')], default='residential', required=True)
    owner_id = fields.Many2one('res.partner', string='Owner (Landlord)', tracking=True)
    managed_for_owner = fields.Boolean('Managed for an Owner',
                                       help='We manage this property for its owner and keep a management fee.')
    management_fee_percent = fields.Float('Management Fee (%)', default=5.0)
    manager_id = fields.Many2one('res.users', string='Property Manager', default=lambda s: s.env.user)
    street = fields.Char()
    city = fields.Char('Wilayat / City')
    plot_number = fields.Char('Plot / Krooki No.')
    image = fields.Image(max_width=1024, max_height=1024)
    notes = fields.Text()
    unit_ids = fields.One2many('re.unit', 'property_id', string='Units')
    unit_count = fields.Integer(compute='_compute_stats')
    occupied_count = fields.Integer(compute='_compute_stats')
    vacant_count = fields.Integer(compute='_compute_stats')
    occupancy_rate = fields.Float(compute='_compute_stats', string='Occupancy (%)')
    monthly_rent = fields.Monetary(compute='_compute_stats', string='Monthly Rent Roll')

    @api.depends('unit_ids.state', 'unit_ids.current_rent')
    def _compute_stats(self):
        for p in self:
            units = p.unit_ids.filtered('active')
            p.unit_count = len(units)
            p.occupied_count = len(units.filtered(lambda u: u.state == 'occupied'))
            p.vacant_count = len(units.filtered(lambda u: u.state == 'vacant'))
            p.occupancy_rate = 100.0 * p.occupied_count / p.unit_count if p.unit_count else 0.0
            p.monthly_rent = sum(units.mapped('current_rent'))

    def action_view_units(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('sawatech_realestate.action_re_unit')
        action.update(domain=[('property_id', '=', self.id)], context={'default_property_id': self.id})
        return action


class ReUnit(models.Model):
    _name = 're.unit'
    _description = 'Rental Unit'
    _inherit = ['mail.thread']
    _order = 'property_id, floor, name'
    _rec_names_search = ['name', 'property_id']

    name = fields.Char('Unit No.', required=True)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one('re.property', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='property_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    owner_id = fields.Many2one(related='property_id.owner_id', store=True)
    unit_type = fields.Selection([('apartment', 'Apartment'), ('villa', 'Villa'), ('studio', 'Studio'), ('room', 'Room'),
                                  ('shop', 'Shop'), ('office', 'Office'), ('showroom', 'Showroom'),
                                  ('warehouse', 'Warehouse'), ('land', 'Land / Yard')],
                                 default='apartment', required=True)
    is_commercial = fields.Boolean(compute='_compute_is_commercial', store=True,
                                   help='Commercial rent carries VAT; residential rent is exempt.')
    floor = fields.Char()
    bedrooms = fields.Integer()
    bathrooms = fields.Integer()
    area = fields.Float('Area (m²)')
    furnished = fields.Selection([('no', 'Unfurnished'), ('semi', 'Semi-furnished'), ('yes', 'Furnished')], default='no')
    asking_rent = fields.Monetary('Asking Rent / Month')
    electricity_account = fields.Char('Electricity Account No.')
    water_account = fields.Char('Water Account No.')
    state = fields.Selection([('vacant', 'Vacant'), ('reserved', 'Reserved'), ('occupied', 'Occupied'),
                              ('maintenance', 'Under Maintenance')], default='vacant', required=True, tracking=True)
    current_lease_id = fields.Many2one('re.lease', compute='_compute_current_lease')
    tenant_id = fields.Many2one('res.partner', compute='_compute_current_lease', string='Current Tenant')
    current_rent = fields.Monetary(compute='_compute_current_lease', string='Current Rent / Month')
    lease_end = fields.Date(compute='_compute_current_lease')
    lease_ids = fields.One2many('re.lease', 'unit_id')
    notes = fields.Text()

    _sql_constraints = [('unit_uniq', 'unique(property_id, name)', 'This unit number already exists in the property.')]

    @api.depends('unit_type')
    def _compute_is_commercial(self):
        for u in self:
            u.is_commercial = u.unit_type not in RESIDENTIAL

    @api.depends('lease_ids.state')
    def _compute_current_lease(self):
        for u in self:
            lease = u.lease_ids.filtered(lambda l: l.state == 'active')[:1]
            u.current_lease_id = lease
            u.tenant_id = lease.tenant_id
            u.current_rent = lease.rent_amount
            u.lease_end = lease.date_end

    @api.depends('name', 'property_id.name')
    def _compute_display_name(self):
        for u in self:
            u.display_name = '%s – %s' % (u.property_id.name, u.name) if u.property_id else u.name

    def action_set_vacant(self):
        if self.filtered('current_lease_id'):
            raise UserError(_('This unit has an active lease. End or terminate the lease first.'))
        self.write({'state': 'vacant'})

    def action_set_maintenance(self):
        if self.filtered('current_lease_id'):
            raise UserError(_('This unit has an active lease. Log a maintenance request instead.'))
        self.write({'state': 'maintenance'})
