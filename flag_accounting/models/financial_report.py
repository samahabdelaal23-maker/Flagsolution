from datetime import date, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

# Which account families belong to each report and how their sign is shown
# (debit-nature sections keep debit - credit, credit-nature sections are flipped).
SECTIONS = {
    'bs': [('asset', 'Assets', 1), ('liability', 'Liabilities', -1), ('equity', 'Equity', -1)],
    'pl': [('income', 'Revenue', -1), ('expense', 'Expenses', 1)],
    'tb': None,
    'gl': None,
}
COLUMNS = {
    'bs': [('balance', 'Balance')],
    'pl': [('balance', 'Amount')],
    'tb': [('opening', 'Opening'), ('debit', 'Debit'), ('credit', 'Credit'), ('closing', 'Closing')],
    'gl': [('opening', 'Opening'), ('debit', 'Debit'), ('credit', 'Credit'), ('closing', 'Closing')],
}
TITLES = {
    'bs': 'Balance Sheet',
    'pl': 'Profit and Loss',
    'tb': 'Trial Balance',
    'gl': 'General Ledger',
}
GL_LINE_LIMIT = 1000


class FlagFinancialReport(models.AbstractModel):
    _name = 'flag.financial.report'
    _description = 'Flag on-screen financial reports'

    @api.model
    def _base_domain(self, include_draft):
        company = self.env.company
        states = ['posted', 'draft'] if include_draft else ['posted']
        companies = company._accessible_branches() if hasattr(company, '_accessible_branches') else company
        return [('company_id', 'in', companies.ids or company.ids), ('parent_state', 'in', states)]

    @api.model
    def _sums(self, domain):
        rows = self.env['account.move.line']._read_group(
            domain, ['account_id'], ['debit:sum', 'credit:sum', 'balance:sum'])
        return {acc.id: (debit, credit, balance) for acc, debit, credit, balance in rows}

    @api.model
    def flag_report_data(self, kind, date_from=False, date_to=False, include_draft=False):
        if kind not in COLUMNS:
            raise UserError(_('Unknown report.'))
        if not self.env.user.has_group('account.group_account_readonly') and \
                not self.env.user.has_group('account.group_account_invoice'):
            raise UserError(_('You are not allowed to see accounting reports.'))
        today = fields.Date.context_today(self)
        date_to = fields.Date.to_date(date_to) or today
        date_from = fields.Date.to_date(date_from) or date(date_to.year, 1, 1)
        base = self._base_domain(include_draft)
        Account = self.env['account.account']
        company = self.env.company

        values = {}  # account id -> {col: value}
        extra = []   # virtual rows (e.g. unallocated earnings)
        if kind == 'bs':
            sums = self._sums(base + [('date', '<=', date_to)])
            accounts = Account.browse(list(sums)).filtered(
                lambda a: a.internal_group in ('asset', 'liability', 'equity'))
            for acc in accounts:
                values[acc.id] = {'balance': sums[acc.id][2]}
            # profit not yet moved to equity
            pl = self._sums(base + [('date', '<=', date_to),
                                    ('account_id.internal_group', 'in', ('income', 'expense'))])
            earnings = sum(v[2] for v in pl.values())
            if earnings:
                target = Account.search(Account._check_company_domain(company)
                                        + [('account_type', '=', 'equity_unaffected')], limit=1)
                extra.append({
                    'id': 'earnings',
                    'code': '',
                    'name': _('Profit / loss not yet closed'),
                    'group_id': target.group_id.id or False,
                    'section': 'equity',
                    'values': {'balance': earnings},
                })
        elif kind == 'pl':
            sums = self._sums(base + [('date', '>=', date_from), ('date', '<=', date_to)])
            accounts = Account.browse(list(sums)).filtered(lambda a: a.internal_group in ('income', 'expense'))
            for acc in accounts:
                values[acc.id] = {'balance': sums[acc.id][2]}
        else:  # tb / gl
            opening = self._sums(base + [('date', '<', date_from)])
            period = self._sums(base + [('date', '>=', date_from), ('date', '<=', date_to)])
            # income / expense start every year at zero
            year_start = date(date_from.year, 1, 1)
            pl_opening = self._sums(base + [('date', '>=', year_start), ('date', '<', date_from),
                                            ('account_id.internal_group', 'in', ('income', 'expense'))])
            accounts = Account.browse(list(set(opening) | set(period)))
            for acc in accounts:
                if acc.internal_group in ('income', 'expense'):
                    op = pl_opening.get(acc.id, (0, 0, 0))[2]
                else:
                    op = opening.get(acc.id, (0, 0, 0))[2]
                debit, credit, bal = period.get(acc.id, (0, 0, 0))
                if not (op or debit or credit):
                    continue
                values[acc.id] = {'opening': op, 'debit': debit, 'credit': credit, 'closing': op + bal}

        # every account of the report is listed (zero ones are hidden on screen unless asked for)
        wanted = {
            'bs': ('asset', 'liability', 'equity'),
            'pl': ('income', 'expense'),
        }.get(kind)
        for acc in Account.search(Account._check_company_domain(company) + [('deprecated', '=', False)]):
            if acc.id in values or (wanted and acc.internal_group not in wanted):
                continue
            cols = [k for k, _l in COLUMNS[kind]]
            values[acc.id] = {k: 0.0 for k in cols}
        accounts = Account.browse(list(values))
        groups = self.env['account.group'].search([('company_id', '=', company.root_id.id)],
                                                  order='code_prefix_start')
        return {
            'kind': kind,
            'title': _(TITLES[kind]),  # noqa: translation of a constant
            'company': company.name,
            'currency_id': company.currency_id.id,
            'date_from': fields.Date.to_string(date_from),
            'date_to': fields.Date.to_string(date_to),
            'columns': [{'key': k, 'label': _(label)} for k, label in COLUMNS[kind]],  # noqa
            'sections': [{'key': k, 'label': _(label), 'sign': s} for k, label, s in (SECTIONS[kind] or [])],  # noqa
            'groups': [{'id': g.id, 'code': g.code_prefix_start or '', 'name': g.name,
                        'parent_id': g.parent_id.id or False} for g in groups],
            'accounts': [{
                'id': a.id,
                'code': a.code or '',
                'name': a.name,
                'group_id': a.group_id.id or False,
                'section': a.internal_group,
                'values': values[a.id],
            } for a in accounts.sorted('code')] + extra,
        }

    @api.model
    def flag_report_lines(self, account_id, date_from, date_to, include_draft=False):
        """Journal items of one account for the General Ledger."""
        base = self._base_domain(include_draft)
        lines = self.env['account.move.line'].search(
            base + [('account_id', '=', account_id), ('date', '>=', date_from), ('date', '<=', date_to)],
            order='date, move_name, id', limit=GL_LINE_LIMIT + 1)
        return {
            'more': len(lines) > GL_LINE_LIMIT,
            'lines': [{
                'id': l.id,
                'move_id': l.move_id.id,
                'date': fields.Date.to_string(l.date),
                'move': l.move_name or l.move_id.display_name,
                'journal': l.journal_id.code,
                'partner': l.partner_id.display_name or '',
                'label': l.name or l.move_id.ref or '',
                'debit': l.debit,
                'credit': l.credit,
                'balance': l.balance,
            } for l in lines[:GL_LINE_LIMIT]],
        }

    @api.model
    def flag_date_presets(self):
        today = fields.Date.context_today(self)
        q_start = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
        month_start = today.replace(day=1)
        last_month_end = month_start - timedelta(days=1)
        return [
            {'key': 'month', 'label': _('This month'), 'from': str(month_start), 'to': str(today)},
            {'key': 'last_month', 'label': _('Last month'), 'from': str(last_month_end.replace(day=1)),
             'to': str(last_month_end)},
            {'key': 'quarter', 'label': _('This quarter'), 'from': str(q_start), 'to': str(today)},
            {'key': 'year', 'label': _('This year'), 'from': str(date(today.year, 1, 1)), 'to': str(today)},
            {'key': 'last_year', 'label': _('Last year'), 'from': str(date(today.year - 1, 1, 1)),
             'to': str(date(today.year - 1, 12, 31))},
        ]


