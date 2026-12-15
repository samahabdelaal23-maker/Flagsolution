from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    pharma_patient = fields.Boolean('Patient')
    pharma_insurer = fields.Boolean('Insurance Company', help='Set automatically when used on an insurance plan.')
    pharma_civil_id = fields.Char('Civil ID')
    pharma_birthdate = fields.Date('Date of Birth')
    pharma_age = fields.Integer(compute='_compute_pharma_age', string='Age')
    pharma_allergy_ids = fields.Many2many('pharma.ingredient', 'pharma_partner_allergy_rel', 'partner_id',
                                          'ingredient_id', string='Allergies (ingredients)')
    pharma_notes = fields.Text('Pharmacist Notes')
    pharma_insurance_id = fields.Many2one('pharma.insurance', string='Insurance Plan')
    pharma_insurance_number = fields.Char('Insurance Card No.')
    pharma_insurance_expiry = fields.Date('Insurance Expiry')
    pharma_prescription_ids = fields.One2many('pharma.prescription', 'patient_id')
    pharma_prescription_count = fields.Integer(compute='_compute_pharma_prescription_count')

    @api.depends('pharma_birthdate')
    def _compute_pharma_age(self):
        today = fields.Date.today()
        for p in self:
            b = p.pharma_birthdate
            p.pharma_age = (today.year - b.year - ((today.month, today.day) < (b.month, b.day))) if b else 0

    def _compute_pharma_prescription_count(self):
        for p in self:
            p.pharma_prescription_count = len(p.pharma_prescription_ids)

    def action_pharma_prescriptions(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('sawatech_pharmacy.action_pharma_prescription')
        action['domain'] = [('patient_id', '=', self.id)]
        action['context'] = {'default_patient_id': self.id}
        return action
