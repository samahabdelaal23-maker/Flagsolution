from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_amount, format_date, formatLang

TITLES = {
    'bs': 'Balance Sheet',
    'pl': 'Profit and Loss',
    'tb': 'Trial Balance',
    'gl': 'General Ledger',
    'partner_ledger': 'Partner Ledger',
    'aged': 'Aged Partner Balance',
    'aged_rec': 'Aged Receivable',
    'aged_pay': 'Aged Payable',
    'cf': 'Cash Flow Statement',
    'es': 'Executive Summary',
    'tax': 'Tax Report',
}
GL_LINE_LIMIT = 2000
PARTNER_TYPES = {
    'customer': ['asset_receivable'],
    'vendor': ['liability_payable'],
    'all': ['asset_receivable', 'liability_payable'],
}
AGED_BUCKETS = ['At Date', '1-30', '31-60', '61-90', '91-120', 'Older']

# Standard layout of the balance sheet. Each entry:
# (id, label, kind, content) - kind is 'header', 'section', 'leaf', 'total' or 'grand'.
# A leaf lists account types; sign -1 shows credit balances as positive.
BS_LAYOUT = [
    ('assets', 'ASSETS', 'header', None),
    ('current_assets', 'Current Assets', 'section', None),
    ('bank_cash', 'Bank and Cash Accounts', 'leaf', (['asset_cash'], 1, 'current_assets')),
    ('receivables', 'Receivables', 'leaf', (['asset_receivable'], 1, 'current_assets')),
    ('current', 'Current Assets', 'leaf', (['asset_current'], 1, 'current_assets')),
    ('prepayments', 'Prepayments', 'leaf', (['asset_prepayments'], 1, 'current_assets')),
    ('total_current_assets', 'Total Current Assets', 'total', ['bank_cash', 'receivables', 'current', 'prepayments']),
    ('fixed_assets', 'Plus Fixed Assets', 'leaf', (['asset_fixed'], 1, 'assets')),
    ('non_current_assets', 'Plus Non-current Assets', 'leaf', (['asset_non_current'], 1, 'assets')),
    ('total_assets', 'Total ASSETS', 'grand', ['total_current_assets', 'fixed_assets', 'non_current_assets']),

    ('liabilities', 'LIABILITIES', 'header', None),
    ('current_liabilities', 'Current Liabilities', 'section', None),
    ('cur_liab', 'Current Liabilities', 'leaf',
     (['liability_current', 'liability_credit_card'], -1, 'current_liabilities')),
    ('payables', 'Payables', 'leaf', (['liability_payable'], -1, 'current_liabilities')),
    ('total_current_liabilities', 'Total Current Liabilities', 'total', ['cur_liab', 'payables']),
    ('non_current_liabilities', 'Plus Non-current Liabilities', 'leaf',
     (['liability_non_current'], -1, 'liabilities')),
    ('total_liabilities', 'Total LIABILITIES', 'grand', ['total_current_liabilities', 'non_current_liabilities']),

    ('equity', 'EQUITY', 'header', None),
    ('unallocated', 'Unallocated Earnings', 'section', None),
    ('current_earnings', 'Current Year Unallocated Earnings', 'leaf', ('current_earnings', -1, 'unallocated')),
    ('previous_earnings', 'Previous Years Unallocated Earnings', 'leaf', ('previous_earnings', -1, 'unallocated')),
    ('total_unallocated', 'Total Unallocated Earnings', 'total', ['current_earnings', 'previous_earnings']),
    ('retained', 'Retained Earnings', 'leaf', (['equity'], -1, 'equity')),
    ('total_equity', 'Total EQUITY', 'grand', ['total_unallocated', 'retained']),

    ('liab_equity', 'LIABILITIES + EQUITY', 'grand', ['total_liabilities', 'total_equity']),
]

PL_LAYOUT = [
    ('revenue', 'Revenue', 'header', None),
    ('operating_income', 'Operating Income', 'leaf', (['income'], -1, 'revenue')),
    ('cost_of_revenue', 'Cost of Revenue', 'leaf', (['expense_direct_cost'], 1, 'revenue')),
    ('gross_profit', 'Gross Profit', 'total', [('operating_income', 1), ('cost_of_revenue', -1)]),
    ('expenses', 'Expenses', 'header', None),
    ('operating_expenses', 'Less Operating Expenses', 'leaf', (['expense'], 1, 'expenses')),
    ('operating_result', 'Operating Income', 'total', [('gross_profit', 1), ('operating_expenses', -1)]),
    ('other_income', 'Plus Other Income', 'leaf', (['income_other'], -1, 'expenses')),
    ('other_expenses', 'Less Other Expenses', 'leaf', (['expense_depreciation'], 1, 'expenses')),
    ('net_profit', 'NET PROFIT', 'grand',
     [('operating_result', 1), ('other_income', 1), ('other_expenses', -1)]),
]


