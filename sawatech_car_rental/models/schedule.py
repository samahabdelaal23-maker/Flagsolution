from odoo import _, api, fields, models
from odoo.exceptions import UserError


class RentalSchedule(models.Model):
    """One line per month of a monthly / yearly contract: what will be invoiced and when."""
    _name = 'sawa.rental.schedule'
    _description = 'Rental Payment Schedule'
    _order = 'contract_id, sequence, id'

    contract_id = fields.Many2one('sawa.rental.contract', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='contract_id.company_id', store=True)
    currency_id = fields.Many2one(related='contract_id.currency_id')
    partner_id = fields.Many2one(related='contract_id.partner_id', store=True, string='Customer')
    sequence = fields.Integer('No.')
    name = fields.Char(compute='_compute_name')
    period_start = fields.Datetime('From', required=True)
    period_end = fields.Datetime('To', required=True)
    date_due = fields.Date('Invoice Date', required=True, index=True)
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle')
    amount = fields.Monetary('Amount (excl. VAT)')
    state = fields.Selection([('planned', 'Planned'), ('invoiced', 'Invoiced'), ('cancel', 'Cancelled')],
                             default='planned', required=True)
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    invoice_state = fields.Selection(related='invoice_id.state', string='Invoice Status')
    payment_state = fields.Selection(related='invoice_id.payment_state', string='Payment')
    charge_ids = fields.One2many('sawa.rental.charge', 'schedule_id')

    @api.depends('sequence', 'contract_id.name')
    def _compute_name(self):
        for s in self:
            s.name = _('%(c)s – month %(n)s', c=s.contract_id.name or '', n=s.sequence)

    def _alert_summary(self):
        self.ensure_one()
        return _('Monthly invoice %s due', self.sequence)

    def action_invoice_now(self):
        for s in self:
            if s.state != 'planned':
                raise UserError(_('%s is already invoiced or cancelled.', s.name))
            if s.contract_id.state != 'active':
                raise UserError(_('The contract is not on rent.'))
            s.contract_id._invoice_schedule_line(s)
        if len(self) == 1 and self.invoice_id:
            return self.contract_id._action_open_invoices(self.invoice_id)
        return True

    def action_open_invoice(self):
        self.ensure_one()
        if not self.invoice_id:
            raise UserError(_('%s has no invoice yet. Use "Create Invoice" first.', self.name))
        return self.contract_id._action_open_invoices(self.invoice_id)

    def action_open_line(self):
        """Click on a line: an invoiced month opens its invoice, a planned month opens the line
        (with its Create Invoice button)."""
        self.ensure_one()
        if self.invoice_id:
            return self.action_open_invoice()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(self.env.ref('sawatech_car_rental.view_rental_schedule_form').id, 'form')],
            'target': 'current',
        }

    def action_invoice_selected(self):
        """List action: invoice every selected month that is still planned, then show the invoices."""
        lines = self.filtered(lambda s: s.state == 'planned')
        if not lines:
            raise UserError(_('The selected months are already invoiced or cancelled.'))
        lines.action_invoice_now()
        moves = self.mapped('invoice_id').sorted('id')
        return self.env['sawa.rental.contract']._action_open_invoices(moves)
