import hashlib
import hmac

from werkzeug.exceptions import NotFound

from odoo import models
from odoo.http import request

# Private access link: only browsers that opened /go/<key> once may use the system.
# Anyone else who only has the address gets "Not Found".
GATE_PARAM = 'sawatech.access_key'
GATE_COOKIE = 'sawa_access'
OPEN_PREFIXES = ('/go/', '/xmlrpc', '/jsonrpc', '/web/health')


def sawa_gate_token(key):
    return hashlib.sha256(('sawa-gate:%s' % key).encode()).hexdigest()


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _sawa_gate_ok(cls):
        path = request.httprequest.path or '/'
        if path.startswith(OPEN_PREFIXES):
            return True
        key = request.env['ir.config_parameter'].sudo().get_param(GATE_PARAM)
        if not key:
            return True
        cookie = request.httprequest.cookies.get(GATE_COOKIE) or ''
        return hmac.compare_digest(cookie, sawa_gate_token(key))

    @classmethod
    def _authenticate(cls, endpoint):
        if not cls._sawa_gate_ok():
            raise NotFound()
        return super()._authenticate(endpoint)
