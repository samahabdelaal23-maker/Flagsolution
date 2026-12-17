from odoo import models


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _sawa_free_code(self, base):
        """First unused account code at or after ``base`` (same length)."""
        self.ensure_one()
        Account = self.env['account.account'].sudo().with_company(self)
        base = ''.join(ch for ch in str(base) if ch.isdigit()) or '100000'
        n, width = int(base), len(base)
        for i in range(0, 999):
            code = str(n + i).zfill(width)
            if not Account.search_count([('code', '=', code), ('company_ids', 'in', self.id)]):
                return code
        return str(n) + '99'

    def _sawa_get_account(self, name, account_type, near_type=None, reconcile=False):
        """Find an account by name and type for this company, or create it with a free code
        next to the accounts of ``near_type`` (or of the same type)."""
        self.ensure_one()
        Account = self.env['account.account'].sudo().with_company(self)
        acc = Account.search([('company_ids', 'in', self.id), ('account_type', '=', account_type),
                              ('name', '=ilike', name)], limit=1)
        if acc:
            return acc
        near = Account.search([('company_ids', 'in', self.id), ('account_type', '=', near_type or account_type)],
                              order='code desc', limit=1)
        default_base = {'asset_fixed': '121000', 'expense_depreciation': '615000', 'expense': '610000',
                        'liability_current': '213000', 'income_other': '420000'}.get(account_type, '190000')
        code = self._sawa_free_code(int(near.code) + 1 if near and near.code.isdigit() else default_base)
        return Account.create({'name': name, 'code': code, 'account_type': account_type, 'reconcile': reconcile,
                               'company_ids': [(6, 0, self.ids)]})

    def _sawa_misc_journal(self):
        self.ensure_one()
        return self.env['account.journal'].sudo().search([('type', '=', 'general'), ('company_id', '=', self.id)],
                                                         limit=1)
