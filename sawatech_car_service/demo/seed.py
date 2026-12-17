# Run inside `odoo shell -d <db>` after sawatech_car_service is installed. Adds demo customers, cars, parts and jobs.
from datetime import timedelta
from odoo import fields
env = env  # noqa
if env['carservice.vehicle'].search_count([]):
    print('SEED: already seeded'); raise SystemExit
now = fields.Datetime.now()
wh = env['stock.warehouse'].search([('company_id', '=', env.company.id)], limit=1)
def part(name, price, cost, qty):
    p = env['product.product'].create({'name': name, 'type': 'consu', 'is_storable': True, 'lst_price': price,
                                       'standard_price': cost})
    env['stock.quant']._update_available_quantity(p, wh.lot_stock_id, qty)
    return p
P = {
    'oil': part('Engine Oil 5W-30 (1 L)', 2.8, 1.6, 120), 'oilf': part('Oil Filter', 3.5, 1.8, 40),
    'airf': part('Air Filter', 4.5, 2.2, 25), 'acf': part('Cabin A/C Filter', 4.0, 1.9, 25),
    'pads': part('Front Brake Pads (set)', 18.0, 9.5, 12), 'disc': part('Brake Disc', 22.0, 12.0, 8),
    'bat': part('Battery 70Ah', 38.0, 26.0, 6), 'gas': part('A/C Gas R134a', 9.0, 4.0, 15),
    'plug': part('Spark Plug', 3.2, 1.5, 48), 'wiper': part('Wiper Blades (pair)', 6.5, 3.0, 20),
}
T = lambda x: env.ref('sawatech_car_service.type_' + x)
T('oil').part_ids = [(6, 0, (P['oil'] | P['oilf']).ids)]
T('periodic').part_ids = [(6, 0, (P['oil'] | P['oilf'] | P['airf'] | P['acf']).ids)]
T('brakes').part_ids = [(6, 0, P['pads'].ids)]
T('ac').part_ids = [(6, 0, P['gas'].ids)]
T('battery').part_ids = [(6, 0, P['bat'].ids)]
customers = [('Ahmed Al Balushi', '99123456', 'ar_001'), ('Fatma Al Harthy', '92233445', 'ar_001'),
             ('Salim Al Rawahi', '96677889', 'ar_001'), ('John Carter', '95511223', 'en_US'),
             ('Maryam Al Lawati', '93344556', 'ar_001'), ('Khalid Al Hinai', '97788990', 'ar_001'),
             ('Priya Nair', '91122334', 'en_US'), ('Yousuf Al Saadi', '98899001', 'ar_001')]
cars = [('12345 AB', 'Toyota', 'Land Cruiser', 2020, 'White', 86000), ('4521 R', 'Nissan', 'Patrol', 2019, 'Silver', 112000),
        ('7788 MD', 'Hyundai', 'Tucson', 2022, 'Grey', 41000), ('3310 KS', 'Ford', 'Explorer', 2021, 'Black', 64000),
        ('9090 HH', 'Kia', 'Sportage', 2023, 'Red', 18000), ('6612 AA', 'Toyota', 'Camry', 2018, 'White', 151000),
        ('2205 BT', 'Honda', 'Accord', 2021, 'Blue', 52000), ('8181 SL', 'Mitsubishi', 'Pajero', 2017, 'Gold', 198000)]
techs = env['res.users'].search([('share', '=', False)], limit=1)
V = []
for (n, m, lang), (plate, make, model, year, color, km) in zip(customers, cars):
    p = env['res.partner'].create({'name': n, 'mobile': m, 'phone': m, 'lang': lang if env['res.lang']._lang_get(lang) else 'en_US'})
    V.append(env['carservice.vehicle'].create({'plate': plate, 'partner_id': p.id, 'make': make, 'model': model,
                                               'year': year, 'color': color, 'odometer': km}))
Job = env['carservice.job'].with_context(mail_notrack=True)
def job(v, types, days_ago, km_add, stage, complaint, extra_parts=()):
    lines = [(0, 0, {'service_type_id': T(t).id, 'name': T(t).name, 'duration': T(t).duration, 'price': T(t).price}) for t in types]
    parts = []
    for t in types:
        for pr in T(t).part_ids:
            parts.append((0, 0, {'product_id': pr.id, 'name': pr.name, 'qty': 4 if pr == P['oil'] else 1,
                                 'price_unit': pr.lst_price, 'source': 'ours'}))
    for name in extra_parts:
        parts.append((0, 0, {'name': name, 'qty': 1, 'source': 'customer'}))
    j = Job.create({'vehicle_id': v.id, 'partner_id': v.partner_id.id, 'odometer_in': v.odometer + km_add,
                    'date_in': now - timedelta(days=days_ago, hours=2), 'fuel_level': '50', 'complaint': complaint,
                    'technician_id': techs.id, 'service_line_ids': lines, 'part_line_ids': parts})
    j.date_promised = j.date_in + timedelta(hours=max(j.planned_hours, 1) + 3)
    steps = {'inspection': ['action_inspect'], 'quotation': ['action_inspect', 'action_send_estimate'],
             'in_progress': ['action_inspect', 'action_approve_counter'],
             'waiting_parts': ['action_inspect', 'action_approve_counter', 'action_wait_parts'],
             'quality': ['action_inspect', 'action_approve_counter', 'action_quality'],
             'ready': ['action_inspect', 'action_approve_counter', 'action_quality', 'action_ready'],
             'delivered': ['action_inspect', 'action_approve_counter', 'action_quality', 'action_ready', 'action_pay_cash',
                           'action_deliver']}.get(stage, [])
    for s in steps:
        getattr(j, s)()
    if stage in ('in_progress', 'waiting_parts', 'quality'):
        j.date_promised = now + timedelta(hours=3) if days_ago < 2 else now - timedelta(hours=5)
    return j
# history (delivered) — earlier months
job(V[0], ['periodic'], 150, -5000, 'delivered', 'Regular service')
job(V[1], ['brakes', 'oil'], 95, -3000, 'delivered', 'Brake noise + oil change')
job(V[5], ['oil', 'battery'], 60, -2000, 'delivered', 'Car not starting in the morning')
job(V[3], ['ac'], 30, -900, 'delivered', 'A/C not cold')
job(V[6], ['periodic', 'wash'], 12, 0, 'delivered', '50,000 km service')
job(V[2], ['oil'], 3, 0, 'delivered', 'Oil change')
# in the workshop now
job(V[0], ['diag', 'electrical'], 0, 0, 'received', 'Warning light on the dashboard')
job(V[4], ['oil', 'tyres'], 0, 0, 'inspection', 'Oil change and vibration at 100 km/h')
job(V[7], ['engine', 'diag'], 1, 0, 'quotation', 'Engine overheating')
job(V[1], ['ac'], 1, 0, 'in_progress', 'A/C making noise')
job(V[3], ['brakes'], 2, 0, 'waiting_parts', 'Brakes squeaking', ['Rear brake pads (customer)'])
job(V[5], ['periodic'], 0, 0, 'quality', 'Full service')
job(V[6], ['battery', 'wash'], 0, 0, 'ready', 'Battery weak')
# a car due for service soon
V[2].next_service_date = fields.Date.today() + timedelta(days=4)
env.cr.commit()
print('SEED: done', env['carservice.job'].search_count([]), 'jobs')
