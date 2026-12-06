from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.home import Home

# Old prefix, still accepted so saved links keep working
OLD_PREFIX = 'the-flag-solutions'


class FlagHome(Home):

    @http.route([
        '/web', '/odoo', '/odoo/<path:subpath>', '/scoped_app/<path:subpath>',
        '/%s' % OLD_PREFIX, '/%s/<path:subpath>' % OLD_PREFIX,
    ], type='http', auth="none", readonly=Home._web_client_readonly)
    def web_client(self, s_action=None, **kw):
        return super().web_client(s_action=s_action, **kw)

    # The web client also answers on /<database name>, e.g. /FlagBPO/inventory
    @http.route([
        '/<string:db_prefix>', '/<string:db_prefix>/<path:subpath>',
    ], type='http', auth="none", readonly=Home._web_client_readonly)
    def flag_db_web_client(self, db_prefix=None, subpath=None, s_action=None, **kw):
        if not request.db or db_prefix != request.db:
            raise NotFound()
        return super().web_client(s_action=s_action, **kw)
