import math
import secrets
from datetime import timedelta

from odoo import _, api, fields, models

STATE_COLORS = {
    'available': '#1e9e5a', 'reserved': '#7c4dff', 'rented': '#1f6fd1', 'maintenance': '#e08a00',
    'accident': '#d93025', 'police': '#6d4c41', 'out_of_service': '#757575', 'sold': '#9e9e9e',
}


def distance_km(lat1, lng1, lat2, lng2):
    """Great-circle distance in km."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


class RentalVehicleLocation(models.Model):
    _name = 'sawa.rental.vehicle.location'
    _description = 'Vehicle Position'
    _order = 'recorded_at desc, id desc'

    vehicle_id = fields.Many2one('fleet.vehicle', required=True, ondelete='cascade', index=True)
    license_plate = fields.Char(related='vehicle_id.license_plate')
    recorded_at = fields.Datetime('Time', required=True, default=fields.Datetime.now, index=True)
    latitude = fields.Float(digits=(10, 7), required=True)
    longitude = fields.Float(digits=(10, 7), required=True)
    speed = fields.Float('Speed (km/h)')
    place = fields.Char('Place')
    source = fields.Selection([('manual', 'Manual'), ('gps', 'GPS Tracker')], default='manual', required=True)
    contract_id = fields.Many2one('sawa.rental.contract', string='Contract', index=True)
    outside_zone = fields.Boolean('Outside Zone')


class ResCompany(models.Model):
    _inherit = 'res.company'

    rental_zone_name = fields.Char('Allowed Zone', default='Northern Oman')
    rental_zone_lat = fields.Float('Zone Centre Latitude', digits=(10, 6), default=23.5880)
    rental_zone_lng = fields.Float('Zone Centre Longitude', digits=(10, 6), default=58.3829)
    rental_zone_radius_km = fields.Float('Zone Radius (km)', default=300.0,
                                         help='Vehicles further than this from the centre are flagged. 0 = no zone.')
    rental_gps_token = fields.Char('GPS Feed Token', copy=False, groups='sawatech_car_rental.group_rental_manager',
                                   help='GPS trackers / Traccar send positions to /sawa_rental/gps with this token.')

    def action_rental_new_gps_token(self):
        for company in self:
            company.sudo().rental_gps_token = secrets.token_urlsafe(24)


class FleetVehicle(models.Model):
    _inherit = 'fleet.vehicle'

    rental_tracker_id = fields.Char('GPS Tracker ID', copy=False, index=True,
                                    help='Device identifier (IMEI / Traccar unique id) sent by the tracker.')
    rental_lat = fields.Float('Latitude', digits=(10, 7), copy=False)
    rental_lng = fields.Float('Longitude', digits=(10, 7), copy=False)
    rental_place = fields.Char('Last Place', copy=False)
    rental_located_at = fields.Datetime('Last Position At', copy=False, readonly=True)
    rental_speed = fields.Float('Speed (km/h)', copy=False, readonly=True)
    rental_location_ids = fields.One2many('sawa.rental.vehicle.location', 'vehicle_id', string='Position History')
    rental_outside_zone = fields.Boolean(compute='_compute_rental_zone', string='Outside Zone',
                                         search='_search_rental_outside_zone')
    rental_zone_distance = fields.Float(compute='_compute_rental_zone', string='Distance from Zone Centre (km)')

    @api.depends('rental_lat', 'rental_lng', 'company_id')
    def _compute_rental_zone(self):
        for v in self:
            company = v.company_id or self.env.company
            if (v.rental_lat or v.rental_lng) and company.rental_zone_radius_km:
                d = distance_km(company.rental_zone_lat, company.rental_zone_lng, v.rental_lat, v.rental_lng)
                v.rental_zone_distance = round(d, 1)
                v.rental_outside_zone = d > company.rental_zone_radius_km
            else:
                v.rental_zone_distance = 0.0
                v.rental_outside_zone = False

    def _search_rental_outside_zone(self, operator, value):
        located = self.search([('rental_ok', '=', True), '|', ('rental_lat', '!=', 0), ('rental_lng', '!=', 0)])
        ids = located.filtered('rental_outside_zone').ids
        positive = (operator == '=' and value) or (operator == '!=' and not value)
        return [('id', 'in' if positive else 'not in', ids)]

    def write(self, vals):
        moved = {'rental_lat', 'rental_lng'} & set(vals) and not self.env.context.get('sawa_no_track')
        before = {v.id: v.rental_outside_zone for v in self} if moved else {}
        res = super().write(vals)
        if moved:
            for v in self:
                v.with_context(sawa_no_track=True)._rental_log_position(
                    v.rental_lat, v.rental_lng, place=vals.get('rental_place') or v.rental_place, source='manual',
                    was_outside=before.get(v.id))
        return res

    def _rental_log_position(self, lat, lng, when=None, speed=0.0, place=None, source='manual', was_outside=None):
        """Store a position (history + last known position) and warn when the vehicle leaves the zone."""
        self.ensure_one()
        when = when or fields.Datetime.now()
        if was_outside is None:
            was_outside = self.rental_outside_zone
        newer = not self.rental_located_at or when >= self.rental_located_at
        if newer:
            vals = {'rental_lat': lat, 'rental_lng': lng, 'rental_located_at': when, 'rental_speed': speed or 0.0}
            if place is not None:
                vals['rental_place'] = place
            super(FleetVehicle, self.with_context(sawa_no_track=True)).write(vals)
        point = self.env['sawa.rental.vehicle.location'].sudo().create({
            'vehicle_id': self.id, 'recorded_at': when, 'latitude': lat, 'longitude': lng, 'speed': speed or 0.0,
            'place': place, 'source': source, 'contract_id': self.current_contract_id.id,
            'outside_zone': self.rental_outside_zone if newer else False,
        })
        if newer and self.rental_outside_zone and not was_outside:
            self._rental_zone_alert()
        return point

    def _rental_zone_alert(self):
        summary = _('Vehicle outside the allowed zone')
        for v in self:
            note = _('%(v)s is %(d)s km from the zone centre (limit %(r)s km).', v=v.display_name,
                     d=v.rental_zone_distance, r=(v.company_id or self.env.company).rental_zone_radius_km)
            target = v.current_contract_id or v
            if not target.activity_ids.filtered(lambda a: a.summary == summary):
                target.activity_schedule('mail.mail_activity_data_warning', summary=summary, note=note,
                                         user_id=(target.user_id if target._name == 'sawa.rental.contract'
                                                  else v.manager_id or self.env.user).id or self.env.user.id)
            v.message_post(body=note)

    def action_rental_open_google_maps(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'target': 'new',
                'url': 'https://www.google.com/maps/search/?api=1&query=%s,%s' % (self.rental_lat, self.rental_lng)}

    def action_rental_open_map(self):
        self.ensure_one()
        return {'type': 'ir.actions.client', 'tag': 'sawa_rental_fleet_map', 'name': _('Fleet Map'),
                'params': {'vehicle_id': self.id}}

    @api.model
    def get_fleet_map_data(self, trail_hours=24):
        company = self.env.company
        vehicles = self.search([('rental_ok', '=', True), ('rental_state', '!=', 'sold')], order='license_plate')
        states = dict(self._fields['rental_state'].selection)
        since = fields.Datetime.now() - timedelta(hours=trail_hours)
        Loc = self.env['sawa.rental.vehicle.location']
        trails = {}
        for g in Loc.search([('vehicle_id', 'in', vehicles.ids), ('recorded_at', '>=', since)],
                            order='recorded_at asc'):
            trails.setdefault(g.vehicle_id.id, []).append([g.latitude, g.longitude])
        rows = []
        for v in vehicles:
            located = bool(v.rental_lat or v.rental_lng)
            contract = v.current_contract_id
            rows.append({
                'id': v.id, 'plate': v.license_plate or '', 'name': '%s %s' % (v.model_id.brand_id.name or '',
                                                                              v.model_id.name or ''),
                'state': v.rental_state, 'state_label': states.get(v.rental_state, ''),
                'color': STATE_COLORS.get(v.rental_state, '#555'),
                'lat': v.rental_lat, 'lng': v.rental_lng, 'located': located, 'place': v.rental_place or '',
                'at': fields.Datetime.to_string(v.rental_located_at) if v.rental_located_at else False,
                'speed': v.rental_speed, 'outside': v.rental_outside_zone, 'distance': v.rental_zone_distance,
                'customer': contract.partner_id.display_name or '', 'contract': contract.name or '',
                'contract_id': contract.id or False, 'category': v.rental_category_id.name or '',
                'branch': v.rental_branch_id.name or '', 'odometer': v.odometer,
                'trail': trails.get(v.id, []),
            })
        return {
            'vehicles': rows,
            'zone': {'name': company.rental_zone_name or '', 'lat': company.rental_zone_lat,
                     'lng': company.rental_zone_lng, 'radius_km': company.rental_zone_radius_km},
            'states': [{'key': k, 'label': states[k], 'color': STATE_COLORS[k]} for k in states if k != 'sold'],
        }
