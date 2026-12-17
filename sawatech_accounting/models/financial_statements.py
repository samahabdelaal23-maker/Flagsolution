"""Cash Flow Statement, Executive Summary and Tax Report, on the same screen and PDF as the other reports."""
from odoo import _, api, models

# Cash flow, direct method. The cash side of every payment is a "liquidity" account (bank, cash and the
# outstanding receipts / payments accounts); the other side tells where the money came from or went to.
CF_GROUPS = [
    # (id, label, account types, section)
    ('cf_customers', 'Cash received from customers', ['asset_receivable'], 'operating'),
    ('cf_suppliers', 'Cash paid to suppliers', ['liability_payable'], 'operating'),
    ('cf_income', 'Other operating income received', ['income', 'income_other'], 'operating'),
    ('cf_expenses', 'Cash paid for operating expenses', ['expense', 'expense_direct_cost', 'expense_depreciation'],
     'operating'),
    ('cf_current', 'Taxes, deposits and other current items',
     ['asset_current', 'asset_prepayments', 'liability_current', 'liability_credit_card'], 'operating'),
    ('cf_fixed', 'Purchase and sale of fixed assets', ['asset_fixed'], 'investing'),
    ('cf_non_current', 'Other long-term investments', ['asset_non_current'], 'investing'),
    ('cf_loans', 'Loans and long-term liabilities', ['liability_non_current'], 'financing'),
    ('cf_equity', 'Capital and owners\' contributions / drawings', ['equity', 'equity_unaffected'], 'financing'),
]
CF_SECTIONS = [
    ('operating', 'Cash flows from operating activities', 'Net cash from operating activities'),
    ('investing', 'Cash flows from investing activities', 'Net cash from investing activities'),
    ('financing', 'Cash flows from financing activities', 'Net cash from financing activities'),
]


