from odoo import _, api, fields, models
from odoo.exceptions import UserError

SEVERITY_ORDER = {'none': 0, '1_minor': 1, '2_moderate': 2, '3_major': 3, 'allergy': 4}


class PharmaPrescription(models.Model):
    _name = 'pharma.prescription'
    _description = 'Prescription'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(default=lambda s: _('New'), copy=False, readonly=True)
    state = fields.Selection([('draft', 'To Dispense'), ('dispensed', 'Dispensed'), ('cancel', 'Cancelled')],
                             default='draft', required=True, tracking=True, copy=False)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    user_id = fields.Many2one('res.users', string='Pharmacist', default=lambda s: s.env.user, tracking=True)
    patient_id = fields.Many2one('res.partner', string='Patient', required=True, tracking=True,
                                 domain=[('pharma_patient', '=', True)])
    patient_phone = fields.Char(related='patient_id.phone', readonly=False)
    patient_age = fields.Integer(related='patient_id.pharma_age')
    doctor = fields.Char('Doctor', tracking=True)
    clinic = fields.Char('Clinic / Hospital')
    prescription_ref = fields.Char('Prescription No.')
    prescription_date = fields.Date('Prescribed On', default=fields.Date.context_today)
    prescription_image = fields.Image('Prescription Photo', max_width=1600, max_height=1600)
    line_ids = fields.One2many('pharma.prescription.line', 'prescription_id', string='Items', copy=True)
    notes = fields.Text()

    # refills
    refills_allowed = fields.Integer('Refills Allowed')
    parent_id = fields.Many2one('pharma.prescription', string='Original Prescription', readonly=True, copy=False)
    refill_ids = fields.One2many('pharma.prescription', 'parent_id', string='Refills')
    refills_left = fields.Integer(compute='_compute_refills_left')

    # safety checks
    warning_level = fields.Selection([('none', 'No Warnings'), ('1_minor', 'Minor'), ('2_moderate', 'Moderate'),
                                      ('3_major', 'Major'), ('allergy', 'Allergy')],
                                     compute='_compute_warnings', store=True)
    warning_text = fields.Text(compute='_compute_warnings', store=True)
    warning_ack = fields.Boolean('Pharmacist Reviewed Warnings', copy=False, tracking=True)

    # insurance
    insurance_id = fields.Many2one('pharma.insurance', string='Insurance Plan',
                                   compute='_compute_insurance', store=True, readonly=False)
    insurance_valid = fields.Boolean(compute='_compute_insurance', store=True)
    amount_total = fields.Monetary(compute='_compute_amounts', store=True, string='Total')
    insurer_amount = fields.Monetary(compute='_compute_amounts', store=True, string='Insurer Pays')
    patient_amount = fields.Monetary(compute='_compute_amounts', store=True, string='Patient Pays')

    picking_id = fields.Many2one('stock.picking', readonly=True, copy=False, string='Delivery')
    invoice_ids = fields.Many2many('account.move', readonly=True, copy=False, string='Invoices')
    patient_invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    invoice_count = fields.Integer(compute='_compute_invoice_count')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('pharma.prescription') or _('New')
        return super().create(vals_list)

    def _compute_refills_left(self):
        for p in self:
            root = p.parent_id or p
            p.refills_left = max(root.refills_allowed - len(root.refill_ids.filtered(lambda r: r.state != 'cancel')), 0)

    def _compute_invoice_count(self):
        for p in self:
            p.invoice_count = len(p.invoice_ids)

    @api.depends('patient_id.pharma_insurance_id', 'patient_id.pharma_insurance_expiry', 'date')
    def _compute_insurance(self):
        for p in self:
            if p.state != 'draft' and p.insurance_id:
                p.insurance_valid = p.insurance_valid
                continue
            p.insurance_id = p.patient_id.pharma_insurance_id
            expiry = p.patient_id.pharma_insurance_expiry
            p.insurance_valid = bool(p.insurance_id) and (not expiry or expiry >= (p.date or fields.Datetime.now()).date())

    @api.depends('line_ids.subtotal', 'line_ids.covered', 'insurance_id', 'insurance_valid')
    def _compute_amounts(self):
        for p in self:
            total = sum(p.line_ids.mapped('subtotal'))
            covered = sum(p.line_ids.filtered('covered').mapped('subtotal'))
            ins = p.insurance_id if p.insurance_valid else False
            insurer = covered * (ins.coverage_percent / 100.0) if ins else 0.0
            if ins and ins.max_per_claim:
                insurer = min(insurer, ins.max_per_claim)
            p.amount_total = total
            p.insurer_amount = p.currency_id.round(insurer) if p.currency_id else insurer
            p.patient_amount = total - p.insurer_amount

    @api.depends('line_ids.product_id', 'patient_id.pharma_allergy_ids')
    def _compute_warnings(self):
        Interaction = self.env['pharma.interaction']
        sev = dict(Interaction._fields['severity'].selection)
        for p in self:
            msgs, level = [], 'none'
            ingredients = p.line_ids.mapped('product_id.pharma_ingredient_ids')
            allergic = ingredients & p.patient_id.pharma_allergy_ids
            for ing in allergic:
                prods = p.line_ids.filtered(lambda l: ing in l.product_id.pharma_ingredient_ids).mapped('product_id')
                msgs.append(_('ALLERGY: patient is allergic to %(i)s (in %(p)s).', i=ing.name,
                              p=', '.join(prods.mapped('display_name'))))
                level = 'allergy'
            for it in Interaction._find(ingredients):
                msgs.append(_('%(s)s interaction: %(a)s + %(b)s – %(n)s', s=sev[it.severity],
                              a=it.ingredient_a_id.name, b=it.ingredient_b_id.name, n=it.note))
                if SEVERITY_ORDER[it.severity] > SEVERITY_ORDER[level]:
                    level = it.severity
            dup = [i.name for i in ingredients if len(p.line_ids.filtered(lambda l, i=i: i in l.product_id.pharma_ingredient_ids)) > 1]
            for name in dup:
                msgs.append(_('Duplicate therapy: %s appears in more than one item.', name))
                if SEVERITY_ORDER[level] < SEVERITY_ORDER['2_moderate']:
                    level = '2_moderate'
            p.warning_level = level
            p.warning_text = '\n'.join(msgs) or False

    # ------------------------------------------------------------- actions
    def _check_before_dispense(self):
        for p in self:
            if not p.line_ids:
                raise UserError(_('Add at least one item.'))
            if p.line_ids.filtered(lambda l: l.product_id.pharma_rx) and not p.doctor:
                raise UserError(_('Prescription-only medicines need the doctor\'s name.'))
            if p.line_ids.filtered(lambda l: l.product_id.pharma_controlled) and not (p.prescription_ref and p.prescription_image):
                raise UserError(_('Controlled drugs need the prescription number and a photo of the prescription.'))
            if SEVERITY_ORDER[p.warning_level] >= SEVERITY_ORDER['3_major'] and not p.warning_ack:
                raise UserError(_('This prescription has serious warnings:\n%s\n\nReview them with the doctor, then tick '
                                  '"Pharmacist Reviewed Warnings" to dispense.', p.warning_text))

    def _create_delivery(self):
        self.ensure_one()
        stock_lines = self.line_ids.filtered(lambda l: l.product_id.is_storable and l.quantity > 0)
        if not stock_lines:
            return self.env['stock.picking']
        wh = self.env['stock.warehouse'].search([('company_id', '=', self.company_id.id)], limit=1)
        if not wh:
            raise UserError(_('No warehouse found for %s.', self.company_id.name))
        dest = self.env.ref('stock.stock_location_customers')
        picking = self.env['stock.picking'].create({
            'picking_type_id': wh.out_type_id.id, 'location_id': wh.lot_stock_id.id, 'location_dest_id': dest.id,
            'partner_id': self.patient_id.id, 'origin': self.name,
            'move_ids': [(0, 0, {
                'name': l.product_id.display_name, 'product_id': l.product_id.id, 'product_uom_qty': l.quantity,
                'product_uom': l.product_id.uom_id.id, 'location_id': wh.lot_stock_id.id, 'location_dest_id': dest.id,
            }) for l in stock_lines],
        })
        picking.action_confirm()
        picking.with_context(with_expiration=fields.Datetime.now()).action_assign()
        for move in picking.move_ids:
            if move.state != 'assigned':
                missing = move.product_uom_qty - move.quantity
                picking.action_cancel()
                raise UserError(_('Not enough valid (non-expired) stock of %(p)s: %(m)s missing.',
                                  p=move.product_id.display_name, m=missing))
        picking.move_ids.picked = True
        picking.with_context(skip_backorder=True, skip_sms=True, skip_expired=True).button_validate()
        for l in stock_lines:
            lots = picking.move_line_ids.filtered(lambda ml: ml.product_id == l.product_id).mapped('lot_id')
            l.lot_info = ', '.join('%s (exp %s)' % (lot.name, fields.Date.to_string(lot.expiration_date.date()))
                                   if lot.expiration_date else lot.name for lot in lots)
        return picking

    def _invoice_lines(self, factor_for):
        lines = []
        for l in self.line_ids:
            share = factor_for(l)
            if not share:
                continue
            vals = {'name': '%s – %s' % (self.name, l.product_id.display_name), 'quantity': l.quantity,
                    'price_unit': l.price_unit * share, 'product_id': l.product_id.id,
                    'taxable': not l.product_id.pharma_is_medicine}
            lines.append(vals)
        return lines

    def action_dispense(self):
        Company = self.env['res.company']
        for p in self:
            if p.state != 'draft':
                continue
            p._check_before_dispense()
            picking = p._create_delivery()
            covered = sum(p.line_ids.filtered('covered').mapped('subtotal'))
            factor = (p.insurer_amount / covered) if covered and p.insurer_amount else 0.0
            invoices = self.env['account.move']
            if factor:
                lines = p._invoice_lines(lambda l: factor if l.covered else 0.0)
                inv = Company._sawa_invoice(p.insurance_id.partner_id, lines, p.name,
                                            {'narration': _('Patient: %(n)s – card %(c)s', n=p.patient_id.name,
                                                            c=p.patient_id.pharma_insurance_number or '-')})
                inv.action_post()
                invoices |= inv
            lines = p._invoice_lines(lambda l: (1.0 - factor) if l.covered else 1.0)
            patient_inv = self.env['account.move']
            if lines:
                patient_inv = Company._sawa_invoice(p.patient_id, lines, p.name)
                patient_inv.action_post()
                invoices |= patient_inv
            p.write({'state': 'dispensed', 'picking_id': picking.id, 'invoice_ids': [(6, 0, invoices.ids)],
                     'patient_invoice_id': patient_inv.id})
            p.message_post(body=_('Dispensed by %s.', self.env.user.name))
        return True

    def action_pay(self):
        self.ensure_one()
        inv = self.patient_invoice_id
        if not inv:
            raise UserError(_('Nothing to collect from the patient.'))
        return inv.action_register_payment()

    def action_cancel(self):
        if self.filtered(lambda p: p.state == 'dispensed'):
            raise UserError(_('A dispensed prescription cannot be cancelled. Use a return and a credit note.'))
        self.write({'state': 'cancel'})

    def action_reset(self):
        self.filtered(lambda p: p.state == 'cancel').write({'state': 'draft'})

    def action_refill(self):
        self.ensure_one()
        root = self.parent_id or self
        if root.refills_left <= 0:
            raise UserError(_('No refills left on this prescription.'))
        new = root.copy({'parent_id': root.id, 'refills_allowed': 0, 'date': fields.Datetime.now(),
                         'prescription_image': root.prescription_image})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': new.id, 'view_mode': 'form'}

    def action_view_invoices(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('account.action_move_out_invoice_type')
        action['domain'] = [('id', 'in', self.invoice_ids.ids)]
        action['context'] = {'create': False}
        return action

    def action_print_labels(self):
        return self.env.ref('sawatech_pharmacy.report_pharma_label').report_action(self)


class PharmaPrescriptionLine(models.Model):
    _name = 'pharma.prescription.line'
    _description = 'Prescription Item'

    prescription_id = fields.Many2one('pharma.prescription', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='prescription_id.currency_id')
    product_id = fields.Many2one('product.product', required=True, domain=[('sale_ok', '=', True)])
    ingredients = fields.Char(compute='_compute_info')
    quantity = fields.Float(default=1.0, digits='Product Unit of Measure')
    dosage = fields.Char('Directions', help='e.g. 1 tablet 3 times a day after food')
    duration_days = fields.Integer('Days')
    price_unit = fields.Monetary('Unit Price', compute='_compute_price', store=True, readonly=False)
    subtotal = fields.Monetary(compute='_compute_subtotal', store=True)
    covered = fields.Boolean('Insured', compute='_compute_covered', store=True, readonly=False)
    available_qty = fields.Float(related='product_id.qty_available', string='In Stock')
    lot_info = fields.Char('Batches Dispensed', readonly=True)

    @api.depends('product_id')
    def _compute_info(self):
        for l in self:
            l.ingredients = ', '.join(l.product_id.pharma_ingredient_ids.mapped('name'))

    @api.depends('product_id')
    def _compute_price(self):
        for l in self:
            l.price_unit = l.product_id.lst_price

    @api.depends('quantity', 'price_unit')
    def _compute_subtotal(self):
        for l in self:
            l.subtotal = l.quantity * l.price_unit

    @api.depends('product_id', 'prescription_id.insurance_id')
    def _compute_covered(self):
        for l in self:
            ins = l.prescription_id.insurance_id
            l.covered = bool(ins) and (l.product_id.pharma_is_medicine or ins.covers_otc)
