from odoo import api, models


class AccountAccount(models.Model):
    _inherit = 'account.account'

    @api.model
    def sawa_tree_data(self):
        """Everything the tree screen needs, in one call."""
        company = self.env.company
        accounts = self.search(self._check_company_domain(company), order='code, id')
        type_labels = dict(self._fields['account_type']._description_selection(self.env))
        return {
            'company': company.name,
            'currency_id': company.currency_id.id,
            'type_labels': type_labels,
            'can_create': self.has_access('create'),
            'accounts': [{
                'id': a.id,
                'code': a.code or '',
                'name': a.name,
                'type': a.account_type,
                'balance': a.current_balance,
                'reconcile': a.reconcile,
                'deprecated': a.deprecated,
                'currency': a.currency_id.name if a.currency_id and a.currency_id != company.currency_id else '',
            } for a in accounts],
        }
