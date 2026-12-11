import json
from datetime import datetime, time, timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.tools.misc import format_amount

BACKUP_KEY = 'sawatech_dashboards.menu_backup'
MONTHS = 6


def _c(**kw):
    return kw


# One entry per app. Domains are functions of a small context:
# today, now, day_start, day_end, month_start, week_end, in30, uid, pid.
# 'module' is the app whose root menu gets the overview.
DASHBOARDS = {
    'crm': _c(
        module='crm', title='Sales pipeline', model='crm.lead',
        kpis=[
            _c(label='Open opportunities', icon='fa-filter', tone='green', model='crm.lead',
               domain=lambda c: [('type', '=', 'opportunity'), ('probability', '<', 100)]),
            _c(label='Expected revenue', icon='fa-money', tone='gold', model='crm.lead', sum='expected_revenue',
               money=True, domain=lambda c: [('type', '=', 'opportunity'), ('probability', '<', 100)]),
            _c(label='New leads this month', icon='fa-user-plus', tone='blue', model='crm.lead',
               domain=lambda c: [('create_date', '>=', c['month_start'])]),
            _c(label='Won this month', icon='fa-trophy', tone='dark', model='crm.lead',
               domain=lambda c: [('probability', '=', 100), ('date_closed', '>=', c['month_start'])]),
        ],
        chart=_c(label='New opportunities', model='crm.lead', date='create_date', domain=lambda c: []),
        recent=_c(label='Latest opportunities', model='crm.lead', order='create_date desc',
                  domain=lambda c: [('type', '=', 'opportunity')],
                  title='name', sub=['partner_id', 'user_id'], value='expected_revenue', money=True, badge='stage_id'),
        quick=[('crm.crm_lead_action_pipeline', 'Pipeline'), ('crm.crm_lead_all_leads', 'Leads')],
    ),
    'sale': _c(
        module='sale_management', title='Sales', model='sale.order',
        kpis=[
            _c(label='Open quotations', icon='fa-file-text-o', tone='blue', model='sale.order',
               domain=lambda c: [('state', 'in', ('draft', 'sent'))]),
            _c(label='Sold this month', icon='fa-line-chart', tone='green', model='sale.order', sum='amount_untaxed',
               money=True, domain=lambda c: [('state', '=', 'sale'), ('date_order', '>=', c['month_start'])]),
            _c(label='To invoice', icon='fa-pencil-square-o', tone='gold', model='sale.order',
               domain=lambda c: [('invoice_status', '=', 'to invoice')]),
            _c(label='Orders this month', icon='fa-shopping-cart', tone='dark', model='sale.order',
               domain=lambda c: [('state', '=', 'sale'), ('date_order', '>=', c['month_start'])]),
        ],
        chart=_c(label='Sales amount', model='sale.order', date='date_order', sum='amount_untaxed', money=True,
                 domain=lambda c: [('state', '=', 'sale')]),
        recent=_c(label='Latest orders', model='sale.order', order='date_order desc', domain=lambda c: [],
                  title='name', sub=['partner_id', 'date_order'], value='amount_total', money=True, badge='state'),
        quick=[('sale.action_quotations_with_onboarding', 'New quotation'), ('sale.action_orders', 'Orders')],
    ),
    'purchase': _c(
        module='purchase', title='Purchasing', model='purchase.order',
        kpis=[
            _c(label='Requests for quotation', icon='fa-file-text-o', tone='blue', model='purchase.order',
               domain=lambda c: [('state', 'in', ('draft', 'sent', 'to approve'))]),
            _c(label='Bought this month', icon='fa-shopping-bag', tone='green', model='purchase.order',
               sum='amount_untaxed', money=True,
               domain=lambda c: [('state', 'in', ('purchase', 'done')), ('date_order', '>=', c['month_start'])]),
            _c(label='Bills to receive', icon='fa-pencil-square-o', tone='gold', model='purchase.order',
               domain=lambda c: [('invoice_status', '=', 'to invoice')]),
            _c(label='Late orders', icon='fa-clock-o', tone='dark', model='purchase.order',
               domain=lambda c: [('state', '=', 'purchase'), ('date_planned', '<', c['now'])]),
        ],
        chart=_c(label='Purchase amount', model='purchase.order', date='date_order', sum='amount_untaxed', money=True,
                 domain=lambda c: [('state', 'in', ('purchase', 'done'))]),
        recent=_c(label='Latest orders', model='purchase.order', order='date_order desc', domain=lambda c: [],
                  title='name', sub=['partner_id', 'date_order'], value='amount_total', money=True, badge='state'),
        quick=[('purchase.purchase_rfq', 'Requests for quotation'), ('purchase.purchase_form_action', 'Orders')],
    ),
    'stock': _c(
        module='stock', title='Inventory', model='stock.picking',
        kpis=[
            _c(label='Receipts to process', icon='fa-download', tone='green', model='stock.picking',
               domain=lambda c: [('picking_type_code', '=', 'incoming'), ('state', '=', 'assigned')]),
            _c(label='Deliveries to process', icon='fa-truck', tone='blue', model='stock.picking',
               domain=lambda c: [('picking_type_code', '=', 'outgoing'), ('state', '=', 'assigned')]),
            _c(label='Waiting', icon='fa-hourglass-half', tone='gold', model='stock.picking',
               domain=lambda c: [('state', 'in', ('waiting', 'confirmed'))]),
            _c(label='Late transfers', icon='fa-clock-o', tone='dark', model='stock.picking',
               domain=lambda c: [('state', 'in', ('waiting', 'confirmed', 'assigned')),
                                 ('scheduled_date', '<', c['now'])]),
        ],
        chart=_c(label='Transfers done', model='stock.picking', date='date_done',
                 domain=lambda c: [('state', '=', 'done')]),
        recent=_c(label='Latest transfers', model='stock.picking', order='scheduled_date desc', domain=lambda c: [],
                  title='name', sub=['partner_id', 'picking_type_id'], value='scheduled_date', badge='state'),
        quick=[('stock.action_picking_tree_all', 'Transfers'),
               ('stock.product_template_action_product', 'Products'),
               ('stock.dashboard_open_quants', 'Stock on hand')],
    ),
    'mrp': _c(
        module='mrp', title='Manufacturing', model='mrp.production',
        kpis=[
            _c(label='To start', icon='fa-play', tone='blue', model='mrp.production',
               domain=lambda c: [('state', '=', 'confirmed')]),
            _c(label='In progress', icon='fa-cogs', tone='gold', model='mrp.production',
               domain=lambda c: [('state', '=', 'progress')]),
            _c(label='Done this month', icon='fa-check', tone='green', model='mrp.production',
               domain=lambda c: [('state', '=', 'done'), ('date_finished', '>=', c['month_start'])]),
            _c(label='Late orders', icon='fa-clock-o', tone='dark', model='mrp.production',
               domain=lambda c: [('state', 'in', ('confirmed', 'progress')), ('date_start', '<', c['now'])]),
        ],
        chart=_c(label='Orders finished', model='mrp.production', date='date_finished',
                 domain=lambda c: [('state', '=', 'done')]),
        recent=_c(label='Latest orders', model='mrp.production', order='create_date desc', domain=lambda c: [],
                  title='name', sub=['product_id', 'date_start'], value='product_qty', badge='state'),
        quick=[('mrp.mrp_production_action', 'Manufacturing orders'), ('mrp.mrp_bom_form_action', 'Bills of materials')],
    ),
    'project': _c(
        module='project', title='Projects', model='project.task',
        kpis=[
            _c(label='Active projects', icon='fa-folder-open', tone='blue', model='project.project',
               domain=lambda c: []),
            _c(label='Open tasks', icon='fa-tasks', tone='green', model='project.task',
               domain=lambda c: [('project_id', '!=', False), ('state', 'not in', ('1_done', '1_canceled'))]),
            _c(label='My open tasks', icon='fa-user', tone='gold', model='project.task',
               domain=lambda c: [('project_id', '!=', False), ('user_ids', 'in', c['uid']),
                                 ('state', 'not in', ('1_done', '1_canceled'))]),
            _c(label='Overdue tasks', icon='fa-clock-o', tone='dark', model='project.task',
               domain=lambda c: [('project_id', '!=', False), ('date_deadline', '<', c['now']),
                                 ('state', 'not in', ('1_done', '1_canceled'))]),
        ],
        chart=_c(label='Tasks created', model='project.task', date='create_date',
                 domain=lambda c: [('project_id', '!=', False)]),
        recent=_c(label='Latest tasks', model='project.task', order='create_date desc',
                  domain=lambda c: [('project_id', '!=', False)],
                  title='name', sub=['project_id', 'date_deadline'], badge='stage_id'),
        quick=[('project.open_view_project_all', 'Projects'), ('project.action_view_my_task', 'My tasks')],
    ),
    'todo': _c(
        module='project_todo', title='To-do', model='project.task',
        kpis=[
            _c(label='Open to-dos', icon='fa-check-square-o', tone='green', model='project.task',
               domain=lambda c: [('project_id', '=', False), ('user_ids', 'in', c['uid']),
                                 ('state', 'not in', ('1_done', '1_canceled'))]),
            _c(label='Due today', icon='fa-calendar', tone='blue', model='project.task',
               domain=lambda c: [('project_id', '=', False), ('user_ids', 'in', c['uid']),
                                 ('date_deadline', '>=', c['day_start']), ('date_deadline', '<=', c['day_end']),
                                 ('state', 'not in', ('1_done', '1_canceled'))]),
            _c(label='Overdue', icon='fa-clock-o', tone='gold', model='project.task',
               domain=lambda c: [('project_id', '=', False), ('user_ids', 'in', c['uid']),
                                 ('date_deadline', '<', c['day_start']),
                                 ('state', 'not in', ('1_done', '1_canceled'))]),
            _c(label='Done this month', icon='fa-trophy', tone='dark', model='project.task',
               domain=lambda c: [('project_id', '=', False), ('user_ids', 'in', c['uid']), ('state', '=', '1_done'),
                                 ('date_last_stage_update', '>=', c['month_start'])]),
        ],
        chart=_c(label='To-dos created', model='project.task', date='create_date',
                 domain=lambda c: [('project_id', '=', False), ('user_ids', 'in', c['uid'])]),
        recent=_c(label='My latest to-dos', model='project.task', order='create_date desc',
                  domain=lambda c: [('project_id', '=', False), ('user_ids', 'in', c['uid'])],
                  title='name', sub=['date_deadline'], badge='state'),
        quick=[('project_todo.project_task_action_todo', 'All to-dos')],
    ),
    'hr': _c(
        module='hr', title='Employees', model='hr.employee',
        kpis=[
            _c(label='Employees', icon='fa-users', tone='green', model='hr.employee', domain=lambda c: []),
            _c(label='Departments', icon='fa-sitemap', tone='blue', model='hr.department', domain=lambda c: []),
            _c(label='Joined this month', icon='fa-user-plus', tone='gold', model='hr.employee',
               domain=lambda c: [('create_date', '>=', c['month_start'])]),
            _c(label='Contracts ending in 30 days', icon='fa-file-text-o', tone='dark', model='hr.contract',
               domain=lambda c: [('state', '=', 'open'), ('date_end', '!=', False),
                                 ('date_end', '<=', c['in30'])]),
        ],
        chart=_c(label='Employees added', model='hr.employee', date='create_date', domain=lambda c: []),
        recent=_c(label='Newest employees', model='hr.employee', order='create_date desc', domain=lambda c: [],
                  title='name', sub=['job_title', 'department_id'], badge='work_location_id'),
        quick=[('hr.open_view_employee_list_my', 'Employees'), ('hr.hr_department_kanban_action', 'Departments')],
    ),
    'attendance': _c(
        module='hr_attendance', title='Attendances', model='hr.attendance',
        kpis=[
            _c(label='Checked in now', icon='fa-sign-in', tone='green', model='hr.attendance',
               domain=lambda c: [('check_out', '=', False)]),
            _c(label='Check-ins today', icon='fa-calendar-check-o', tone='blue', model='hr.attendance',
               domain=lambda c: [('check_in', '>=', c['day_start'])]),
            _c(label='Hours this month', icon='fa-clock-o', tone='gold', model='hr.attendance', sum='worked_hours',
               hours=True, domain=lambda c: [('check_in', '>=', c['month_start'])]),
            _c(label='Employees', icon='fa-users', tone='dark', model='hr.employee', domain=lambda c: []),
        ],
        chart=_c(label='Hours worked', model='hr.attendance', date='check_in', sum='worked_hours', hours=True,
                 domain=lambda c: []),
        recent=_c(label='Latest check-ins', model='hr.attendance', order='check_in desc', domain=lambda c: [],
                  title='employee_id', sub=['check_in', 'check_out'], value='worked_hours', hours=True),
        quick=[('hr_attendance.hr_attendance_action', 'Attendances')],
    ),
    'leave': _c(
        module='hr_holidays', title='Time off', model='hr.leave',
        kpis=[
            _c(label='Waiting for approval', icon='fa-hourglass-half', tone='gold', model='hr.leave',
               domain=lambda c: [('state', 'in', ('confirm', 'validate1'))]),
            _c(label='Off today', icon='fa-plane', tone='blue', model='hr.leave',
               domain=lambda c: [('state', '=', 'validate'), ('date_from', '<=', c['day_end']),
                                 ('date_to', '>=', c['day_start'])]),
            _c(label='Days approved this month', icon='fa-check', tone='green', model='hr.leave',
               sum='number_of_days', domain=lambda c: [('state', '=', 'validate'),
                                                       ('request_date_from', '>=', c['month_start'])]),
            _c(label='Allocations to approve', icon='fa-inbox', tone='dark', model='hr.leave.allocation',
               domain=lambda c: [('state', '=', 'confirm')]),
        ],
        chart=_c(label='Days taken', model='hr.leave', date='request_date_from', sum='number_of_days',
                 domain=lambda c: [('state', '=', 'validate')]),
        recent=_c(label='Latest requests', model='hr.leave', order='create_date desc', domain=lambda c: [],
                  title='employee_id', sub=['holiday_status_id', 'request_date_from'], value='number_of_days',
                  badge='state'),
        quick=[('hr_holidays.hr_leave_action_action_approve_department', 'To approve'),
               ('hr_holidays.hr_leave_action_my', 'My time off')],
    ),
    'expense': _c(
        module='hr_expense', title='Expenses', model='hr.expense',
        kpis=[
            _c(label='To submit', icon='fa-pencil', tone='blue', model='hr.expense',
               domain=lambda c: [('sheet_id', '=', False)]),
            _c(label='Waiting for approval', icon='fa-hourglass-half', tone='gold', model='hr.expense.sheet',
               domain=lambda c: [('state', '=', 'submit')]),
            _c(label='To pay', icon='fa-credit-card', tone='green', model='hr.expense.sheet',
               domain=lambda c: [('state', 'in', ('approve', 'post'))]),
            _c(label='Spent this month', icon='fa-money', tone='dark', model='hr.expense', sum='total_amount',
               money=True, domain=lambda c: [('date', '>=', c['month_start'])]),
        ],
        chart=_c(label='Expenses', model='hr.expense', date='date', sum='total_amount', money=True,
                 domain=lambda c: []),
        recent=_c(label='Latest expenses', model='hr.expense', order='date desc', domain=lambda c: [],
                  title='name', sub=['employee_id', 'date'], value='total_amount', money=True, badge='state'),
        quick=[('hr_expense.hr_expense_actions_my_all', 'My expenses'),
               ('hr_expense.action_hr_expense_sheet_all', 'Reports')],
    ),
    'recruitment': _c(
        module='hr_recruitment', title='Recruitment', model='hr.applicant',
        kpis=[
            _c(label='Open positions', icon='fa-briefcase', tone='blue', model='hr.job',
               domain=lambda c: [('no_of_recruitment', '>', 0)]),
            _c(label='Applicants in progress', icon='fa-users', tone='green', model='hr.applicant',
               domain=lambda c: [('date_closed', '=', False)]),
            _c(label='New this month', icon='fa-user-plus', tone='gold', model='hr.applicant',
               domain=lambda c: [('create_date', '>=', c['month_start'])]),
            _c(label='Hired this month', icon='fa-handshake-o', tone='dark', model='hr.applicant',
               domain=lambda c: [('date_closed', '>=', c['month_start'])]),
        ],
        chart=_c(label='Applications', model='hr.applicant', date='create_date', domain=lambda c: []),
        recent=_c(label='Latest applicants', model='hr.applicant', order='create_date desc', domain=lambda c: [],
                  title='partner_name', sub=['job_id', 'create_date'], badge='stage_id'),
        quick=[('hr_recruitment.action_hr_job', 'Job positions'),
               ('hr_recruitment.crm_case_categ0_act_job', 'Applications')],
    ),
    'fleet': _c(
        module='fleet', title='Fleet', model='fleet.vehicle',
        kpis=[
            _c(label='Vehicles', icon='fa-car', tone='green', model='fleet.vehicle', domain=lambda c: []),
            _c(label='Contracts to renew', icon='fa-file-text-o', tone='gold', model='fleet.vehicle.log.contract',
               domain=lambda c: [('state', 'in', ('open', 'expired')), ('expiration_date', '<=', c['in30'])]),
            _c(label='Services this month', icon='fa-wrench', tone='blue', model='fleet.vehicle.log.services',
               domain=lambda c: [('date', '>=', c['month_start'])]),
            _c(label='Service cost this month', icon='fa-money', tone='dark', model='fleet.vehicle.log.services',
               sum='amount', money=True, domain=lambda c: [('date', '>=', c['month_start'])]),
        ],
        chart=_c(label='Service cost', model='fleet.vehicle.log.services', date='date', sum='amount', money=True,
                 domain=lambda c: []),
        recent=_c(label='Latest services', model='fleet.vehicle.log.services', order='date desc',
                  domain=lambda c: [], title='vehicle_id', sub=['service_type_id', 'date'], value='amount',
                  money=True, badge='state'),
        quick=[('fleet.fleet_vehicle_action', 'Vehicles'), ('fleet.fleet_vehicle_log_services_action', 'Services')],
    ),
    'contacts': _c(
        module='contacts', title='Contacts', model='res.partner',
        kpis=[
            _c(label='Companies', icon='fa-building', tone='blue', model='res.partner',
               domain=lambda c: [('is_company', '=', True)]),
            _c(label='People', icon='fa-user', tone='green', model='res.partner',
               domain=lambda c: [('is_company', '=', False), ('user_ids', '=', False)]),
            _c(label='Added this month', icon='fa-user-plus', tone='gold', model='res.partner',
               domain=lambda c: [('create_date', '>=', c['month_start'])]),
            _c(label='Without email', icon='fa-envelope-o', tone='dark', model='res.partner',
               domain=lambda c: [('email', '=', False)]),
        ],
        chart=_c(label='Contacts added', model='res.partner', date='create_date', domain=lambda c: []),
        recent=_c(label='Newest contacts', model='res.partner', order='create_date desc', domain=lambda c: [],
                  title='name', sub=['email', 'phone'], badge='country_id'),
        quick=[('contacts.action_contacts', 'All contacts')],
    ),
    'calendar': _c(
        module='calendar', title='Calendar', model='calendar.event',
        kpis=[
            _c(label='My meetings today', icon='fa-calendar', tone='green', model='calendar.event',
               domain=lambda c: [('partner_ids', 'in', c['pid']), ('start', '>=', c['day_start']),
                                 ('start', '<=', c['day_end'])]),
            _c(label='My meetings this week', icon='fa-calendar-o', tone='blue', model='calendar.event',
               domain=lambda c: [('partner_ids', 'in', c['pid']), ('start', '>=', c['day_start']),
                                 ('start', '<=', c['week_end'])]),
            _c(label='All meetings this month', icon='fa-users', tone='gold', model='calendar.event',
               domain=lambda c: [('start', '>=', c['month_start'])]),
            _c(label='Upcoming for me', icon='fa-bell', tone='dark', model='calendar.event',
               domain=lambda c: [('partner_ids', 'in', c['pid']), ('start', '>=', c['now'])]),
        ],
        chart=_c(label='Meetings', model='calendar.event', date='start', domain=lambda c: []),
        recent=_c(label='My next meetings', model='calendar.event', order='start asc',
                  domain=lambda c: [('partner_ids', 'in', c['pid']), ('start', '>=', c['now'])],
                  title='name', sub=['start', 'location']),
        quick=[('calendar.action_calendar_event', 'Open calendar')],
    ),
}


