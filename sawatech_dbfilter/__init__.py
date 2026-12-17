"""Narrow the database list with a regular expression sent by the reverse proxy.

Load it with ``server_wide_modules = base,web,sawatech_dbfilter`` and have the proxy set
``X-Odoo-Dbfilter: ^SawaTech_main$`` for the website host name. The header can only narrow the
list allowed by ``dbfilter``, never widen it, so a visitor sending it gains nothing.
"""
import logging
import re

from odoo import http

from . import controllers  # noqa: F401

_logger = logging.getLogger(__name__)


def post_load():
    if getattr(http, '_sawa_dbfilter_patched', False):
        return
    original = http.db_filter

    def db_filter(dbs, host=None):
        dbs = original(dbs, host=host)
        try:
            pattern = http.request.httprequest.environ.get('HTTP_X_ODOO_DBFILTER')
        except RuntimeError:  # no request (cron, shell)
            pattern = None
        if pattern:
            try:
                rx = re.compile(pattern)
            except re.error:
                _logger.warning('Invalid X-Odoo-Dbfilter header: %r', pattern)
                return []
            dbs = [db for db in dbs if rx.match(db)]
        return dbs

    http.db_filter = db_filter
    http._sawa_dbfilter_patched = True
    _logger.info('SawaTech: database filter by proxy header enabled')
