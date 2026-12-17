from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero


class SawaAssetCategory(models.Model):
    _name = 'sawa.asset.category'
    _description = 'Fixed Asset Category'
    _order = 'name'

    name = fields.Char(required=True, translate=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    useful_life_months = fields.Integer('Useful Life (months)', default=60, required=True)
    salvage_percent = fields.Float('Salvage Value %')
    account_asset_id = fields.Many2one('account.account', 'Asset Account', check_company=True,
                                       domain="[('account_type', 'in', ('asset_fixed', 'asset_non_current'))]")
    account_depreciation_id = fields.Many2one('account.account', 'Accumulated Depreciation Account',
                                              check_company=True)
    account_expense_id = fields.Many2one('account.account', 'Depreciation Expense Account', check_company=True,
                                         domain="[('account_type', 'in', ('expense_depreciation', 'expense'))]")
    journal_id = fields.Many2one('account.journal', 'Journal', check_company=True, domain="[('type', '=', 'general')]")
    asset_count = fields.Integer(compute='_compute_asset_count')

    def _compute_asset_count(self):
        data = {g['category_id'][0]: g['category_id_count'] for g in self.env['sawa.asset'].read_group(
            [('category_id', 'in', self.ids)], ['category_id'], ['category_id'])}
        for c in self:
            c.asset_count = data.get(c.id, 0)

    @api.model_create_multi
    def create(self, vals_list):
        cats = super().create(vals_list)
        cats._fill_default_accounts()
        return cats

    def _fill_default_accounts(self):
        for c in self:
            co = c.company_id
            if not co.chart_template and not self.env['account.account'].sudo().search_count(
                    [('company_ids', 'in', co.id)]):
                continue
            vals = {}
            if not c.account_asset_id:
                vals['account_asset_id'] = co._sawa_get_account(c.name, 'asset_fixed').id
            if not c.account_depreciation_id:
                vals['account_depreciation_id'] = co._sawa_get_account(
                    _('Accumulated Depreciation – %s', c.name), 'asset_fixed').id
            if not c.account_expense_id:
                vals['account_expense_id'] = co._sawa_get_account(_('Depreciation Expense'), 'expense_depreciation').id
            if not c.journal_id:
                vals['journal_id'] = co._sawa_misc_journal().id
            if vals:
                c.write(vals)


class SawaAsset(models.Model):
    _name = 'sawa.asset'
    _description = 'Fixed Asset'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'acquisition_date desc, id desc'

    name = fields.Char(required=True, tracking=True)
    code = fields.Char('Reference')
    category_id = fields.Many2one('sawa.asset.category', required=True, tracking=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    state = fields.Selection([('draft', 'Draft'), ('running', 'Running'), ('closed', 'Fully Depreciated'),
                              ('disposed', 'Disposed')], default='draft', tracking=True, copy=False)
    acquisition_date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    first_depreciation_date = fields.Date(compute='_compute_first_date', store=True, readonly=False,
                                          help='End of the first month that is depreciated.')
    original_value = fields.Monetary('Purchase Value', required=True, tracking=True)
    salvage_value = fields.Monetary(compute='_compute_salvage', store=True, readonly=False)
    useful_life_months = fields.Integer('Useful Life (months)', compute='_compute_life', store=True, readonly=False)
    purchase_mode = fields.Selection([('paid', 'Paid from cash / bank'), ('credit', 'Bought on credit (vendor)'),
                                      ('existing', 'Already in the books (no purchase entry)')],
                                     default='paid', required=True)
    payment_journal_id = fields.Many2one('account.journal', 'Paid From', domain="[('type', 'in', ('bank', 'cash'))]",
                                         check_company=True)
    partner_id = fields.Many2one('res.partner', 'Vendor')
    purchase_move_id = fields.Many2one('account.move', 'Purchase Entry', readonly=True, copy=False)
    line_ids = fields.One2many('sawa.asset.line', 'asset_id', 'Depreciation Board', copy=False)
    depreciated_value = fields.Monetary(compute='_compute_values', store=True)
    book_value = fields.Monetary(compute='_compute_values', store=True)
    monthly_depreciation = fields.Monetary(compute='_compute_values', store=True)
    disposal_date = fields.Date(copy=False)
    sale_amount = fields.Monetary('Sale Price', copy=False)
    sale_journal_id = fields.Many2one('account.journal', 'Sale Received In', domain="[('type', 'in', ('bank', 'cash'))]",
                                      check_company=True)
    disposal_move_id = fields.Many2one('account.move', readonly=True, copy=False)
    note = fields.Text()
    image_128 = fields.Image(max_width=128, max_height=128)

    @api.depends('acquisition_date')
    def _compute_first_date(self):
        for a in self:
            d = a.acquisition_date or fields.Date.context_today(a)
            a.first_depreciation_date = d + relativedelta(day=31)

    @api.depends('category_id', 'original_value')
    def _compute_salvage(self):
        for a in self:
            a.salvage_value = a.original_value * (a.category_id.salvage_percent or 0) / 100.0

    @api.depends('category_id')
    def _compute_life(self):
        for a in self:
            a.useful_life_months = a.category_id.useful_life_months or a.useful_life_months or 60

    @api.depends('line_ids.posted', 'line_ids.amount', 'original_value', 'salvage_value', 'useful_life_months')
    def _compute_values(self):
        for a in self:
            done = sum(a.line_ids.filtered('posted').mapped('amount'))
            a.depreciated_value = done
            a.book_value = a.original_value - done
            a.monthly_depreciation = (a.original_value - a.salvage_value) / a.useful_life_months \
                if a.useful_life_months else 0.0

    # ------------------------------------------------------------------ board
    def compute_board(self):
        for a in self:
            if a.state not in ('draft', 'running'):
                continue
            a.line_ids.filtered(lambda l: not l.posted).unlink()
            posted = a.line_ids.filtered('posted')
            base = a.original_value - a.salvage_value - sum(posted.mapped('amount'))
            months = a.useful_life_months - len(posted)
            if months <= 0 or float_is_zero(base, precision_rounding=a.currency_id.rounding):
                continue
            per = a.currency_id.round(base / months)
            date = (max(posted.mapped('date')) + relativedelta(months=1, day=31)) if posted \
                else a.first_depreciation_date
            vals, left = [], base
            for i in range(months):
                amt = left if i == months - 1 else per
                left -= amt
                vals.append({'asset_id': a.id, 'date': date, 'amount': amt})
                date = date + relativedelta(months=1, day=31)
            self.env['sawa.asset.line'].create(vals)

    def _check_accounts(self):
        for a in self:
            cat = a.category_id
            if not cat.account_asset_id or not cat.account_depreciation_id or not cat.account_expense_id:
                cat._fill_default_accounts()
            if not (cat.account_asset_id and cat.account_depreciation_id and cat.account_expense_id and cat.journal_id):
                raise UserError(_('Set the accounts and journal on the asset category "%s" first.', cat.name))

    def _move(self, date, ref, lines, journal=None):
        """lines: list of (account, debit, credit, partner)"""
        self.ensure_one()
        move = self.env['account.move'].create({
            'move_type': 'entry', 'date': date, 'ref': ref, 'journal_id': (journal or self.category_id.journal_id).id,
            'line_ids': [(0, 0, {'name': ref, 'account_id': acc.id, 'debit': dr, 'credit': cr,
                                 'partner_id': partner.id if partner else False})
                         for acc, dr, cr, partner in lines if dr or cr],
        })
        move.action_post()
        return move

    def action_confirm(self):
        for a in self.filtered(lambda r: r.state == 'draft'):
            if a.original_value <= 0:
                raise UserError(_('Enter the purchase value of %s.', a.name))
            a._check_accounts()
            if a.purchase_mode != 'existing' and not a.purchase_move_id:
                if a.purchase_mode == 'paid':
                    journal = a.payment_journal_id or self.env['account.journal'].search(
                        [('type', 'in', ('bank', 'cash')), ('company_id', '=', a.company_id.id)], limit=1)
                    if not journal.default_account_id:
                        raise UserError(_('Choose the cash or bank journal the asset was paid from.'))
                    credit_acc, partner = journal.default_account_id, a.partner_id
                else:
                    if not a.partner_id:
                        raise UserError(_('Choose the vendor of %s.', a.name))
                    credit_acc, partner, journal = a.partner_id.property_account_payable_id, a.partner_id, None
                a.purchase_move_id = a._move(a.acquisition_date, _('Purchase of asset: %s', a.name), [
                    (a.category_id.account_asset_id, a.original_value, 0, partner),
                    (credit_acc, 0, a.original_value, partner)], journal)
            a.state = 'running'
            a.compute_board()
            a._post_due(fields.Date.context_today(a))

    def _post_due(self, until):
        for a in self.filtered(lambda r: r.state == 'running'):
            for line in a.line_ids.filtered(lambda l: not l.posted and l.date <= until).sorted('date'):
                line.move_id = a._move(line.date, _('Depreciation: %(a)s (%(d)s)', a=a.name, d=line.date.strftime('%m/%Y')), [
                    (a.category_id.account_expense_id, line.amount, 0, None),
                    (a.category_id.account_depreciation_id, 0, line.amount, None)])
                line.posted = True
            if a.line_ids and all(a.line_ids.mapped('posted')):
                a.state = 'closed'

    def action_post_due(self):
        self._post_due(fields.Date.context_today(self))

    @api.model
    def _cron_post_depreciation(self):
        self.search([('state', '=', 'running')])._post_due(fields.Date.context_today(self))

    def action_dispose(self):
        for a in self.filtered(lambda r: r.state in ('running', 'closed')):
            date = a.disposal_date or fields.Date.context_today(a)
            a._post_due(date)
            co = a.company_id
            lines = [(a.category_id.account_depreciation_id, a.depreciated_value, 0, None),
                     (a.category_id.account_asset_id, 0, a.original_value, None)]
            if a.sale_amount:
                journal = a.sale_journal_id or self.env['account.journal'].search(
                    [('type', 'in', ('bank', 'cash')), ('company_id', '=', co.id)], limit=1)
                lines.append((journal.default_account_id, a.sale_amount, 0, None))
            diff = a.original_value - a.depreciated_value - a.sale_amount   # > 0 loss, < 0 gain
            cmp = float_compare(diff, 0, precision_rounding=a.currency_id.rounding)
            if cmp > 0:
                lines.append((co._sawa_get_account(_('Loss on Disposal of Assets'), 'expense'), diff, 0, None))
            elif cmp < 0:
                lines.append((co._sawa_get_account(_('Gain on Disposal of Assets'), 'income_other'), 0, -diff, None))
            a.disposal_move_id = a._move(date, _('Disposal of asset: %s', a.name), lines)
            a.line_ids.filtered(lambda l: not l.posted).unlink()
            a.write({'state': 'disposed', 'disposal_date': date})

    def action_reset_draft(self):
        for a in self:
            if a.line_ids.filtered('posted') or a.purchase_move_id:
                raise UserError(_('This asset already has posted entries. Dispose of it instead.'))
            a.line_ids.unlink()
            a.state = 'draft'

    def action_view_moves(self):
        self.ensure_one()
        moves = self.purchase_move_id | self.line_ids.move_id | self.disposal_move_id
        return {'type': 'ir.actions.act_window', 'name': _('Journal Entries'), 'res_model': 'account.move',
                'view_mode': 'list,form', 'domain': [('id', 'in', moves.ids)]}


class SawaAssetLine(models.Model):
    _name = 'sawa.asset.line'
    _description = 'Depreciation Line'
    _order = 'date, id'

    asset_id = fields.Many2one('sawa.asset', required=True, ondelete='cascade', index=True)
    currency_id = fields.Many2one(related='asset_id.currency_id')
    date = fields.Date(required=True)
    amount = fields.Monetary(required=True)
    cumulative = fields.Monetary(compute='_compute_cumulative')
    remaining = fields.Monetary('Book Value After', compute='_compute_cumulative')
    posted = fields.Boolean(readonly=True)
    move_id = fields.Many2one('account.move', readonly=True)

    @api.depends('amount', 'asset_id.line_ids.amount')
    def _compute_cumulative(self):
        for asset in self.mapped('asset_id'):
            total = 0.0
            for line in asset.line_ids.sorted(lambda l: (l.date, l.id)):
                total += line.amount
                line.cumulative = total
                line.remaining = asset.original_value - total
        for line in self.filtered(lambda l: not l.asset_id):
            line.cumulative = line.remaining = 0.0
