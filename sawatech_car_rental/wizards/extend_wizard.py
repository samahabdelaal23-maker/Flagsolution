from odoo import _, fields, models
from odoo.exceptions import UserError


class RentalExtendWizard(models.TransientModel):
    _name = 'sawa.rental.extend.wizard'
    _description = 'Extend Rental Contract'

    contract_id = fields.Many2one('sawa.rental.contract', required=True)
    current_end = fields.Datetime(related='contract_id.date_end', string='Current Return')
    new_end = fields.Datetime('New Return', required=True)
    note = fields.Char('Reason')

    def action_confirm(self):
        self.ensure_one()
        c = self.contract_id
        if c.state != 'active':
            raise UserError(_('Only contracts on rent can be extended.'))
        if self.new_end <= c.date_end:
            raise UserError(_('The new return must be after the current one.'))
        old = c.date_end
        c.date_end = self.new_end
        c._check_eligibility()
        if c.billing_mode == 'periodic':
            c._build_schedule()
        c._log_amendment('extend', self.note or _('Extension'), fields.Datetime.to_string(old),
                         fields.Datetime.to_string(self.new_end))
        c.activity_ids.filtered(lambda a: a.summary == _('Overdue return')).unlink()
        return c._open_form()
