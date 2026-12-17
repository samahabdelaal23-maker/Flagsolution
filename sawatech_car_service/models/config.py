from odoo import fields, models


class CarServiceType(models.Model):
    _name = 'carservice.service.type'
    _description = 'Service Type'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    duration = fields.Float('Duration (hours)', default=1.0, help='Usual time this service takes.')
    price = fields.Float('Labour Price')
    interval_km = fields.Integer('Repeat every (km)', help='Used to suggest the next service mileage. 0 = not periodic.')
    interval_months = fields.Integer('Repeat every (months)', help='Used to suggest the next service date. 0 = not periodic.')
    part_ids = fields.Many2many('product.product', string='Usual Parts', domain=[('type', '=', 'consu')],
                                help='Added to the job card when this service is chosen.')
    color = fields.Integer()
    active = fields.Boolean(default=True)


class CarServiceChecklist(models.Model):
    _name = 'carservice.check.item'
    _description = 'Inspection Checklist Item'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)


class ResCompany(models.Model):
    _inherit = 'res.company'

    carservice_apply_tax = fields.Boolean('Apply VAT on car service invoices', default=False)
    carservice_notify_email = fields.Boolean('Email the customer at each stage', default=True)
    carservice_reminder_days = fields.Integer('Remind customers before next service (days)', default=7)
