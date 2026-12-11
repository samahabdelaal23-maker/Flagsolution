import json
from collections import Counter

from odoo import _, api, models
from odoo.exceptions import UserError

# The Sawa numbering: 1 digit = main group, 2 = sub-group, 3 = account family,
# then 3 more digits for the account itself (e.g. 1 > 11 > 113 > 113001).
SAWA_GROUPS = [
    ('1', 'Assets', None),
    ('11', 'Current Assets', None),
    ('111', 'Cash and Banks', ['asset_cash']),
    ('112', 'Receivables', ['asset_receivable']),
    ('113', 'Inventory', None),
    ('114', 'Other Current Assets', ['asset_current']),
    ('115', 'Prepayments', ['asset_prepayments']),
    ('12', 'Non-current Assets', None),
    ('121', 'Fixed Assets', ['asset_fixed']),
    ('122', 'Other Non-current Assets', ['asset_non_current']),
    ('2', 'Liabilities', None),
    ('21', 'Current Liabilities', None),
    ('211', 'Payables', ['liability_payable']),
    ('212', 'Credit Cards', ['liability_credit_card']),
    ('213', 'Other Current Liabilities', ['liability_current']),
    ('22', 'Non-current Liabilities', None),
    ('221', 'Long-term Liabilities', ['liability_non_current']),
    ('3', 'Equity', None),
    ('31', "Owners' Equity", None),
    ('311', 'Capital and Reserves', ['equity']),
    ('312', 'Current Year Earnings', ['equity_unaffected']),
    ('4', 'Revenue', None),
    ('41', 'Operating Revenue', None),
    ('411', 'Sales Revenue', ['income']),
    ('42', 'Other Revenue', None),
    ('421', 'Other Income', ['income_other']),
    ('5', 'Expenses', None),
    ('51', 'Cost of Revenue', None),
    ('511', 'Cost of Goods Sold', ['expense_direct_cost']),
    ('52', 'Operating Expenses', None),
    ('521', 'General and Administrative Expenses', ['expense']),
    ('522', 'Depreciation', ['expense_depreciation']),
    ('9', 'Off-Balance', None),
    ('91', 'Memorandum Accounts', None),
    ('911', 'Memorandum Accounts', ['off_balance']),
]
TYPE_TO_GROUP = {t: code for code, _n, types in SAWA_GROUPS for t in (types or [])}
GROUP_DEFAULT_TYPE = {code: types[0] for code, _n, types in SAWA_GROUPS if types}
GROUP_DEFAULT_TYPE['113'] = 'asset_current'
ACCOUNT_DIGITS = 6


