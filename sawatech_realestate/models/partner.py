from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    re_tenant = fields.Boolean('Tenant')
    re_owner = fields.Boolean('Property Owner')
    re_civil_id = fields.Char('Civil ID / Passport')
    re_cr_number = fields.Char('Commercial Registration')
    re_lease_ids = fields.One2many('re.lease', 'tenant_id', string='Leases')
    re_lease_count = fields.Integer(compute='_compute_re_counts')
    re_property_count = fields.Integer(compute='_compute_re_counts')
    re_balance = fields.Monetary(compute='_compute_re_counts', string='Rent Balance', currency_field='currency_id')

    def _compute_re_counts(self):
        Prop = self.env['re.property']
        for p in self:
            p.re_lease_count = len(p.re_lease_ids)
            p.re_property_count = Prop.search_count([('owner_id', '=', p.id)])
            inst = p.re_lease_ids.mapped('installment_ids').filtered(lambda i: i.state in ('invoiced', 'overdue'))
            p.re_balance = sum(inst.mapped('amount_due'))

    def action_re_leases(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('sawatech_realestate.action_re_lease')
        action.update(domain=[('tenant_id', '=', self.id)], context={'default_tenant_id': self.id})
        return action

    def action_re_properties(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('sawatech_realestate.action_re_property')
        action.update(domain=[('owner_id', '=', self.id)], context={'default_owner_id': self.id})
        return action
