from datetime import timedelta

from odoo import _, api, fields, models


class ReLease(models.Model):
    _name = 're.lease'
    _inherit = ['re.lease', 'sawa.dashboard.mixin']

    @api.model
    def _sawa_dashboard_data(self):
        today = fields.Date.context_today(self)
        month_start, prev = self._sawa_month_starts()
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        Unit, Inst, Maint = self.env['re.unit'], self.env['re.installment'], self.env['re.maintenance']
        states = dict(Unit._fields['state'].selection)
        colors = {'vacant': '#e2525c', 'reserved': '#f0a73a', 'occupied': '#22b07d', 'maintenance': '#8e6ae0'}
        counts = {g['state']: g['state_count'] for g in Unit.read_group([], ['state'], ['state'])}
        total = sum(counts.values())
        due_dom = [('due_date', '>=', month_start), ('due_date', '<', next_month), ('state', '!=', 'cancel')]
        due = Inst.search(due_dom)
        paid_dom = [('state', '=', 'paid'), ('paid_date', '>=', month_start)]
        collected = sum(Inst.search(paid_dom).mapped('amount'))
        collected_prev = sum(Inst.search([('state', '=', 'paid'), ('paid_date', '>=', prev),
                                          ('paid_date', '<', month_start)]).mapped('amount'))
        over_dom = [('state', '=', 'overdue')]
        overdue = Inst.search(over_dom, order='due_date asc')
        exp_dom = [('state', '=', 'active'), ('date_end', '<=', today + timedelta(days=60)), ('next_lease_id', '=', False)]
        expiring = self.search(exp_dom, order='date_end asc')
        open_m = [('state', 'in', ('new', 'assigned', 'in_progress'))]
        by_prop = Inst.read_group(due_dom, ['amount:sum'], ['property_id'], orderby='amount desc', limit=6)
        return {
            'title': _('Real Estate'), 'subtitle': _('Occupancy, rent collection and leases'),
            'quick': [{'label': _('New Lease'), 'icon': 'fa-file-text-o', 'model': 're.lease'},
                      {'label': _('Maintenance Request'), 'icon': 'fa-wrench', 'model': 're.maintenance'},
                      {'label': _('Vacant Units'), 'icon': 'fa-key', 'action': 'sawatech_realestate.action_re_unit_vacant'}],
            'strip': [{'key': k, 'label': states[k], 'count': counts.get(k, 0), 'color': colors[k],
                       'action': self._sawa_action('re.unit', states[k], [('state', '=', k)])} for k in states],
            'kpis': [
                {'key': 'occ', 'label': _('Occupancy'), 'icon': 'fa-building',
                 'value': '%s%%' % round(100.0 * counts.get('occupied', 0) / total, 1) if total else '-',
                 'sub': _('%(o)s of %(t)s units', o=counts.get('occupied', 0), t=total),
                 'action': self._sawa_action('re.unit', _('Units'), [])},
                {'key': 'due', 'label': _('Rent Due This Month'), 'icon': 'fa-calendar', 'money': True,
                 'value': sum(due.mapped('amount')), 'action': self._sawa_action('re.installment', _('Due This Month'), due_dom)},
                {'key': 'collected', 'label': _('Collected This Month'), 'icon': 'fa-money', 'money': True, 'value': collected,
                 'delta': self._sawa_delta(collected, collected_prev),
                 'action': self._sawa_action('re.installment', _('Collected'), paid_dom)},
                {'key': 'overdue', 'label': _('Overdue Rent'), 'icon': 'fa-exclamation-triangle', 'money': True,
                 'value': sum(overdue.mapped('amount_due')), 'alert': bool(overdue), 'sub': _('%s installments', len(overdue)),
                 'action': self._sawa_action('re.installment', _('Overdue'), over_dom)},
                {'key': 'exp', 'label': _('Leases Ending (60 days)'), 'icon': 'fa-hourglass-half', 'value': len(expiring),
                 'action': self._sawa_action(self._name, _('Ending Soon'), exp_dom)},
                {'key': 'maint', 'label': _('Open Maintenance'), 'icon': 'fa-wrench', 'value': Maint.search_count(open_m),
                 'action': self._sawa_action('re.maintenance', _('Open Requests'), open_m)},
            ],
            'lists': [
                {'title': _('Overdue rent'), 'icon': 'fa-exclamation-triangle', 'tone': 'danger', 'empty': _('Nothing overdue'),
                 'rows': [{'id': i.lease_id.id, 'model': self._name, 'title': i.tenant_id.name,
                           'subtitle': '%s · %s' % (i.unit_id.display_name, i.due_date),
                           'badge': '%.3f' % i.amount_due, 'badge_tone': 'danger'} for i in overdue[:8]]},
                {'title': _('Leases ending soon'), 'icon': 'fa-hourglass-half', 'empty': _('No leases ending in 60 days'),
                 'rows': [{'id': l.id, 'model': self._name, 'title': l.tenant_id.name,
                           'subtitle': '%s · %s' % (l.unit_id.display_name, l.name),
                           'badge': fields.Date.to_string(l.date_end)} for l in expiring[:8]]},
            ],
            'bars': {'title': _('Rent due this month by property'), 'money': True,
                     'rows': [{'name': g['property_id'][1], 'amount': g['amount']} for g in by_prop if g['property_id']]},
        }
