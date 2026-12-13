from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models


class SawaDashboardMixin(models.AbstractModel):
    """Helpers for the shared SawaTech dashboard (client action `sawa_vertical_dashboard`).

    A model that inherits this mixin implements `_sawa_dashboard_data()` returning:
    {'title', 'subtitle', 'quick': [{label, icon, model}],
     'strip': [{key, label, count, color, action}], 'kpis': [{key, label, value, money, icon, alert, sub, delta, action}],
     'lists': [{title, icon, tone, empty, rows: [{id, model, title, subtitle, badge, badge_tone}]}],
     'bars': {title, rows: [{name, amount}], money}}
    """
    _name = 'sawa.dashboard.mixin'
    _description = 'SawaTech Dashboard Helpers'

    @api.model
    def get_sawa_dashboard(self):
        data = self._sawa_dashboard_data()
        cur = self.env.company.currency_id
        data['currency'] = {'symbol': cur.symbol, 'position': cur.position, 'digits': cur.decimal_places}
        return data

    @api.model
    def _sawa_dashboard_data(self):
        return {}

    # ---------------------------------------------------------------- helpers
    @api.model
    def _sawa_day_bounds(self, day=None):
        day = day or fields.Date.context_today(self)
        tz = pytz.timezone(self.env.user.tz or 'Asia/Muscat')
        start = tz.localize(datetime.combine(day, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        return start, start + timedelta(days=1)

    @api.model
    def _sawa_action(self, model, name, domain, views=None):
        return {'res_model': model, 'name': name, 'domain': domain,
                'views': views or [[False, 'list'], [False, 'form']]}

    @api.model
    def _sawa_sum(self, model, domain, field):
        groups = self.env[model].read_group(domain, ['%s:sum' % field], [])
        return (groups[0][field] or 0.0) if groups else 0.0

    @api.model
    def _sawa_month_starts(self):
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        prev = (month_start - timedelta(days=1)).replace(day=1)
        return month_start, prev

    @api.model
    def _sawa_invoiced_revenue(self, d_from, d_to=None):
        dom = [('move_type', 'in', ('out_invoice', 'out_refund')), ('state', '=', 'posted'),
               ('invoice_date', '>=', d_from)]
        if d_to:
            dom.append(('invoice_date', '<', d_to))
        return self._sawa_sum('account.move', dom, 'amount_untaxed_signed')

    @api.model
    def _sawa_pos_revenue(self, d_from, d_to=None):
        if 'pos.order' not in self.env:
            return 0.0
        start, _end = self._sawa_day_bounds(d_from)
        dom = [('state', 'in', ('paid', 'done', 'invoiced')), ('date_order', '>=', fields.Datetime.to_string(start))]
        if d_to:
            end, _e = self._sawa_day_bounds(d_to)
            dom.append(('date_order', '<', fields.Datetime.to_string(end)))
        return self._sawa_sum('pos.order', dom, 'amount_total')

    @api.model
    def _sawa_delta(self, now, before):
        return round(100.0 * (now - before) / before, 1) if before else None