class SawaFinancialReport(models.AbstractModel):
    _name = 'sawa.financial.report'
    _description = 'Sawa on-screen financial reports'

    # ---------------------------------------------------------------- options
    @api.model
    def _check_rights(self):
        if not self.env.user.has_group('account.group_account_readonly') and \
                not self.env.user.has_group('account.group_account_invoice'):
            raise UserError(_('You are not allowed to see accounting reports.'))

    @api.model
    def sawa_default_options(self, kind):
        today = fields.Date.context_today(self)
        return {
            'kind': kind,
            'date_from': str(date(today.year, 1, 1)),
            'date_to': str(today),
            'preset': 'year',
            'comparison': 'none',  # none / previous_period / previous_year
            'journal_ids': [],     # empty = all journals
            'include_draft': False,
            'hide_zero': True,
            'partner_ids': [],     # empty = all partners
            'partner_type': {'aged_rec': 'customer', 'aged_pay': 'vendor'}.get(kind, 'all'),
        }

    @api.model
    def sawa_filters(self):
        company = self.env.company
        journals = self.env['account.journal'].search([('company_id', 'in', company._accessible_branches().ids
                                                        if hasattr(company, '_accessible_branches')
                                                        else company.ids)], order='sequence, name')
        return {
            'journals': [{'id': j.id, 'name': j.name, 'code': j.code, 'type': j.type} for j in journals],
            'presets': self.sawa_date_presets(),
        }

    @api.model
    def _normalize(self, kind, options):
        opts = self.sawa_default_options(kind)
        opts.update({k: v for k, v in (options or {}).items() if v is not None})
        opts['kind'] = kind
        opts['date_to'] = fields.Date.to_date(opts['date_to'])
        opts['date_from'] = fields.Date.to_date(opts['date_from']) or date(opts['date_to'].year, 1, 1)
        return opts

    @api.model
    def _base_domain(self, opts):
        company = self.env.company
        companies = company._accessible_branches() if hasattr(company, '_accessible_branches') else company
        states = ['posted', 'draft'] if opts.get('include_draft') else ['posted']
        dom = [('company_id', 'in', companies.ids or company.ids), ('parent_state', 'in', states)]
        if opts.get('journal_ids'):
            dom.append(('journal_id', 'in', opts['journal_ids']))
        if opts.get('partner_ids'):
            dom.append(('partner_id', 'in', opts['partner_ids']))
        return dom

    @api.model
    def _sums(self, domain):
        rows = self.env['account.move.line']._read_group(
            domain, ['account_id'], ['debit:sum', 'credit:sum', 'balance:sum'])
        return {acc.id: (debit, credit, balance) for acc, debit, credit, balance in rows}

    def _fiscal_year_start(self, d):
        company = self.env.company
        if hasattr(company, 'compute_fiscalyear_dates'):
            return company.compute_fiscalyear_dates(d)['date_from']
        return date(d.year, 1, 1)

    @api.model
    def _periods(self, opts):
        """Main period first, then the comparison period if any."""
        kind = opts['kind']
        d_from, d_to = opts['date_from'], opts['date_to']
        periods = [(d_from, d_to)]
        comp = opts.get('comparison')
        if kind in ('bs', 'pl', 'cf') and comp in ('previous_period', 'previous_year'):
            if comp == 'previous_year':
                periods.append((d_from - relativedelta(years=1), d_to - relativedelta(years=1)))
            else:
                months = (d_to.year - d_from.year) * 12 + d_to.month - d_from.month + 1
                if kind == 'bs' or d_from.day != 1:
                    length = (d_to - d_from).days + 1
                    periods.append((d_from - timedelta(days=length), d_from - timedelta(days=1)))
                else:
                    start = d_from - relativedelta(months=months)
                    periods.append((start, d_from - timedelta(days=1)))
        return periods

    def _period_label(self, kind, d_from, d_to):
        if kind == 'bs':
            return _('As of %s', format_date(self.env, d_to))
        return '%s - %s' % (format_date(self.env, d_from), format_date(self.env, d_to))

    # ------------------------------------------------------------- the lines
    @api.model
    def sawa_report(self, kind, options=None):
        self._check_rights()
        if kind not in TITLES:
            raise UserError(_('Unknown report.'))
        opts = self._normalize(kind, options)
        periods = self._periods(opts)
        if kind == 'bs':
            lines = self._lines_structured(opts, periods, BS_LAYOUT)
        elif kind == 'pl':
            lines = self._lines_structured(opts, periods, PL_LAYOUT)
        elif kind == 'tb':
            lines = self._lines_tb(opts)
        elif kind == 'gl':
            lines = self._lines_gl(opts)
        elif kind == 'partner_ledger':
            lines = self._lines_partner_ledger(opts)
        elif kind == 'cf':
            lines = self._lines_cf(opts, periods)
        elif kind == 'es':
            lines = self._lines_es(opts)
        elif kind == 'tax':
            lines = self._lines_tax(opts)
        else:
            lines = self._lines_aged(opts)
        if kind == 'es':
            columns = [{'label': self._period_label(kind, opts['date_from'], opts['date_to']), 'sub': _('Value')}]
        elif kind == 'tax':
            columns = [{'label': _('Net'), 'sub': _('Taxable amount')}, {'label': _('Tax'), 'sub': _('Tax amount')}]
        elif kind in ('bs', 'pl', 'cf'):
            columns = [{'label': self._period_label(kind, f, t), 'sub': _('Balance')} for f, t in periods]
            if len(periods) > 1:
                columns.append({'label': '%', 'sub': _('Variation')})
        elif kind == 'tb':
            columns = [{'label': _('Initial Debit'), 'sub': ''}, {'label': _('Initial Credit'), 'sub': ''},
                       {'label': _('Debit'), 'sub': ''}, {'label': _('Credit'), 'sub': ''},
                       {'label': _('End Debit'), 'sub': ''}, {'label': _('End Credit'), 'sub': ''}]
        elif kind == 'partner_ledger':
            columns = [{'label': _('Date'), 'sub': '', 'text': True}, {'label': _('JRNL'), 'sub': '', 'text': True},
                       {'label': _('Account'), 'sub': '', 'text': True}, {'label': _('Ref'), 'sub': '', 'text': True},
                       {'label': _('Due Date'), 'sub': '', 'text': True}, {'label': _('Debit'), 'sub': ''},
                       {'label': _('Credit'), 'sub': ''}, {'label': _('Balance'), 'sub': ''}]
        elif kind in ('aged', 'aged_rec', 'aged_pay'):
            columns = [{'label': _('Invoice Date'), 'sub': '', 'text': True}, {'label': _('Due Date'), 'sub': '', 'text': True}] + \
                [{'label': _(b), 'sub': ''} for b in AGED_BUCKETS] + [{'label': _('Total'), 'sub': ''}]  # noqa
        else:
            columns = [{'label': _('Date'), 'sub': '', 'text': True}, {'label': _('Communication'), 'sub': '', 'text': True},
                       {'label': _('Partner'), 'sub': '', 'text': True}, {'label': _('Debit'), 'sub': ''},
                       {'label': _('Credit'), 'sub': ''}, {'label': _('Balance'), 'sub': ''}]
        draft_count = self.env['account.move'].search_count([
            ('company_id', '=', self.env.company.id), ('state', '=', 'draft'),
            ('date', '<=', opts['date_to'])] + ([] if kind in ('bs', 'aged', 'aged_rec', 'aged_pay')
                                               else [('date', '>=', opts['date_from'])]))
        if kind in ('aged', 'aged_rec', 'aged_pay'):
            period_label = _('As of %s', format_date(self.env, opts['date_to']))
        else:
            period_label = self._period_label(kind, opts['date_from'], opts['date_to'])
        return {
            'kind': kind,
            'title': _(TITLES[kind]),  # noqa
            'company': self.env.company.name,
            'currency_id': self.env.company.currency_id.id,
            'options': dict(opts, date_from=str(opts['date_from']), date_to=str(opts['date_to'])),
            'columns': columns,
            'lines': lines,
            'unposted': draft_count,
            'period_label': period_label,
        }

    def _money(self, v):
        return format_amount(self.env, v or 0.0, self.env.company.currency_id)

    def _num(self, v):
        """Amount without the currency sign, like the standard reports."""
        cur = self.env.company.currency_id
        return formatLang(self.env, cur.round(v or 0.0) + 0.0, digits=cur.decimal_places)

    def _type_values(self, opts, d_from, d_to, kind):
        """Balances per account for one period, plus the two earnings figures."""
        base = self._base_domain(opts)
        if kind == 'bs':
            sums = self._sums(base + [('date', '<=', d_to)])
            fy_start = self._fiscal_year_start(d_to)
            pl_now = self._sums(base + [('date', '>=', fy_start), ('date', '<=', d_to),
                                        ('account_id.internal_group', 'in', ('income', 'expense'))])
            pl_before = self._sums(base + [('date', '<', fy_start),
                                           ('account_id.internal_group', 'in', ('income', 'expense'))])
            unaffected = self._sums(base + [('date', '<=', d_to),
                                            ('account_id.account_type', '=', 'equity_unaffected')])
            extra = {
                'current_earnings': sum(v[2] for v in pl_now.values()),
                'previous_earnings': sum(v[2] for v in pl_before.values()) + sum(v[2] for v in unaffected.values()),
            }
        else:
            sums = self._sums(base + [('date', '>=', d_from), ('date', '<=', d_to)])
            extra = {}
        return {k: v[2] for k, v in sums.items()}, extra

    def _lines_structured(self, opts, periods, layout):
        kind = opts['kind']
        Account = self.env['account.account']
        per_period = [self._type_values(opts, f, t, kind) for f, t in periods]
        all_ids = set()
        for bal, _e in per_period:
            all_ids |= set(bal)
        accounts = Account.browse(list(all_ids)).sorted(lambda a: a.code or '')
        lines, values = [], {}
        hide_zero = opts.get('hide_zero')
        current_header = None
        for lid, label, lkind, content in layout:
            line = {'id': lid, 'name': _(label), 'kind': lkind, 'level': 0, 'parent_id': False,  # noqa
                    'unfoldable': False}
            if lkind == 'header':
                current_header = lid
                line['values'] = []
                lines.append(line)
                continue
            if lkind == 'section':
                line.update(level=1, parent_id=current_header, values=[])
                lines.append(line)
                continue
            if lkind in ('total', 'grand'):
                vals = []
                for p in range(len(periods)):
                    total = 0.0
                    for item in content:
                        ref, sign = item if isinstance(item, tuple) else (item, 1)
                        total += sign * values.get(ref, [0.0] * len(periods))[p]
                    vals.append(total)
                values[lid] = vals
                line.update(level=1 if lkind == 'total' else 0, values=self._fmt_values(vals))
                lines.append(line)
                continue
            # leaf
            types, sign, parent = content
            level = 2 if parent != current_header else 1
            children = []
            vals = [0.0] * len(periods)
            if isinstance(types, str):  # earnings
                for p, (_bal, extra) in enumerate(per_period):
                    vals[p] = sign * extra.get(types, 0.0)
            else:
                for acc in accounts.filtered(lambda a: a.account_type in types):
                    acc_vals = [sign * bal.get(acc.id, 0.0) for bal, _e in per_period]
                    for p in range(len(periods)):
                        vals[p] += acc_vals[p]
                    if hide_zero and not any(round(v, 2) for v in acc_vals):
                        continue
                    children.append({
                        'id': 'acc_%s_%s' % (lid, acc.id), 'account_id': acc.id,
                        'name': '%s %s' % (acc.code or '', acc.name), 'kind': 'account',
                        'level': level + 1, 'parent_id': lid, 'unfoldable': False,
                        'values': self._fmt_values(acc_vals),
                    })
            values[lid] = vals
            line.update(level=level, parent_id=parent, unfoldable=bool(children), values=self._fmt_values(vals))
            lines.append(line)
            lines.extend(children)
        return lines

    def _fmt_values(self, vals):
        out = [{'raw': round(v, 6), 'text': self._num(v)} for v in vals]
        if len(vals) == 2:
            cur, prev = vals
            pct = ((cur - prev) / abs(prev) * 100.0) if prev else None
            out.append({'raw': pct or 0.0, 'text': ('%.1f%%' % pct) if pct is not None else 'n/a',
                        'pct': True, 'good': pct is not None and pct >= 0})
        return out

    def _account_rows(self, opts):
        """Initial balance, period debit / credit and end balance per account."""
        base = self._base_domain(opts)
        d_from, d_to = opts['date_from'], opts['date_to']
        fy_start = self._fiscal_year_start(d_from)
        opening = self._sums(base + [('date', '<', d_from),
                                     ('account_id.internal_group', 'not in', ('income', 'expense'))])
        pl_opening = self._sums(base + [('date', '>=', fy_start), ('date', '<', d_from),
                                        ('account_id.internal_group', 'in', ('income', 'expense'))])
        period = self._sums(base + [('date', '>=', d_from), ('date', '<=', d_to)])
        Account = self.env['account.account']
        accounts = Account.browse(list(set(opening) | set(pl_opening) | set(period))).sorted(
            lambda a: a.code or '')
        rows = []
        for acc in accounts:
            op_d, op_c, op = (pl_opening if acc.internal_group in ('income', 'expense') else opening).get(
                acc.id, (0, 0, 0))
            debit, credit, bal = period.get(acc.id, (0, 0, 0))
            if opts.get('hide_zero') and not (round(op, 2) or round(debit, 2) or round(credit, 2)):
                continue
            rows.append((acc, op, debit, credit, op + bal, op_d, op_c))
        return rows

    def _dc(self, v):
        """A net balance as (debit, credit) columns."""
        return (v, 0.0) if v >= 0 else (0.0, -v)

    def _lines_tb(self, opts):
        lines = []
        totals = [0.0] * 6
        for acc, op, debit, credit, end, _od, _oc in self._account_rows(opts):
            vals = list(self._dc(op)) + [debit, credit] + list(self._dc(end))
            totals = [a + b for a, b in zip(totals, vals)]
            lines.append({'id': 'acc_%s' % acc.id, 'account_id': acc.id, 'name': '%s %s' % (acc.code or '', acc.name),
                          'kind': 'account', 'level': 0, 'parent_id': False, 'unfoldable': False,
                          'values': [{'raw': v, 'text': self._num(v)} for v in vals]})
        lines.append({'id': 'total', 'name': _('Total'), 'kind': 'grand', 'level': 0, 'parent_id': False,
                      'unfoldable': False, 'values': [{'raw': v, 'text': self._num(v)} for v in totals]})
        return lines

    def _lines_gl(self, opts):
        lines = []
        tot_d = tot_c = tot_b = 0.0
        for acc, op, debit, credit, end, op_d, op_c in self._account_rows(opts):
            debit += op_d
            credit += op_c
            tot_d += debit
            tot_c += credit
            tot_b += end
            lines.append({
                'id': 'acc_%s' % acc.id, 'account_id': acc.id, 'name': '%s %s' % (acc.code or '', acc.name),
                'kind': 'account', 'level': 0, 'parent_id': False, 'unfoldable': True, 'opening': op,
                'lazy': 'gl', 'lazy_id': acc.id,
                'values': [{'text': ''}, {'text': ''}, {'text': ''},
                           {'raw': debit, 'text': self._num(debit)}, {'raw': credit, 'text': self._num(credit)},
                           {'raw': end, 'text': self._num(end)}],
            })
        lines.append({'id': 'total', 'name': _('Total'), 'kind': 'grand', 'level': 0, 'parent_id': False,
                      'unfoldable': False,
                      'values': [{'text': ''}, {'text': ''}, {'text': ''}, {'raw': tot_d, 'text': self._num(tot_d)},
                                 {'raw': tot_c, 'text': self._num(tot_c)}, {'raw': tot_b, 'text': self._num(tot_b)}]})
        return lines

    @api.model
    def sawa_gl_lines(self, account_id, options=None):
        """Journal items of one account, with the initial balance first."""
        self._check_rights()
        opts = self._normalize('gl', options)
        account = self.env['account.account'].browse(account_id)
        base = self._base_domain(opts)
        fy_start = self._fiscal_year_start(opts['date_from'])
        dom_open = base + [('account_id', '=', account_id), ('date', '<', opts['date_from'])]
        if account.internal_group in ('income', 'expense'):
            dom_open.append(('date', '>=', fy_start))
        op_d, op_c, opening = self._sums(dom_open).get(account_id, (0, 0, 0))
        items = self.env['account.move.line'].search(
            base + [('account_id', '=', account_id), ('date', '>=', opts['date_from']),
                    ('date', '<=', opts['date_to'])],
            order='date, move_name, id', limit=GL_LINE_LIMIT + 1)
        running = opening
        rows = [{
            'id': 'init_%s' % account_id, 'name': _('Initial Balance'), 'kind': 'initial', 'level': 1,
            'parent_id': 'acc_%s' % account_id, 'unfoldable': False,
            'values': [{'text': ''}, {'text': ''}, {'text': ''},
                       {'raw': op_d, 'text': self._num(op_d)}, {'raw': op_c, 'text': self._num(op_c)},
                       {'raw': opening, 'text': self._num(opening)}],
        }]
        for l in items[:GL_LINE_LIMIT]:
            running += l.balance
            comm = ' - '.join(filter(None, [l.move_name, l.name if l.name != l.move_name else '']))
            rows.append({
                'id': 'aml_%s' % l.id, 'move_id': l.move_id.id, 'name': l.move_name or '', 'kind': 'move',
                'level': 1, 'parent_id': 'acc_%s' % account_id, 'unfoldable': False,
                'values': [{'text': format_date(self.env, l.date)}, {'text': comm or ''},
                           {'text': l.partner_id.display_name or ''},
                           {'raw': l.debit, 'text': self._num(l.debit) if l.debit else ''},
                           {'raw': l.credit, 'text': self._num(l.credit) if l.credit else ''},
                           {'raw': running, 'text': self._num(running)}],
            })
        return {'lines': rows, 'more': len(items) > GL_LINE_LIMIT}

    @api.model
    def sawa_full_lines(self, kind, options=None):
        """Everything unfolded, for PDF and Excel."""
        data = self.sawa_report(kind, options)
        if kind in ('gl', 'partner_ledger'):
            full = []
            for line in data['lines']:
                full.append(line)
                if line.get('lazy') == 'gl':
                    full.extend(self.sawa_gl_lines(line['lazy_id'], data['options'])['lines'])
                elif line.get('lazy') == 'partner':
                    full.extend(self.sawa_partner_lines(line['lazy_id'], data['options'])['lines'])
            data['lines'] = full
        return data

    # --------------------------------------------------------- partner reports
    @api.model
    def sawa_partner_search(self, term='', partner_type='all', limit=40):
        Partner = self.env['res.partner']
        dom = [('parent_id', '=', False)]
        if partner_type == 'customer':
            dom.append(('customer_rank', '>', 0))
        elif partner_type == 'vendor':
            dom.append(('supplier_rank', '>', 0))
        else:
            dom += ['|', ('customer_rank', '>', 0), ('supplier_rank', '>', 0)]
        if term:
            dom.append(('name', 'ilike', term))
        partners = Partner.search(dom, order='name', limit=limit)
        if not partners and not term:
            partners = Partner.search([('parent_id', '=', False), ('is_company', '=', True)], order='name', limit=limit)
        return [{'id': p.id, 'name': p.display_name} for p in partners]

    @api.model
    def sawa_partner_names(self, ids):
        return [{'id': p.id, 'name': p.display_name} for p in self.env['res.partner'].browse(ids).exists()]

    def _partner_domain(self, opts):
        types = PARTNER_TYPES.get(opts.get('partner_type') or 'all', PARTNER_TYPES['all'])
        return self._base_domain(opts) + [('account_id.account_type', 'in', types)]

    def _by_partner(self, domain):
        rows = self.env['account.move.line']._read_group(
            domain, ['partner_id'], ['debit:sum', 'credit:sum', 'balance:sum'])
        return {(p.id or 0): (d, c, b, p) for p, d, c, b in rows}

    def _lines_partner_ledger(self, opts):
        dom = self._partner_domain(opts)
        opening = self._by_partner(dom + [('date', '<', opts['date_from'])])
        period = self._by_partner(dom + [('date', '>=', opts['date_from']), ('date', '<=', opts['date_to'])])
        partners = {}
        for pid, vals in list(opening.items()) + list(period.items()):
            partners[pid] = vals[3]
        lines = []
        tot_d = tot_c = tot_b = 0.0
        for pid, partner in sorted(partners.items(), key=lambda x: (x[1].display_name or '~').lower()):
            op_d, op_c, op = opening.get(pid, (0, 0, 0))[:3]
            debit, credit, bal = period.get(pid, (0, 0, 0))[:3]
            end = op + bal
            debit += op_d
            credit += op_c
            if opts.get('hide_zero') and not (round(op, 2) or round(debit, 2) or round(credit, 2)):
                continue
            tot_d += debit
            tot_c += credit
            tot_b += end
            blank = [{'text': ''}] * 5
            lines.append({
                'id': 'partner_%s' % pid, 'name': partner.display_name if pid else _('Unknown Partner'),
                'kind': 'account', 'level': 0, 'parent_id': False, 'unfoldable': True,
                'lazy': 'partner', 'lazy_id': pid,
                'values': blank + [{'raw': debit, 'text': self._num(debit)}, {'raw': credit, 'text': self._num(credit)},
                                   {'raw': end, 'text': self._num(end)}],
            })
        lines.append({'id': 'total', 'name': _('Total'), 'kind': 'grand', 'level': 0, 'parent_id': False,
                      'unfoldable': False,
                      'values': [{'text': ''}] * 5 + [{'raw': tot_d, 'text': self._num(tot_d)},
                                                      {'raw': tot_c, 'text': self._num(tot_c)},
                                                      {'raw': tot_b, 'text': self._num(tot_b)}]})
        return lines

    @api.model
    def sawa_partner_lines(self, partner_id, options=None):
        self._check_rights()
        opts = self._normalize('partner_ledger', options)
        dom = self._partner_domain(opts) + [('partner_id', '=', partner_id or False)]
        op_rows = self._by_partner(dom + [('date', '<', opts['date_from'])]).values()
        op_d = sum(v[0] for v in op_rows)
        op_c = sum(v[1] for v in op_rows)
        opening = sum(v[2] for v in op_rows)
        items = self.env['account.move.line'].search(
            dom + [('date', '>=', opts['date_from']), ('date', '<=', opts['date_to'])],
            order='date, move_name, id', limit=GL_LINE_LIMIT + 1)
        parent = 'partner_%s' % (partner_id or 0)
        running = opening
        rows = [{
            'id': 'pinit_%s' % (partner_id or 0), 'name': _('Initial Balance'), 'kind': 'initial', 'level': 1,
            'parent_id': parent, 'unfoldable': False,
            'values': [{'text': ''}] * 5 + [{'raw': op_d, 'text': self._num(op_d)},
                                            {'raw': op_c, 'text': self._num(op_c)},
                                            {'raw': opening, 'text': self._num(opening)}],
        }]
        for l in items[:GL_LINE_LIMIT]:
            running += l.balance
            rows.append({
                'id': 'paml_%s' % l.id, 'move_id': l.move_id.id, 'name': l.move_name or '', 'kind': 'move',
                'level': 1, 'parent_id': parent, 'unfoldable': False,
                'values': [{'text': format_date(self.env, l.date)}, {'text': l.journal_id.code or ''},
                           {'text': l.account_id.code or ''}, {'text': l.ref or l.name or ''},
                           {'text': format_date(self.env, l.date_maturity) if l.date_maturity else ''},
                           {'raw': l.debit, 'text': self._num(l.debit) if l.debit else ''},
                           {'raw': l.credit, 'text': self._num(l.credit) if l.credit else ''},
                           {'raw': running, 'text': self._num(running)}],
            })
        return {'lines': rows, 'more': len(items) > GL_LINE_LIMIT}

    def _lines_aged(self, opts):
        kind = opts['kind']
        ptype = {'aged_rec': 'customer', 'aged_pay': 'vendor'}.get(kind) or opts.get('partner_type') or 'all'
        opts = dict(opts, partner_type=ptype)
        sign = -1 if kind == 'aged_pay' else 1
        d_to = opts['date_to']
        dom = self._partner_domain(opts) + [('date', '<=', d_to), ('reconciled', '=', False),
                                            ('amount_residual', '!=', 0)]
        items = self.env['account.move.line'].search(dom, order='partner_id, date_maturity, id')
        nb = len(AGED_BUCKETS)
        partners = {}
        for l in items:
            due = l.date_maturity or l.date
            days = (d_to - due).days
            idx = 0 if days <= 0 else 1 if days <= 30 else 2 if days <= 60 else 3 if days <= 90 \
                else 4 if days <= 120 else 5
            amount = sign * l.amount_residual
            pid = l.partner_id.id or 0
            entry = partners.setdefault(pid, {'partner': l.partner_id, 'vals': [0.0] * nb, 'lines': []})
            entry['vals'][idx] += amount
            row = [0.0] * nb
            row[idx] = amount
            entry['lines'].append((l, row))
        lines = []
        totals = [0.0] * nb
        for pid, entry in sorted(partners.items(), key=lambda x: (x[1]['partner'].display_name or '~').lower()):
            vals = entry['vals']
            totals = [a + b for a, b in zip(totals, vals)]
            parent = 'apartner_%s' % pid
            lines.append({
                'id': parent, 'name': entry['partner'].display_name if pid else _('Unknown Partner'),
                'kind': 'account', 'level': 0, 'parent_id': False, 'unfoldable': True,
                'values': [{'text': ''}, {'text': ''}] + self._aged_vals(vals),
            })
            for l, row in entry['lines']:
                lines.append({
                    'id': 'aaml_%s' % l.id, 'move_id': l.move_id.id, 'kind': 'move', 'level': 1,
                    'parent_id': parent, 'unfoldable': False,
                    'name': ' - '.join(filter(None, [l.move_name, l.ref if l.ref != l.move_name else ''])),
                    'values': [{'text': format_date(self.env, l.move_id.invoice_date or l.date)},
                               {'text': format_date(self.env, l.date_maturity) if l.date_maturity else ''}]
                    + self._aged_vals(row, blank_zero=True),
                })
        lines.append({'id': 'total', 'name': _('Total'), 'kind': 'grand', 'level': 0, 'parent_id': False,
                      'unfoldable': False, 'values': [{'text': ''}, {'text': ''}] + self._aged_vals(totals)})
        return lines

    def _aged_vals(self, vals, blank_zero=False):
        out = [{'raw': v, 'text': '' if (blank_zero and not v) else self._num(v)} for v in vals]
        total = sum(vals)
        out.append({'raw': total, 'text': self._num(total)})
        return out

    @api.model
    def sawa_open_account(self, account_id, options=None):
        opts = self._normalize((options or {}).get('kind') or 'gl', options)
        dom = self._base_domain(opts) + [('account_id', '=', account_id), ('date', '<=', opts['date_to'])]
        if opts['kind'] != 'bs':
            dom.append(('date', '>=', opts['date_from']))
        account = self.env['account.account'].browse(account_id)
        return {
            'type': 'ir.actions.act_window', 'name': '%s %s' % (account.code or '', account.name),
            'res_model': 'account.move.line', 'views': [[False, 'list'], [False, 'form']], 'domain': dom,
            'context': {'search_default_group_by_move': 0},
        }

    @api.model
    def sawa_open_unposted(self, options=None):
        opts = self._normalize((options or {}).get('kind') or 'bs', options)
        dom = [('company_id', '=', self.env.company.id), ('state', '=', 'draft'), ('date', '<=', opts['date_to'])]
        if opts['kind'] != 'bs':
            dom.append(('date', '>=', opts['date_from']))
        return {'type': 'ir.actions.act_window', 'name': _('Unposted entries'), 'res_model': 'account.move',
                'views': [[False, 'list'], [False, 'form']], 'domain': dom}

    @api.model
    def sawa_date_presets(self):
        today = fields.Date.context_today(self)
        q_start = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
        month_start = today.replace(day=1)
        last_month_end = month_start - timedelta(days=1)
        return [
            {'key': 'today', 'label': _('Today'), 'from': str(date(today.year, 1, 1)), 'to': str(today)},
            {'key': 'month', 'label': _('This month'), 'from': str(month_start), 'to': str(today)},
            {'key': 'last_month', 'label': _('Last month'), 'from': str(last_month_end.replace(day=1)),
             'to': str(last_month_end)},
            {'key': 'quarter', 'label': _('This quarter'), 'from': str(q_start), 'to': str(today)},
            {'key': 'year', 'label': _('This year'), 'from': str(date(today.year, 1, 1)), 'to': str(today)},
            {'key': 'last_year', 'label': _('Last year'), 'from': str(date(today.year - 1, 1, 1)),
             'to': str(date(today.year - 1, 12, 31))},
        ]