class SawaAppDashboard(models.AbstractModel):
    _name = 'sawa.app.dashboard'
    _description = 'Sawa app overview'

    # ------------------------------------------------------------------ data
    def _ctx(self):
        tz_now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        today = tz_now.date()
        offset = tz_now.utcoffset() or timedelta()

        def utc(d, t=time.min):
            return datetime.combine(d, t) - offset

        return {
            'today': today,
            'now': fields.Datetime.now(),
            'day_start': utc(today),
            'day_end': utc(today, time.max),
            'month_start': today.replace(day=1),
            'week_end': utc(today + timedelta(days=6 - today.weekday()), time.max),
            'in30': today + timedelta(days=30),
            'uid': self.env.uid,
            'pid': self.env.user.partner_id.id,
        }

    def _fmt(self, value, spec):
        if spec.get('money'):
            return format_amount(self.env, value or 0.0, self.env.company.currency_id)
        if spec.get('hours'):
            minutes = int(round((value or 0) * 60))
            return '%d:%02d' % (minutes // 60, minutes % 60)
        if isinstance(value, float):
            return ('%.2f' % value).rstrip('0').rstrip('.')
        return str(value or 0)

    def _measure(self, spec, ctx):
        Model = self.env[spec['model']]
        domain = spec['domain'](ctx)
        if spec.get('sum'):
            res = Model._read_group(domain, [], ['%s:sum' % spec['sum']])
            return (res[0][0] if res else 0.0) or 0.0
        return Model.search_count(domain)

    def _display(self, rec, fname):
        if not fname or fname not in rec._fields:
            return ''
        field = rec._fields[fname]
        value = rec[fname]
        if field.type in ('datetime',):
            return fields.Datetime.context_timestamp(self, value).strftime('%d/%m/%Y %H:%M') if value else ''
        if field.type == 'date':
            return value.strftime('%d/%m/%Y') if value else ''
        if field.type in ('many2one',):
            return value.display_name or ''
        if field.type == 'selection':
            return dict(field._description_selection(self.env)).get(value, '') if value else ''
        if field.type in ('many2many', 'one2many'):
            return ', '.join(value.mapped('display_name')[:2])
        return value or ''

    @api.model
    def sawa_dashboard_list(self):
        return [{'key': k, 'title': _(v['title'])} for k, v in DASHBOARDS.items()  # noqa
                if self._app_ready(v)]

    def _app_ready(self, conf):
        mod = self.env['ir.module.module'].sudo().search([('name', '=', conf['module'])], limit=1)
        return mod.state == 'installed' and conf['model'] in self.env

    @api.model
    def sawa_dashboard_data(self, key):
        conf = DASHBOARDS.get(key)
        if not conf or conf['model'] not in self.env:
            return {'missing': True}
        ctx = self._ctx()
        kpis = []
        for i, spec in enumerate(conf['kpis']):
            if spec['model'] not in self.env or not self.env[spec['model']].has_access('read'):
                continue
            try:
                with self.env.cr.savepoint():
                    value = self._measure(spec, ctx)
            except Exception:  # a field missing in this version: skip the figure
                continue
            kpis.append({'index': i, 'label': _(spec['label']), 'icon': spec['icon'],  # noqa
                         'tone': spec['tone'], 'value': self._fmt(value, spec)})

        chart = None
        spec = conf.get('chart')
        if spec and spec['model'] in self.env:
            try:
                with self.env.cr.savepoint():
                    chart = self._chart(spec, ctx)
            except Exception:
                chart = None

        recent = None
        spec = conf.get('recent')
        if spec and spec['model'] in self.env and self.env[spec['model']].has_access('read'):
            try:
                with self.env.cr.savepoint():
                    recs = self.env[spec['model']].search(spec['domain'](ctx), order=spec['order'], limit=7)
                    recent = {
                        'label': _(spec['label']),  # noqa
                        'model': spec['model'],
                        'rows': [{
                            'id': r.id,
                            'title': self._display(r, spec['title']) or r.display_name,
                            'sub': ' · '.join(filter(None, [str(self._display(r, f)) for f in spec.get('sub', [])])),
                            'value': self._fmt(r[spec['value']], spec) if spec.get('value') in r._fields
                            and r._fields[spec['value']].type in ('float', 'monetary', 'integer')
                            else self._display(r, spec.get('value')),
                            'badge': str(self._display(r, spec.get('badge')) or ''),
                        } for r in recs],
                    }
            except Exception:
                recent = None

        quick = []
        for xmlid, label in conf.get('quick', []):
            act = self.env.ref(xmlid, raise_if_not_found=False)
            if act:
                quick.append({'xmlid': xmlid, 'label': _(label)})  # noqa
        return {
            'key': key,
            'title': _(conf['title']),  # noqa
            'company': self.env.company.name,
            'kpis': kpis,
            'chart': chart,
            'recent': recent,
            'quick': quick,
        }

    def _chart(self, spec, ctx):
        Model = self.env[spec['model']]
        start = ctx['month_start'] - relativedelta(months=MONTHS - 1)
        domain = spec['domain'](ctx) + [(spec['date'], '>=', start)]
        agg = '%s:sum' % spec['sum'] if spec.get('sum') else '__count'
        rows = Model._read_group(domain, ['%s:month' % spec['date']], [agg])
        by_month = {}
        for month, value in rows:
            if month:
                by_month[(month.year, month.month)] = value or 0
        points = []
        for i in range(MONTHS):
            m = start + relativedelta(months=i)
            v = by_month.get((m.year, m.month), 0)
            points.append({'label': m.strftime('%b'), 'value': v, 'display': self._fmt(v, spec)})
        return {'label': _(spec['label']), 'points': points}  # noqa

    @api.model
    def sawa_dashboard_open(self, key, index):
        """List behind one figure."""
        conf = DASHBOARDS.get(key)
        spec = conf and conf['kpis'][int(index)]
        if not spec or spec['model'] not in self.env:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': _(spec['label']),  # noqa
            'res_model': spec['model'],
            'views': [[False, 'list'], [False, 'form']],
            'domain': spec['domain'](self._ctx()),
            'target': 'current',
        }

    @api.model
    def sawa_dashboard_quick(self, xmlid):
        return self.env['ir.actions.actions']._for_xml_id(xmlid)

    # ----------------------------------------------------------------- menus
    @api.model
    def _sawa_link_menus(self):
        """Give each installed app an 'Overview' menu as its first screen."""
        params = self.env['ir.config_parameter'].sudo()
        backup = json.loads(params.get_param(BACKUP_KEY) or '{}')
        Menu = self.env['ir.ui.menu'].sudo()
        for key, conf in DASHBOARDS.items():
            action = self.env.ref('sawatech_dashboards.action_%s' % key, raise_if_not_found=False)
            if not action or not self._app_ready(conf):
                continue
            root = Menu.search([('parent_id', '=', False),
                                ('web_icon', '=like', '%s,%%' % conf['module'])], limit=1)
            if not root:
                continue
            ref = '%s,%s' % (action._name, action.id)
            child = Menu.search([('parent_id', '=', root.id), ('action', '=', ref)], limit=1)
            if not child:
                first = Menu.search([('parent_id', '=', root.id)], order='sequence', limit=1)
                child = Menu.create({'name': 'Dashboard', 'parent_id': root.id, 'action': ref,
                                     'sequence': (first.sequence or 0) - 1})
                backup['created_%s' % child.id] = ''
            elif child.name != 'Dashboard':
                child.name = 'Dashboard'
            if str(root.id) not in backup:
                backup[str(root.id)] = '%s,%s' % (root.action._name, root.action.id) if root.action else ''
            root.action = ref
        params.set_param(BACKUP_KEY, json.dumps(backup))

    @api.model
    def _sawa_unlink_menus(self):
        params = self.env['ir.config_parameter'].sudo()
        backup = json.loads(params.get_param(BACKUP_KEY) or '{}')
        Menu = self.env['ir.ui.menu'].sudo()
        for key, ref in backup.items():
            if key.startswith('created_'):
                Menu.browse(int(key[8:])).exists().unlink()
                continue
            menu = Menu.browse(int(key)).exists()
            if not menu:
                continue
            if ref:
                model, rid = ref.split(',')
                menu.action = ref if self.env[model].browse(int(rid)).exists() else False
            else:
                menu.action = False
        params.set_param(BACKUP_KEY, False)
