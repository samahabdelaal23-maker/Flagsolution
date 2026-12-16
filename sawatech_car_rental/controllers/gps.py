import json
import logging
from datetime import datetime, timezone

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class SawaRentalGps(http.Controller):
    """Receives vehicle positions from GPS trackers.

    Works with Traccar's event forwarding / OsmAnd style URLs, e.g.
    /sawa_rental/gps?token=XXX&id=<tracker id or plate>&lat=23.58&lon=58.38&speed=40&timestamp=1765870000
    A JSON body with the same keys (or a list of them under "positions") is accepted too.
    speed is in km/h; send speed_knots instead when the device reports knots.
    """

    @http.route('/sawa_rental/gps', type='http', auth='public', methods=['GET', 'POST'], csrf=False, save_session=False)
    def receive(self, **params):
        payload = dict(params)
        body = request.httprequest.get_data(as_text=True)
        if body and request.httprequest.mimetype == 'application/json':
            try:
                payload.update(json.loads(body))
            except ValueError:
                return self._reply({'ok': False, 'error': 'invalid json'}, 400)
        token = payload.get('token') or request.httprequest.headers.get('X-Sawa-Token')
        if not token:
            return self._reply({'ok': False, 'error': 'missing token'}, 401)
        company = request.env['res.company'].sudo().search([('rental_gps_token', '=', token)], limit=1)
        if not company:
            return self._reply({'ok': False, 'error': 'invalid token'}, 403)
        positions = payload.get('positions') or [payload]
        Vehicle = request.env['fleet.vehicle'].sudo().with_company(company)
        saved = 0
        for pos in positions:
            ident = str(pos.get('id') or pos.get('deviceid') or pos.get('uniqueId') or pos.get('plate') or '').strip()
            try:
                lat = float(pos.get('lat') or pos.get('latitude'))
                lng = float(pos.get('lon') or pos.get('lng') or pos.get('longitude'))
            except (TypeError, ValueError):
                continue
            if not ident or not (-90 <= lat <= 90 and -180 <= lng <= 180):
                continue
            vehicle = Vehicle.search([('company_id', 'in', (company.id, False)), '|',
                                      ('rental_tracker_id', '=', ident), ('license_plate', '=', ident)], limit=1)
            if not vehicle:
                _logger.info('SawaTech GPS: unknown tracker %s', ident)
                continue
            speed = pos.get('speed_knots')
            speed = float(speed) * 1.852 if speed not in (None, '') else float(pos.get('speed') or 0.0)
            vehicle._rental_log_position(lat, lng, when=self._when(pos.get('timestamp') or pos.get('fixTime')),
                                         speed=round(speed, 1), source='gps')
            saved += 1
        return self._reply({'ok': True, 'saved': saved})

    @staticmethod
    def _when(value):
        if not value:
            return None
        try:
            ts = float(value)
            if ts > 1e12:
                ts /= 1000.0
            return datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)
        except (TypeError, ValueError):
            pass
        try:
            return datetime.fromisoformat(str(value).replace('Z', '+00:00')).astimezone(timezone.utc).replace(tzinfo=None)
        except ValueError:
            return None

    @staticmethod
    def _reply(data, status=200):
        return request.make_response(json.dumps(data), headers=[('Content-Type', 'application/json')], status=status)
