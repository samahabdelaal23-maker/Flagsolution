"""Public links into one database on a host that serves several.

``/sw/<db>/<path>`` puts the visitor's session on ``db`` (if the host may serve it) and
redirects to ``/<path>`` — e.g. a car-service tracking page sent to a customer by WhatsApp.
"""
from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request


class SawaDbLink(http.Controller):

    @http.route('/sw/<string:db>/<path:path>', type='http', auth='none', sitemap=False)
    def sawa_db_link(self, db, path, **kw):
        host = request.httprequest.environ.get('HTTP_HOST')
        if db not in http.db_list(force=True, host=host):
            raise NotFound()
        session = request.session
        if session.db != db:
            if session.uid:
                session.logout(keep_db=False)
            session.db = db
            session.is_dirty = True
        query = request.httprequest.query_string.decode()
        return request.redirect('/' + path.lstrip('/') + ('?' + query if query else ''), local=True)
