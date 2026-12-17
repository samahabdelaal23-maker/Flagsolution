"""Counter screen: a point-of-sale style screen with big pictures, so an order is taken by tapping."""
from odoo import _, api, fields, models
from odoo.exceptions import UserError

# default pictures (static/img/<name>.svg) for the garments and services this module ships
TYPE_PICTURES = {
    'type_shirt': 'shirt', 'type_trousers': 'trousers', 'type_dishdasha': 'dishdasha', 'type_kumma': 'kumma',
    'type_suit': 'suit', 'type_abaya': 'abaya', 'type_dress': 'dress', 'type_blouse': 'blouse', 'type_kids': 'kids',
    'type_blanket': 'blanket', 'type_curtain': 'curtain', 'type_bedsheet': 'bedsheet',
}
SERVICE_PICTURES = {
    'service_wash_iron': 'svc_wash_iron', 'service_iron': 'svc_iron', 'service_dry': 'svc_dry',
    'service_wash': 'svc_wash', 'service_kg': 'svc_kg',
}
SERVICE_COLORS = {'service_wash_iron': '#1e88e5', 'service_iron': '#f4511e', 'service_dry': '#7e57c2',
                  'service_wash': '#00897b', 'service_kg': '#a1887f'}


class LaundryItemTypePicture(models.Model):
    _inherit = 'laundry.item.type'

    image = fields.Image('Picture', max_width=256, max_height=256,
                         help='Shown on the counter screen. Leave empty to use the built-in picture.')


class LaundryServicePicture(models.Model):
    _inherit = 'laundry.service'

    image = fields.Image('Picture', max_width=256, max_height=256,
                         help='Shown on the counter screen. Leave empty to use the built-in picture.')
    color = fields.Char('Colour', help='Colour of the service button on the counter screen, e.g. #1e88e5')


class LaundryOrderCounter(models.Model):
    _inherit = 'laundry.order'

    @api.model
    def _counter_picture(self, record, defaults, fallback):
        if record.image:
            return '/web/image/%s/%s/image/128x128?unique=%s' % (
                record._name, record.id, fields.Datetime.to_string(record.write_date).replace(' ', '_'))
        xmlid = record.get_external_id().get(record.id, '')
        name = defaults.get(xmlid.split('.')[-1], fallback)
        return '/sawatech_laundry/static/img/%s.svg' % name

    @api.model
    def counter_data(self):
        Price = self.env['laundry.price']
        services = self.env['laundry.service'].search([('by_kg', '=', False)])
        types = self.env['laundry.item.type'].search([])
        prices = {}
        for p in Price.search([('type_id', 'in', types.ids), ('service_id', 'in', services.ids)]):
            prices.setdefault(str(p.type_id.id), {})[str(p.service_id.id)] = {
                'normal': p.price,
                'express': Price._lookup(p.type_id, p.service_id, 'express'),
                'same_day': Price._lookup(p.type_id, p.service_id, 'same_day'),
            }
        cats = dict(types._fields['category']._description_selection(self.env))
        cur = self.env.company.currency_id
        return {
            'services': [{'id': s.id, 'name': s.name,
                          'color': s.color or SERVICE_COLORS.get(
                              s.get_external_id().get(s.id, '').split('.')[-1], '#1e88e5'),
                          'img': self._counter_picture(s, SERVICE_PICTURES, 'svc_generic')} for s in services],
            'types': [{'id': t.id, 'name': t.name, 'category': t.category,
                       'img': self._counter_picture(t, TYPE_PICTURES, 'generic')} for t in types],
            'categories': [{'key': k, 'name': cats[k]} for k in ('men', 'women', 'kids', 'household') if k in cats],
            'prices': prices,
            'speeds': [{'key': k, 'name': v} for k, v in self._fields['speed']._description_selection(self.env)],
            'currency': {'symbol': cur.symbol, 'position': cur.position, 'digits': cur.decimal_places},
        }

    @api.model
    def counter_find_partner(self, query):
        query = (query or '').strip()
        if len(query) < 2:
            return []
        digits = ''.join(c for c in query if c.isdigit())
        domain = [('name', 'ilike', query)]
        if len(digits) >= 3:
            domain = ['|', '|', ('name', 'ilike', query), ('phone', 'ilike', digits[-8:]),
                      ('mobile', 'ilike', digits[-8:])]
        partners = self.env['res.partner'].search(domain + [('type', '!=', 'private')], limit=8)
        return [{'id': p.id, 'name': p.name, 'phone': p.phone or p.mobile or ''} for p in partners]

    @api.model
    def counter_create(self, data):
        lines = [l for l in (data.get('lines') or []) if int(l.get('qty') or 0) > 0]
        if not lines:
            raise UserError(_('Tap at least one garment.'))
        partner = self.env['res.partner'].browse(int(data.get('partner_id') or 0)).exists()
        if not partner:
            new = data.get('new_partner') or {}
            name = (new.get('name') or '').strip()
            if not name:
                raise UserError(_('Choose the customer first.'))
            partner = self.env['res.partner'].sudo().create({'name': name, 'phone': (new.get('phone') or '').strip()})
        speed = data.get('speed') if data.get('speed') in ('normal', 'express', 'same_day') else 'normal'
        items = []
        for line in lines:
            vals = {'type_id': int(line['type_id']), 'service_id': int(line['service_id'])}
            items += [(0, 0, dict(vals)) for _i in range(min(int(line['qty']), 200))]
        order = self.create({
            'partner_id': partner.id,
            'speed': speed,
            'payment_timing': 'prepaid' if data.get('paid_now') else 'on_collect',
            'notes': (data.get('notes') or '').strip() or False,
            'item_ids': items,
        })
        # posted invoice at once; "paid now" registers the payment (cash drawer, or bank for cards)
        order.with_context(laundry_pay_method='bank' if data.get('pay_method') == 'bank' else 'cash')._invoice()
        action = self.env.ref('sawatech_laundry.report_laundry_receipt').report_action(order)
        return {'id': order.id, 'name': order.name, 'total': order.amount_total, 'count': order.item_count,
                'customer': partner.name, 'invoice': order.invoice_id.name or '',
                'paid': order.invoice_id.payment_state in ('paid', 'in_payment'), 'receipt': action}