MENU_LINKS = [
    ('account.menu_finance', 'flag_accounting.action_flag_overview', None),
    ('account.menu_board_journal_1', 'flag_accounting.action_flag_overview', None),
    ('account.menu_action_account_form', 'flag_accounting.action_flag_coa', None),
    ('accounting_pdf_reports.menu_account_report_bs', 'flag_accounting.action_flag_report_bs', 'Balance Sheet'),
    ('accounting_pdf_reports.menu_account_report_pl', 'flag_accounting.action_flag_report_pl', 'Profit and Loss'),
    ('accounting_pdf_reports.menu_general_balance_report', 'flag_accounting.action_flag_report_tb', 'Trial Balance'),
    ('accounting_pdf_reports.menu_general_ledger', 'flag_accounting.action_flag_report_gl', 'General Ledger'),
]
BACKUP_KEY = 'flag_accounting.menu_backup'


class FlagFinancialReportMenus(models.AbstractModel):
    _inherit = 'flag.financial.report'

    @api.model
    def _flag_link_menus(self):
        """Open the Flag screens from the usual menus. The original actions are saved so the
        uninstall hook can put them back. Missing report menus are created under Reporting."""
        import json
        params = self.env['ir.config_parameter'].sudo()
        backup = json.loads(params.get_param(BACKUP_KEY) or '{}')
        reporting = self.env.ref('account.menu_finance_reports', raise_if_not_found=False)
        for seq, (menu_xmlid, action_xmlid, name) in enumerate(MENU_LINKS):
            action = self.env.ref(action_xmlid)
            menu = self.env.ref(menu_xmlid, raise_if_not_found=False)
            if menu:
                if str(menu.id) not in backup and menu.action and menu.action != action:
                    backup[str(menu.id)] = '%s,%s' % (menu.action._name, menu.action.id)
                menu.sudo().action = action
            elif name and reporting:
                own = self.env['ir.ui.menu'].sudo().search([('action', '=', '%s,%s' % (action._name, action.id))], limit=1)
                if not own:
                    own = self.env['ir.ui.menu'].sudo().create({
                        'name': name, 'parent_id': reporting.id, 'action': '%s,%s' % (action._name, action.id),
                        'sequence': 1 + seq,
                    })
                    backup['created_%s' % own.id] = ''
        params.set_param(BACKUP_KEY, json.dumps(backup))

    @api.model
    def _flag_unlink_menus(self):
        import json
        params = self.env['ir.config_parameter'].sudo()
        backup = json.loads(params.get_param(BACKUP_KEY) or '{}')
        Menu = self.env['ir.ui.menu'].sudo()
        for key, ref in backup.items():
            if key.startswith('created_'):
                Menu.browse(int(key[8:])).exists().unlink()
                continue
            menu = Menu.browse(int(key)).exists()
            model, rid = ref.split(',')
            if menu and self.env[model].browse(int(rid)).exists():
                menu.action = ref
        params.set_param(BACKUP_KEY, False)