class SawaFinancialStatements(models.AbstractModel):
    _inherit = 'sawa.financial.report'

    # ------------------------------------------------------------ cash flow
    def _liquidity_accounts(self):
        company = self.env.company
        companies = company._accessible_branches() if hasattr(company, '_accessible_branches') else company
        accounts = self.env['account.account'].search([('account_type', '=', 'asset_cash')])
        journals = self.env['account.journal'].search([('type', 'in', ('bank', 'cash', 'credit')),
                                                       ('company_id', 'in', companies.ids)])
        accounts |= journals.default_account_id
        accounts |= self.env['account.payment.method.line'].search(
            [('journal_id', 'in', journals.ids)]).payment_account_id
        # outstanding receipts / payments accounts actually used by payments
        for (acc,) in self.env['account.payment']._read_group(
                [('company_id', 'in', companies.ids), ('outstanding_account_id', '!=', False)],
                ['outstanding_account_id']):
            accounts |= acc
        for comp in companies:
            for fname in ('account_journal_payment_debit_account_id', 'account_journal_payment_credit_account_id'):
                if fname in comp._fields:
                    accounts |= comp[fname]
        return accounts

    def _cash_flows(self, opts, d_from, d_to):
        """Beginning cash, end cash (per liquidity account) and the flows per counterpart account."""
        base = self._base_domain(opts)
        liq = self._liquidity_accounts()
        AML = self.env['account.move.line']
        begin = {a.id: b for a, b in AML._read_group(base + [('account_id', 'in', liq.ids), ('date', '<', d_from)],
                                                       ['account_id'], ['balance:sum'])}
        end = {a.id: b for a, b in AML._read_group(base + [('account_id', 'in', liq.ids), ('date', '<=', d_to)],
                                                     ['account_id'], ['balance:sum'])}
        moves = [m.id for (m,) in AML._read_group(
            base + [('account_id', 'in', liq.ids), ('date', '>=', d_from), ('date', '<=', d_to)], ['move_id'])]
        flows = {}
        if moves:
            for acc, bal in AML._read_group(base + [('move_id', 'in', moves), ('account_id', 'not in', liq.ids)],
                                            ['account_id'], ['balance:sum']):
                flows[acc.id] = -bal  # money in is positive
        return begin, end, flows

    def _lines_cf(self, opts, periods):
        Account = self.env['account.account']
        data = [self._cash_flows(opts, f, t) for f, t in periods]
        n = len(periods)
        hide_zero = opts.get('hide_zero')
        lines = []

        def account_children(parent, per_account_list, level):
            ids = set()
            for per in per_account_list:
                ids |= set(per)
            out = []
            for acc in Account.browse(list(ids)).sorted(lambda a: a.code or ''):
                vals = [per.get(acc.id, 0.0) for per in per_account_list]
                if hide_zero and not any(round(v, 2) for v in vals):
                    continue
                out.append({'id': 'acc_%s_%s' % (parent, acc.id), 'account_id': acc.id,
                            'name': '%s %s' % (acc.code or '', acc.name), 'kind': 'account', 'level': level,
                            'parent_id': parent, 'unfoldable': False, 'values': self._fmt_values(vals)})
            return out

        # beginning
        begins = [d[0] for d in data]
        kids = account_children('cf_begin', begins, 1)
        begin_vals = [sum(b.values()) for b in begins]
        lines.append({'id': 'cf_begin', 'name': _('Cash and cash equivalents, beginning of period'), 'kind': 'grand',
                      'level': 0, 'parent_id': False, 'unfoldable': bool(kids), 'values': self._fmt_values(begin_vals)})
        lines.extend(kids)

        types_of = {}
        for acc in Account.browse(list({a for d in data for a in d[2]})):
            types_of[acc.id] = acc.account_type
        grouped = {gid: [dict() for _p in range(n)] for gid, *_r in CF_GROUPS}
        grouped['cf_other'] = [dict() for _p in range(n)]
        for p, (_b, _e, flows) in enumerate(data):
            for acc_id, amount in flows.items():
                gid = next((g[0] for g in CF_GROUPS if types_of.get(acc_id) in g[2]), 'cf_other')
                grouped[gid][p][acc_id] = amount

        net = [0.0] * n
        for sec, label, total_label in CF_SECTIONS:
            lines.append({'id': sec, 'name': _(label), 'kind': 'header', 'level': 0,  # noqa
                          'parent_id': False, 'unfoldable': False, 'values': []})
            sec_total = [0.0] * n
            for gid, glabel, _types, gsec in CF_GROUPS:
                if gsec != sec:
                    continue
                vals = [sum(grouped[gid][p].values()) for p in range(n)]
                kids = account_children(gid, grouped[gid], 2)
                lines.append({'id': gid, 'name': _(glabel), 'kind': 'leaf', 'level': 1, 'parent_id': sec,  # noqa
                              'unfoldable': bool(kids), 'values': self._fmt_values(vals)})
                lines.extend(kids)
                sec_total = [a + b for a, b in zip(sec_total, vals)]
            lines.append({'id': sec + '_total', 'name': _(total_label), 'kind': 'total', 'level': 1,  # noqa
                          'parent_id': False, 'unfoldable': False, 'values': self._fmt_values(sec_total)})
            net = [a + b for a, b in zip(net, sec_total)]
        other = [sum(grouped['cf_other'][p].values()) for p in range(n)]
        if any(round(v, 2) for v in other):
            kids = account_children('cf_other', grouped['cf_other'], 1)
            lines.append({'id': 'cf_other', 'name': _('Unclassified activities'), 'kind': 'leaf', 'level': 0,
                          'parent_id': False, 'unfoldable': bool(kids), 'values': self._fmt_values(other)})
            lines.extend(kids)
            net = [a + b for a, b in zip(net, other)]
        lines.append({'id': 'cf_net', 'name': _('Net increase (decrease) in cash'), 'kind': 'grand', 'level': 0,
                      'parent_id': False, 'unfoldable': False, 'values': self._fmt_values(net)})
        ends = [d[1] for d in data]
        kids = account_children('cf_end', ends, 1)
        lines.append({'id': 'cf_end', 'name': _('Cash and cash equivalents, end of period'), 'kind': 'grand',
                      'level': 0, 'parent_id': False, 'unfoldable': bool(kids),
                      'values': self._fmt_values([sum(e.values()) for e in ends])})
        lines.extend(kids)
        return lines

    # ---------------------------------------------------- executive summary
    def _by_type(self, domain):
        out = {}
        for acc, bal in self.env['account.move.line']._read_group(domain, ['account_id'], ['balance:sum']):
            out[acc.account_type] = out.get(acc.account_type, 0.0) + bal
        return out

    def _lines_es(self, opts):
        d_from, d_to = opts['date_from'], opts['date_to']
        base = self._base_domain(opts)
        per = self._by_type(base + [('date', '>=', d_from), ('date', '<=', d_to)])
        bal = self._by_type(base + [('date', '<=', d_to)])
        g = lambda dct, *ts: sum(dct.get(t, 0.0) for t in ts)  # noqa: E731
        income = -g(per, 'income')
        other_income = -g(per, 'income_other')
        cost = g(per, 'expense_direct_cost')
        expenses = g(per, 'expense', 'expense_depreciation')
        gross = income - cost
        net = income + other_income - cost - expenses
        _b, end, flows = self._cash_flows(opts, d_from, d_to)
        received = sum(v for v in flows.values() if v > 0)
        spent = -sum(v for v in flows.values() if v < 0)
        receivables = g(bal, 'asset_receivable')
        payables = -g(bal, 'liability_payable')
        assets = g(bal, 'asset_receivable', 'asset_cash', 'asset_current', 'asset_non_current',
                   'asset_prepayments', 'asset_fixed')
        liabilities = -g(bal, 'liability_payable', 'liability_credit_card', 'liability_current',
                         'liability_non_current')
        cur_assets = g(bal, 'asset_receivable', 'asset_cash', 'asset_current', 'asset_prepayments')
        cur_liab = -g(bal, 'liability_payable', 'liability_credit_card', 'liability_current')
        days = (d_to - d_from).days + 1

        def money(v):
            return [{'raw': round(v, 6), 'text': self._num(v)}]

        def pct(v):
            return [{'raw': round(v, 2), 'text': '%.1f%%' % v}] if v is not None else [{'text': 'n/a'}]

        def num(v, suffix=''):
            return [{'raw': round(v, 2), 'text': ('%.1f' % (round(v, 1) + 0.0)) + suffix}] if v is not None else [{'text': 'n/a'}]

        div = lambda a, b: (a / b) if b else None  # noqa: E731
        rows = [
            ('es_cash', 'Cash', 'header', []),
            ('es_cash_in', 'Cash received', 'leaf', money(received)),
            ('es_cash_out', 'Cash spent', 'leaf', money(spent)),
            ('es_cash_surplus', 'Cash surplus', 'total', money(received - spent)),
            ('es_cash_end', 'Closing bank and cash balance', 'total', money(sum(end.values()))),
            ('es_profit', 'Profitability', 'header', []),
            ('es_revenue', 'Revenue', 'leaf', money(income)),
            ('es_cost', 'Cost of revenue', 'leaf', money(cost)),
            ('es_gross', 'Gross profit', 'total', money(gross)),
            ('es_expenses', 'Expenses', 'leaf', money(expenses)),
            ('es_other', 'Other income', 'leaf', money(other_income)),
            ('es_net', 'Net profit', 'total', money(net)),
            ('es_bs', 'Balance Sheet', 'header', []),
            ('es_rec', 'Receivables', 'leaf', money(receivables)),
            ('es_pay', 'Payables', 'leaf', money(payables)),
            ('es_net_assets', 'Net assets', 'total', money(assets - liabilities)),
            ('es_perf', 'Performance', 'header', []),
            ('es_gpm', 'Gross profit margin (gross profit / revenue)', 'leaf',
             pct(div(gross * 100, income))),
            ('es_npm', 'Net profit margin (net profit / revenue)', 'leaf', pct(div(net * 100, income))),
            ('es_roi', 'Return on investments (net profit / assets)', 'leaf', pct(div(net * 100, assets))),
            ('es_pos', 'Position', 'header', []),
            ('es_debtor_days', 'Average debtors days', 'leaf', num(div(receivables * days, income))),
            ('es_creditor_days', 'Average creditors days', 'leaf', num(div(payables * days, cost + expenses))),
            ('es_forecast', 'Short term cash forecast (receivables - payables)', 'leaf',
             money(receivables - payables)),
            ('es_current_ratio', 'Current assets to liabilities', 'leaf', num(div(cur_assets, cur_liab))),
        ]
        return [{'id': rid, 'name': _(label), 'kind': kind, 'level': 0 if kind == 'header' else 1,  # noqa
                 'parent_id': False, 'unfoldable': False, 'values': vals} for rid, label, kind, vals in rows]

    # ------------------------------------------------------------ tax report
    def _lines_tax(self, opts):
        d_from, d_to = opts['date_from'], opts['date_to']
        dom = self._base_domain(opts) + [('date', '>=', d_from), ('date', '<=', d_to)]
        AML = self.env['account.move.line']
        base_by_tax, tax_by_tax = {}, {}
        for taxes, bal in AML._read_group(dom + [('tax_ids', '!=', False)], ['tax_ids'], ['balance:sum']):
            for t in taxes:
                base_by_tax[t] = base_by_tax.get(t, 0.0) + bal
        for tax, bal in AML._read_group(dom + [('tax_line_id', '!=', False)], ['tax_line_id'], ['balance:sum']):
            tax_by_tax[tax] = tax_by_tax.get(tax, 0.0) + bal
        taxes = self.env['account.tax'].union(*base_by_tax.keys(), *tax_by_tax.keys()) \
            if (base_by_tax or tax_by_tax) else self.env['account.tax']

        def cells(base, tax):
            return [{'raw': round(base, 6), 'text': self._num(base)}, {'raw': round(tax, 6), 'text': self._num(tax)}]

        lines, totals = [], {}
        for use, label, sign in (('sale', 'Sales', -1), ('purchase', 'Purchases', 1)):
            lines.append({'id': 'tax_' + use, 'name': _(label), 'kind': 'header', 'level': 0,  # noqa
                          'parent_id': False, 'unfoldable': False, 'values': []})
            tb, tt = 0.0, 0.0
            for tax in taxes.filtered(lambda t, u=use: t.type_tax_use == u).sorted(lambda t: (t.sequence, t.name)):
                b, t = sign * base_by_tax.get(tax, 0.0), sign * tax_by_tax.get(tax, 0.0)
                tb, tt = tb + b, tt + t
                lines.append({'id': 'tax_%s' % tax.id, 'name': tax.display_name, 'kind': 'leaf', 'level': 1,
                              'parent_id': 'tax_' + use, 'unfoldable': False, 'values': cells(b, t)})
            lines.append({'id': 'tax_%s_total' % use, 'name': _('Total %s', _(label)), 'kind': 'total',  # noqa
                          'level': 1, 'parent_id': False, 'unfoldable': False, 'values': cells(tb, tt)})
            totals[use] = tt
        due = totals.get('sale', 0.0) - totals.get('purchase', 0.0)
        lines.append({'id': 'tax_due', 'name': _('Net tax due (sales tax - purchase tax)'), 'kind': 'grand',
                      'level': 0, 'parent_id': False, 'unfoldable': False,
                      'values': [{'text': ''}, {'raw': round(due, 6), 'text': self._num(due)}]})
        return lines
