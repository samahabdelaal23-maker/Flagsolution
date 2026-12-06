from odoo import http
from odoo.addons.web.controllers.home import Home

# The web client also answers on /the-flag-solutions (same page as /odoo)
URL_PREFIX = 'the-flag-solutions'


class FlagHome(Home):

    @http.route([
        '/web', '/odoo', '/odoo/<path:subpath>', '/scoped_app/<path:subpath>',
        '/%s' % URL_PREFIX, '/%s/<path:subpath>' % URL_PREFIX,
    ], type='http', auth="none", readonly=Home._web_client_readonly)
    def web_client(self, s_action=None, **kw):
        return super().web_client(s_action=s_action, **kw)
