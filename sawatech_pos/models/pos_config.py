import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class PosConfig(models.Model):
    _inherit = 'pos.config'

    @api.model
    def _sawa_setup_shop(self, name, categories):
        """Create (or update) the shop POS showing only the given categories."""
        vals = {'limit_categories': bool(categories), 'iface_available_categ_ids': [(6, 0, categories.ids)]}
        configs = self.search([('company_id', '=', self.env.company.id)])
        if configs:
            configs.write(vals)
            return configs[:1]
        try:
            with self.env.cr.savepoint():
                journal, payment_methods = self._create_journal_and_payment_methods(
                    cash_journal_vals={'name': 'Cash Shop', 'show_on_dashboard': False})
                return self.create(dict(vals, name=name, company_id=self.env.company.id, journal_id=journal.id,
                                        payment_method_ids=payment_methods))
        except Exception:  # noqa: BLE001
            _logger.warning('SawaTech: could not create the shop POS', exc_info=True)
            return self.browse()
