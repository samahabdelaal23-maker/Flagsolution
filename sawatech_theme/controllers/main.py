import hmac

from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.home import Home

from ..models.ir_http import GATE_COOKIE, GATE_PARAM, sawa_gate_token

# Address-bar prefix of the web client, e.g. /sawatech/crm-overview
PREFIX = 'sawatech'


class SawaHome(Home):

    @http.route([
        '/web', '/odoo', '/odoo/<path:subpath>', '/scoped_app/<path:subpath>',
        '/%s' % PREFIX, '/%s/<path:subpath>' % PREFIX,
    ], type='http', auth="none", readonly=Home._web_client_readonly)
    def web_client(self, s_action=None, **kw):
        return super().web_client(s_action=s_action, **kw)

    # Older links that start with the database name are sent to the new prefix
    @http.route([
        '/<string:db_prefix>', '/<string:db_prefix>/<path:subpath>',
    ], type='http', auth="none")
    def sawa_old_prefix(self, db_prefix=None, subpath=None, **kw):
        if not request.db or db_prefix != request.db:
            raise NotFound()
        url = '/%s/%s' % (PREFIX, subpath) if subpath else '/%s' % PREFIX
        if request.httprequest.query_string:
            url += '?' + request.httprequest.query_string.decode()
        return request.redirect(url, local=True)

    # Private access link: /go/<key> unlocks this browser, then opens the login page
    @http.route('/go/<string:key>', type='http', auth='none', sitemap=False)
    def sawa_access_link(self, key, **kw):
        real = request.env['ir.config_parameter'].sudo().get_param(GATE_PARAM)
        if not real or not hmac.compare_digest(key, real):
            raise NotFound()
        response = request.redirect('/web/login', local=True)
        response.set_cookie(GATE_COOKIE, sawa_gate_token(real), max_age=365 * 24 * 3600,
                            httponly=True, secure=True, samesite='Lax')
        return response