class SawaFinancialReportPdf(models.AbstractModel):
    _name = 'report.sawatech_accounting.report_financial_pdf'
    _description = 'Sawa financial report (PDF)'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        kind = data.get('kind') or 'bs'
        report = self.env['sawa.financial.report'].sawa_full_lines(kind, data.get('options') or {})
        return {'doc_ids': docids, 'report': report, 'company': self.env.company}


MENU_LINKS = [
    ('account.menu_finance', 'sawatech_accounting.action_sawa_overview', None),
    ('account.menu_board_journal_1', 'sawatech_accounting.action_sawa_overview', None),
    ('account.menu_action_account_form', 'sawatech_accounting.action_sawa_coa', None),
    ('accounting_pdf_reports.menu_account_report_bs', 'sawatech_accounting.action_sawa_report_bs', 'Balance Sheet'),
    ('accounting_pdf_reports.menu_account_report_pl', 'sawatech_accounting.action_sawa_report_pl', 'Profit and Loss'),
    ('accounting_pdf_reports.menu_general_balance_report', 'sawatech_accounting.action_sawa_report_tb', 'Trial Balance'),
    ('accounting_pdf_reports.menu_general_ledger', 'sawatech_accounting.action_sawa_report_gl', 'General Ledger'),
]
# Reports found by name under Reporting (relinked if the accounting reports module has them, created if not)
STATEMENT_MENUS = [
    ('Cash Flow Statement', 'sawatech_accounting.action_sawa_report_cf', 3),
    ('Executive Summary', 'sawatech_accounting.action_sawa_report_es', 4),
    ('Tax Report', 'sawatech_accounting.action_sawa_report_tax', 5),
]
BACKUP_KEY = 'sawatech_accounting.menu_backup'
PARTNER_MENUS = [
    ('Partner Ledger', 'sawatech_accounting.action_sawa_report_partner_ledger'),
    ('Aged Partner Balance', 'sawatech_accounting.action_sawa_report_aged'),
    ('Aged Receivable', 'sawatech_accounting.action_sawa_report_aged_rec'),
    ('Aged Payable', 'sawatech_accounting.action_sawa_report_aged_pay'),
]