class AccountAccount(models.Model):
    _inherit = 'account.account'

    # ------------------------------------------------------------- helpers
    @api.model
    def _sawa_company(self):
        return self.env.company

    @api.model
    def _sawa_accounts(self):
        company = self._sawa_company()
        return self.with_company(company).search(self._check_company_domain(company))

    @api.model
    def _sawa_inventory_account_ids(self):
        """Accounts used for stock valuation / interim accounts on product categories."""
        ids = set()
        if 'product.category' not in self.env:
            return ids
        Categ = self.env['product.category'].with_company(self._sawa_company())
        names = ['property_stock_valuation_account_id', 'property_stock_account_input_categ_id',
                 'property_stock_account_output_categ_id', 'property_stock_account_production_cost_id']
        names = [n for n in names if n in Categ._fields]
        for categ in Categ.search([]):
            for n in names:
                if categ[n]:
                    ids.add(categ[n].id)
        return ids

    @api.model
    def sawa_next_code(self, prefix):
        """Next free account code under a 3-digit family, e.g. 113 -> 113004."""
        prefix = (prefix or '').strip()
        width = ACCOUNT_DIGITS - len(prefix)
        if width < 1:
            raise UserError(_('Accounts can only be added under a group with a short code.'))
        used = set(self._sawa_accounts().mapped('code'))
        numbers = [int(c[len(prefix):]) for c in used
                   if c.startswith(prefix) and len(c) == ACCOUNT_DIGITS and c[len(prefix):].isdigit()]
        n = (max(numbers) + 1) if numbers else 1
        while True:
            code = f'{prefix}{n:0{width}d}'
            if code not in used:
                break
            n += 1
        if len(code) > ACCOUNT_DIGITS:
            raise UserError(_('Group %s is full: no more free account codes.', prefix))
        return code

    @api.model
    def sawa_next_group_prefix(self, prefix):
        """Next free sub-group code, e.g. 11 -> 116 when 111..115 exist."""
        prefix = (prefix or '').strip()
        groups = self.env['account.group'].search([('company_id', '=', self._sawa_company().root_id.id)])
        used = {g.code_prefix_start for g in groups if g.code_prefix_start}
        for d in range(1, 10):
            code = f'{prefix}{d}'
            if code not in used:
                return code
        raise UserError(_('Group %s already has 9 sub-groups.', prefix))

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        prefix = self.env.context.get('sawa_group_prefix')
        if prefix:
            if 'code' in fields_list and not res.get('code'):
                res['code'] = self.sawa_next_code(prefix)
            if 'account_type' in fields_list and not self.env.context.get('default_account_type'):
                res['account_type'] = self._sawa_type_for_prefix(prefix)
        return res

    @api.model
    def _sawa_type_for_prefix(self, prefix):
        accounts = self._sawa_accounts().filtered(lambda a: (a.code or '').startswith(prefix))
        if accounts:
            return Counter(accounts.mapped('account_type')).most_common(1)[0][0]
        while prefix:
            if prefix in GROUP_DEFAULT_TYPE:
                return GROUP_DEFAULT_TYPE[prefix]
            prefix = prefix[:-1]
        return 'asset_current'

    # ---------------------------------------------------------- screen data
    @api.model
    def sawa_coa_data(self):
        company = self._sawa_company()
        groups = self.env['account.group'].search(
            [('company_id', '=', company.root_id.id)], order='code_prefix_start')
        type_labels = dict(self._fields['account_type']._description_selection(self.env))
        return {
            'company': company.name,
            'currency_id': company.currency_id.id,
            'can_edit': self.env.user.has_group('account.group_account_manager'),
            'groups': [{
                'id': g.id,
                'code': g.code_prefix_start or '',
                'code_end': g.code_prefix_end or '',
                'name': g.name,
                'parent_id': g.parent_id.id or False,
            } for g in groups],
            'accounts': [{
                'id': a.id,
                'code': a.code or '',
                'name': a.name,
                'type': a.account_type,
                'type_label': type_labels.get(a.account_type, ''),
                'balance': a.current_balance,
                'reconcile': a.reconcile,
                'deprecated': a.deprecated,
                'group_id': a.group_id.id or False,
            } for a in self._sawa_accounts().sorted('code')],
        }

    # ----------------------------------------------------- one-time setup
    @api.model
    def sawa_restructure_chart(self):
        """Replace the account groups with the Sawa numbering and renumber every account.
        The old codes and groups are kept in a system parameter so they can be restored."""
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError(_('Only accounting managers can renumber the chart of accounts.'))
        company = self._sawa_company()
        root = company.root_id
        Group = self.env['account.group'].with_context(delay_account_group_sync=True)
        accounts = self._sawa_accounts()
        old_groups = Group.search([('company_id', '=', root.id)])

        backup = {
            'accounts': {str(a.id): a.code for a in accounts},
            'groups': [[g.name, g.code_prefix_start, g.code_prefix_end] for g in old_groups],
            'prefixes': [company.bank_account_code_prefix, company.cash_account_code_prefix,
                         company.transfer_account_code_prefix],
        }
        self.env['ir.config_parameter'].sudo().set_param(
            'sawatech_accounting.coa_backup_%s' % company.id, json.dumps(backup))

        # 1. groups
        old_groups.unlink()
        Group.create([{'name': name, 'code_prefix_start': code, 'code_prefix_end': code,
                       'company_id': root.id} for code, name, _t in SAWA_GROUPS])
        self.env['account.group']._adapt_parent_account_group(company=root)

        # 2. which family each account goes to
        inventory = self._sawa_inventory_account_ids()
        by_family = {}
        for acc in accounts.sorted(lambda a: a.code or ''):
            family = '113' if acc.id in inventory else TYPE_TO_GROUP.get(acc.account_type, '114')
            by_family.setdefault(family, []).append(acc)

        # 3. renumber in two passes so new codes never clash with old ones
        for acc in accounts:
            acc.with_company(company).code = 'TMP%s' % acc.id
        mapping = {}
        for family, accs in by_family.items():
            for i, acc in enumerate(accs, start=1):
                code = f'{family}{i:03d}'
                acc.with_company(company).code = code
                mapping[acc.id] = code

        # 4. new bank / cash journals get codes in the right family
        company.write({
            'bank_account_code_prefix': '111',
            'cash_account_code_prefix': '111',
            'transfer_account_code_prefix': '114',
        })
        accounts.invalidate_recordset(['group_id'])
        accounts._compute_account_group()
        return len(mapping)

    @api.model
    def sawa_restore_chart(self):
        """Undo sawa_restructure_chart using the saved backup."""
        company = self._sawa_company()
        raw = self.env['ir.config_parameter'].sudo().get_param('sawatech_accounting.coa_backup_%s' % company.id)
        if not raw:
            raise UserError(_('There is no saved chart of accounts to restore.'))
        backup = json.loads(raw)
        accounts = self.browse([int(i) for i in backup['accounts']]).exists()
        for acc in accounts:
            acc.with_company(company).code = 'TMP%s' % acc.id
        for acc in accounts:
            acc.with_company(company).code = backup['accounts'][str(acc.id)]
        root = company.root_id
        self.env['account.group'].search([('company_id', '=', root.id)]).unlink()
        self.env['account.group'].with_context(delay_account_group_sync=True).create([
            {'name': n, 'code_prefix_start': s, 'code_prefix_end': e, 'company_id': root.id}
            for n, s, e in backup['groups']])
        self.env['account.group']._adapt_parent_account_group(company=root)
        bank, cash, transfer = backup['prefixes']
        company.write({'bank_account_code_prefix': bank, 'cash_account_code_prefix': cash,
                       'transfer_account_code_prefix': transfer})
        accounts.invalidate_recordset(['group_id'])
        accounts._compute_account_group()
        return len(accounts)
