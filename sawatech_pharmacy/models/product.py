from odoo import api, fields, models

DOSAGE_FORMS = [('tablet', 'Tablet'), ('capsule', 'Capsule'), ('syrup', 'Syrup'), ('suspension', 'Suspension'),
                ('injection', 'Injection'), ('cream', 'Cream / Ointment'), ('drops', 'Drops'), ('spray', 'Spray'),
                ('inhaler', 'Inhaler'), ('suppository', 'Suppository'), ('sachet', 'Sachet'), ('other', 'Other')]


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    pharma_is_medicine = fields.Boolean('Medicine')
    pharma_ingredient_ids = fields.Many2many('pharma.ingredient', string='Active Ingredients')
    pharma_strength = fields.Char('Strength', help='e.g. 500 mg, 250 mg / 5 ml')
    pharma_form = fields.Selection(DOSAGE_FORMS, string='Dosage Form')
    pharma_rx = fields.Boolean('Prescription Only (Rx)',
                               help='Rx medicines are dispensed from a prescription, not sold at the POS.')
    pharma_controlled = fields.Boolean('Controlled Drug')
    pharma_manufacturer = fields.Char('Manufacturer')
    pharma_storage = fields.Selection([('room', 'Room Temperature'), ('cool', 'Cool (8–15 °C)'),
                                       ('fridge', 'Fridge (2–8 °C)'), ('frozen', 'Frozen')], string='Storage',
                                      default='room')
    pharma_shelf = fields.Char('Shelf / Drawer')

    @api.onchange('pharma_is_medicine')
    def _onchange_pharma_is_medicine(self):
        if self.pharma_is_medicine:
            self.is_storable = True
            self.tracking = 'lot'
            self.use_expiration_date = True
            self.taxes_id = [(5, 0, 0)]  # medicines are zero-rated for VAT in Oman
            categ = self.env.ref('sawatech_pharmacy.categ_medicines', raise_if_not_found=False)
            if categ:
                self.categ_id = categ

    @api.onchange('pharma_rx')
    def _onchange_pharma_rx(self):
        if self.pharma_rx:
            self.available_in_pos = False