class SawaFinancialReportMenus(models.AbstractModel):
    _inherit = 'sawa.financial.report'

    @api.model
    def _sawa_link_menus(self):
        """Open the Sawa screens from the usual menus. The original actions are saved so the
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
        # partner reports of the accounting reports module, found by name under "Partner Reports"
        Menu = self.env['ir.ui.menu'].sudo()
        for name, action_xmlid in PARTNER_MENUS:
            action = self.env.ref(action_xmlid)
            for menu in Menu.search([('name', '=', name), ('parent_id.name', '=', 'Partner Reports')]):
                if str(menu.id) not in backup and menu.action and menu.action != action:
                    backup[str(menu.id)] = '%s,%s' % (menu.action._name, menu.action.id)
                menu.action = action
        if reporting:
            for name, action_xmlid, seq in STATEMENT_MENUS:
                action = self.env.ref(action_xmlid)
                ref = '%s,%s' % (action._name, action.id)
                found = Menu.search([('name', '=', name), ('id', 'child_of', reporting.id)])
                if found:
                    for menu in found:
                        if str(menu.id) not in backup and menu.action and menu.action != action:
                            backup[str(menu.id)] = '%s,%s' % (menu.action._name, menu.action.id)
                        menu.action = action
                elif not Menu.search([('action', '=', ref)], limit=1):
                    own = Menu.create({'name': name, 'parent_id': reporting.id, 'action': ref, 'sequence': seq})
                    backup['created_%s' % own.id] = ''
        params.set_param(BACKUP_KEY, json.dumps(backup))

    @api.model
    def _sawa_unlink_menus(self):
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
