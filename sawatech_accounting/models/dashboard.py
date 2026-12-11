from datetime import date
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models

JOURNAL_ICONS = {
    'sale': 'fa-file-text-o', 'purchase': 'fa-shopping-bag', 'bank': 'fa-university',
    'cash': 'fa-money', 'general': 'fa-book', 'credit': 'fa-credit-card',
}


class SawaAccountingDashboard(models.AbstractModel):
    _name = 'sawa.accounting.dashboard'
    _description = 'Sawa accounting overview'

    def _company(self):
        return self.env.company

    def _balance(self, domain):
        Line = self.env['account.move.line']
        res = Line._read_group(domain, [], ['balance:sum'])
        return (res[0][0] or 0.0) + 0.0 if res else 0.0

    @api.model
    def sawa_overview_data(self):
        company = self._company()
        today = fields.Date.context_today(self)
        Move = self.env['account.move']
        base_line = [('company_id', '=', company.id), ('parent_state', '=', 'posted')]

        def residual(types):
            moves = Move.search([('company_id', '=', company.id), ('state', '=', 'posted'),
                                 ('move_type', 'in', types),
                                 ('payment_state', 'in', ('not_paid', 'partial'))])
            total = sum(moves.mapped('amount_residual_signed'))
            overdue = moves.filtered(lambda m: m.invoice_date_due and m.invoice_date_due < today)
            return abs(total), len(moves), len(overdue)

        rec_total, rec_count, rec_overdue = residual(('out_invoice', 'out_refund'))
        pay_total, pay_count, pay_overdue = residual(('in_invoice', 'in_refund'))

        liquid_journals = self.env['account.journal'].search([
            ('company_id', '=', company.id), ('type', 'in', ('bank', 'cash'))])
        liquid_accounts = liquid_journals.mapped('default_account_id')
        liquidity = self._balance(base_line + [('account_id', 'in', liquid_accounts.ids)]) if liquid_accounts else 0.0

        month_start = today.replace(day=1)
        def pl(d_from, d_to):
            dom = base_line + [('date', '>=', d_from), ('date', '<=', d_to)]
            income = -self._balance(dom + [('account_id.internal_group', '=', 'income')])
            expense = self._balance(dom + [('account_id.internal_group', '=', 'expense')])
            return income + 0.0, expense + 0.0
        m_income, m_expense = pl(month_start, today)

        months = []
        for i in range(5, -1, -1):
            start = month_start - relativedelta(months=i)
            end = start + relativedelta(months=1, days=-1)
            inc, exp = pl(start, end)
            months.append({'label': start.strftime('%b'), 'income': inc, 'expense': exp})

        journals = []
        Line = self.env['account.move.line']
        for j in self.env['account.journal'].search([('company_id', '=', company.id), ('active', '=', True)],
                                                     order='sequence, id'):
            drafts = Move.search_count([('journal_id', '=', j.id), ('state', '=', 'draft')])
            overdue = 0
            amount = 0.0
            if j.type in ('sale', 'purchase'):
                open_moves = Move.search([('journal_id', '=', j.id), ('state', '=', 'posted'),
                                          ('payment_state', 'in', ('not_paid', 'partial')),
                                          ('move_type', '!=', 'entry')])
                amount = abs(sum(open_moves.mapped('amount_residual_signed')))
                overdue = len(open_moves.filtered(lambda m: m.invoice_date_due and m.invoice_date_due < today))
            elif j.type in ('bank', 'cash', 'credit') and j.default_account_id:
                amount = self._balance(base_line + [('account_id', '=', j.default_account_id.id)])
            else:
                amount = Move.search_count([('journal_id', '=', j.id), ('state', '=', 'posted')])
            journals.append({
                'id': j.id, 'name': j.name, 'type': j.type, 'code': j.code,
                'icon': JOURNAL_ICONS.get(j.type, 'fa-book'),
                'drafts': drafts, 'overdue': overdue, 'amount': amount,
                'is_count': j.type not in ('sale', 'purchase', 'bank', 'cash', 'credit'),
            })

        recent = Move.search([('company_id', '=', company.id),
                              ('move_type', 'in', ('out_invoice', 'in_invoice', 'out_refund', 'in_refund'))],
                             order='create_date desc', limit=6)
        recent_data = [{
            'id': m.id, 'name': m.name if m.name and m.name != '/' else _('Draft'),
            'partner': m.partner_id.display_name or '', 'amount': m.amount_total_signed,
            'state': m.state, 'payment_state': m.payment_state, 'date': str(m.invoice_date or m.date or ''),
            'kind': 'in' if m.move_type.startswith('out') else 'out',
        } for m in recent]

        return {
            'company': company.name,
            'currency_id': company.currency_id.id,
            'today': str(today),
            'kpis': {
                'receivable': rec_total, 'receivable_count': rec_count, 'receivable_overdue': rec_overdue,
                'payable': pay_total, 'payable_count': pay_count, 'payable_overdue': pay_overdue,
                'liquidity': liquidity, 'liquidity_count': len(liquid_journals),
                'profit': m_income - m_expense, 'income': m_income, 'expense': m_expense,
            },
            'months': months,
            'journals': journals,
            'recent': recent_data,
        }

    @api.model
    def sawa_open(self, what):
        company = self._company()
        today = fields.Date.context_today(self)
        types = {
            'receivable': ('out_invoice', 'out_refund'),
            'payable': ('in_invoice', 'in_refund'),
        }
        if what in types:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Unpaid customer invoices') if what == 'receivable' else _('Unpaid vendor bills'),
                'res_model': 'account.move',
                'views': [[False, 'list'], [False, 'form']],
                'domain': [('company_id', '=', company.id), ('state', '=', 'posted'),
                           ('move_type', 'in', types[what]), ('payment_state', 'in', ('not_paid', 'partial'))],
                'context': {'default_move_type': types[what][0]},
            }
        if what == 'liquidity':
            accounts = self.env['account.journal'].search([
                ('company_id', '=', company.id), ('type', 'in', ('bank', 'cash'))]).mapped('default_account_id')
            return {
                'type': 'ir.actions.act_window', 'name': _('Bank and cash movements'),
                'res_model': 'account.move.line', 'views': [[False, 'list']],
                'domain': [('account_id', 'in', accounts.ids), ('parent_state', '=', 'posted')],
            }
        if what == 'profit':
            return {
                'type': 'ir.actions.act_window', 'name': _('Income and expenses this month'),
                'res_model': 'account.move.line', 'views': [[False, 'list']],
                'domain': [('company_id', '=', company.id), ('parent_state', '=', 'posted'),
                           ('date', '>=', today.replace(day=1)),
                           ('account_id.internal_group', 'in', ('income', 'expense'))],
            }
        return False
