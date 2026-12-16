"""Sample data for demos: a car rental office called "Motors".

Run from Car Rental > Configuration > Settings > Load Motors Demo Data.
Everything is created through the normal flows (hand-over, monthly billing, swap, return),
so the records look exactly like real ones.
"""
import base64
from datetime import datetime, time, timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import file_open

DEMO_TERMS = """
<h4>Rental Terms &amp; Conditions / شروط وأحكام التأجير</h4>
<ol>
<li>The renter must hold a valid driving licence and ID for the whole rental period.
 / يجب أن تكون رخصة القيادة والبطاقة سارية طوال مدة الإيجار.</li>
<li>Monthly and yearly contracts are invoiced every month in advance and paid within 7 days.
 / العقود الشهرية والسنوية تُفوتر شهريًا مقدّمًا وتُسدَّد خلال 7 أيام.</li>
<li>If the vehicle breaks down through no fault of the renter, Motors replaces it at no extra cost.
 / إذا تعطلت السيارة بدون خطأ من المستأجر، يلتزم المكتب بتبديلها بدون تكلفة إضافية.</li>
<li>Damage caused by the renter, and the replacement vehicle in that case, are charged to the renter.
 / الأضرار الناتجة عن المستأجر وتكلفة السيارة البديلة في هذه الحالة على المستأجر.</li>
<li>Traffic fines during the rental are charged to the renter with a handling fee, on the next invoice.
 / المخالفات المرورية خلال مدة الإيجار على المستأجر مع رسوم إدارية، وتُضاف على الفاتورة التالية.</li>
<li>Late return is charged per hour, and as a full day after the allowed hours.
 / التأخير في الإرجاع يُحسب بالساعة، ويُحسب يومًا كاملًا بعد الساعات المسموحة.</li>
<li>The vehicle is returned with the same fuel level; missing fuel is charged.
 / تُرجَع السيارة بنفس مستوى الوقود، والنقص يُحسب على المستأجر.</li>
</ol>
"""

PEOPLE = {
    'ahmed': ('Ahmed Al-Balushi', '+968 9123 4501', 'ahmed.balushi@example.com', '11223344'),
    'khalid': ('Khalid Al-Harthy', '+968 9123 4502', 'khalid.harthy@example.com', '22334455'),
    'fatma': ('Fatma Al-Rawahi', '+968 9123 4503', 'fatma.rawahi@example.com', '33445566'),
    'salim': ('Salim Al-Hinai', '+968 9123 4504', 'salim.hinai@example.com', '44556677'),
    'yousuf': ('Yousuf Al-Amri', '+968 9123 4505', 'yousuf.amri@example.com', '55667788'),
    'maryam': ('Maryam Al-Saadi', '+968 9123 4506', 'maryam.saadi@example.com', '66778899'),
}

# brand, model, year, plate, category xmlid, odometer, colour
VEHICLES = [
    ('Mercedes-Benz', 'C200', 2024, '4521 A', 'category_luxury', 12000, 'Black'),
    ('BMW', '320i', 2023, '7788 B', 'category_luxury', 8000, 'White'),
    ('Toyota', 'Camry', 2024, '3310 C', 'category_sedan', 21000, 'Silver'),
    ('Toyota', 'Land Cruiser', 2023, '9090 D', 'category_suv', 34000, 'White'),
    ('Hyundai', 'Elantra', 2024, '5121 E', 'category_compact', 15000, 'Grey'),
    ('Nissan', 'Sunny', 2024, '6262 F', 'category_economy', 26000, 'White'),
    ('Nissan', 'Sunny', 2024, '6263 F', 'category_economy', 19000, 'Red'),
    ('Kia', 'Sportage', 2024, '8181 G', 'category_suv', 11000, 'Blue'),
    ('Toyota', 'Hiace', 2023, '2020 H', 'category_van', 47000, 'White'),
    ('Hyundai', 'Accent', 2023, '1414 J', 'category_economy', 39000, 'Silver'),
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    def action_rental_load_demo(self):
        self.ensure_one()
        self.env['sawa.rental.contract'].with_company(self)._sawa_load_motors_demo()
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _('Demo data loaded'), 'type': 'success', 'sticky': False,
                           'message': _('Motors: 10 vehicles, 7 customers and 6 contracts are ready.'),
                           'next': {'type': 'ir.actions.client', 'tag': 'reload'}}}


class RentalContractDemo(models.Model):
    _inherit = 'sawa.rental.contract'

    def _sawa_demo_img(self, name):
        with file_open('sawatech_car_rental/static/demo/%s' % name, 'rb') as f:
            return base64.b64encode(f.read())

    def _sawa_demo_dt(self, day, hour=10):
        """Local (Muscat) date + hour -> naive UTC datetime."""
        tz = pytz.timezone(self.env.user.tz or 'Asia/Muscat')
        local = tz.localize(datetime.combine(day, time(hour, 0)))
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    def _sawa_load_motors_demo(self):
        env = self.env
        company = env.company
        Branch = env['sawa.rental.branch']
        if Branch.search([('code', '=', 'MOT'), ('company_id', 'in', (company.id, False))], limit=1):
            raise UserError(_('The Motors demo data is already loaded.'))
        company._sawa_rental_setup_defaults()
        if not company.rental_terms:
            company.rental_terms = DEMO_TERMS
        today = fields.Date.context_today(self)
        dt = self._sawa_demo_dt
        ref = lambda x: env.ref('sawatech_car_rental.%s' % x)

        branch = Branch.create({'name': 'Motors – Al Khuwair', 'code': 'MOT', 'company_id': company.id})

        # ------------------------------------------------------------ vehicles
        Brand, Model = env['fleet.vehicle.model.brand'], env['fleet.vehicle.model']
        vehicles = {}
        for brand_name, model_name, year, plate, cat, km, colour in VEHICLES:
            brand = Brand.search([('name', '=ilike', brand_name)], limit=1) or Brand.create({'name': brand_name})
            model = Model.search([('brand_id', '=', brand.id), ('name', '=ilike', model_name)], limit=1) \
                or Model.create({'name': model_name, 'brand_id': brand.id, 'vehicle_type': 'car'})
            v = env['fleet.vehicle'].create({
                'model_id': model.id, 'license_plate': plate, 'model_year': str(year), 'color': colour,
                'company_id': company.id, 'rental_category_id': ref(cat).id, 'rental_branch_id': branch.id,
                'odometer': km, 'registration_expiry': today + relativedelta(months=7),
                'insurance_company': 'Dhofar Insurance', 'insurance_policy': 'MOT-%s' % plate.replace(' ', ''),
                'insurance_expiry': today + relativedelta(months=9), 'next_service_km': km + 5000,
            })
            vehicles[plate] = v
        vehicles['1414 J'].insurance_expiry = today + timedelta(days=18)  # shows the document alert

        # ----------------------------------------------------------- customers
        Partner = env['res.partner']
        oman = env.ref('base.om', raise_if_not_found=False)
        people = {}
        for key, (name, phone, email, id_no) in PEOPLE.items():
            people[key] = Partner.create({
                'name': name, 'phone': phone, 'email': email, 'country_id': oman.id if oman else False,
                'city': 'Muscat', 'rental_id_type': 'national_id', 'rental_id_number': id_no,
                'rental_id_expiry': today + relativedelta(years=3), 'rental_nationality_id': oman.id if oman else False,
                'rental_birthdate': today - relativedelta(years=34), 'rental_license_number': 'L-%s' % id_no[::-1],
                'rental_license_country_id': oman.id if oman else False,
                'rental_license_expiry': today + relativedelta(years=4),
                'rental_id_image': self._sawa_demo_img('%s_id.jpg' % key),
                'rental_license_image': self._sawa_demo_img('%s_licence.jpg' % key),
            })
        majan = Partner.create({'name': 'Majan Logistics LLC', 'is_company': True, 'phone': '+968 2450 0100',
                                'email': 'fleet@majanlogistics.example.com', 'city': 'Muscat',
                                'country_id': oman.id if oman else False, 'rental_credit_limit': 5000})
        people['yousuf'].parent_id = majan
        garage = Partner.create({'name': 'Al Maha Auto Service', 'is_company': True, 'city': 'Muscat'})
        signature = self._sawa_demo_img('signature.png')

        def contract(partner, plate, ctype, start, duration, signer, **extra):
            vals = {
                'partner_id': partner.id, 'contract_type': ctype, 'category_id': vehicles[plate].rental_category_id.id,
                'date_start': start, 'duration': duration, 'branch_id': branch.id, 'return_branch_id': branch.id,
                'checkout_vehicle_id': vehicles[plate].id, 'checkout_km': vehicles[plate].odometer,
                'checkout_fuel': '8', 'customer_signature': signature if signer else False, 'signed_by': signer,
            }
            vals.update(extra)
            unit = {'daily': 'days', 'weekly': 'weeks'}.get(ctype, 'years' if ctype == 'yearly' else 'months')
            vals.setdefault('date_end', start + relativedelta(**{unit: duration}))
            return self.create(vals)

        def run_billing(c, until):
            for s in c.schedule_ids.filtered(lambda s: s.state == 'planned' and s.date_due <= until).sorted('sequence'):
                c._invoice_schedule_line(s)

        # 1) Ahmed – yearly Mercedes at 200 / month, 4 months and 20 days ago; breakdown in month 5 -> BMW
        start = dt(today - relativedelta(months=4, days=20))
        ahmed = contract(people['ahmed'], '4521 A', 'yearly', start, 1, 'Ahmed Al-Balushi',
                         monthly_rate=200.0, deposit_amount=200.0, deposit_method='card_hold',
                         deposit_reference='AUTH-552910')
        ahmed.action_activate()
        run_billing(ahmed, (start + relativedelta(months=3)).date() - timedelta(days=1))   # months 1-3
        env['sawa.rental.fine'].create({
            'reference': 'ROP-2026-118204', 'vehicle_id': vehicles['4521 A'].id, 'authority': 'rop',
            'violation_datetime': start + relativedelta(months=2, days=12, hours=6),
            'violation_type': 'Speeding (Sultan Qaboos St.)', 'location': 'Al Qurum', 'amount': 15.0,
        })  # matched + charged automatically -> lands on month 4
        run_billing(ahmed, today)                                                            # months 4-5
        swap_at = dt(today - timedelta(days=10), 9)
        wiz = env['sawa.rental.swap.wizard'].with_context(default_contract_id=ahmed.id).create({
            'contract_id': ahmed.id, 'swap_datetime': swap_at, 'reason_id': ref('swap_breakdown').id,
            'km_in': 19200, 'fuel_in': '6', 'old_vehicle_state': 'maintenance',
            'fault_description': 'Gearbox fault – car stopped on the highway', 'garage_id': garage.id,
            'new_vehicle_id': vehicles['7788 B'].id, 'km_out': 8000, 'fuel_out': '8',
            'notes': 'Replacement handed over at the customer office.',
        })
        wiz.action_confirm()
        job = env['sawa.rental.maintenance'].search([('vehicle_id', '=', vehicles['4521 A'].id)], limit=1)
        job.write({'cost': 180.0, 'date_end': today + timedelta(days=4)})

        # 2) Majan Logistics – monthly Land Cruiser for 3 months, 40 days ago, driver Yousuf
        start = dt(today - timedelta(days=40), 8)
        majan_c = contract(majan, '9090 D', 'monthly', start, 3, 'Yousuf Al-Amri',
                           driver_ids=[(6, 0, people['yousuf'].ids)], deposit_amount=300.0, deposit_method='cheque',
                           deposit_reference='CHQ 004512')
        majan_c.action_activate()
        run_billing(majan_c, today)

        # 3) Khalid – daily Camry, 3 days, returned 5 hours late with 6/8 fuel, plus a parking fine
        start = dt(today - timedelta(days=12), 11)
        khalid = contract(people['khalid'], '3310 C', 'daily', start, 3, 'Khalid Al-Harthy',
                          deposit_amount=150.0, deposit_method='cash')
        khalid.action_activate()
        ret = env['sawa.rental.return.wizard'].with_context(default_contract_id=khalid.id).create({
            'contract_id': khalid.id, 'return_datetime': khalid.date_end + timedelta(hours=5), 'km_in': 21000 + 640,
            'fuel_in': '6', 'vehicle_state': 'available', 'notes': 'Clean, no new scratches.', 'create_invoice': True,
        })
        ret.action_confirm()
        env['sawa.rental.fine'].create({
            'reference': 'MM-77120', 'vehicle_id': vehicles['3310 C'].id, 'authority': 'parking',
            'violation_datetime': start + timedelta(days=1, hours=3), 'violation_type': 'Parking without ticket',
            'location': 'Muttrah', 'amount': 5.0,
        })

        # 4) Fatma – weekly Elantra for 2 weeks, started 3 days ago
        fatma = contract(people['fatma'], '5121 E', 'weekly', dt(today - timedelta(days=3), 12), 2, 'Fatma Al-Rawahi',
                         insurance_type='full', deposit_amount=100.0)
        fatma.action_activate()

        # 5) Salim – daily Sunny, due back yesterday: overdue
        salim = contract(people['salim'], '6262 F', 'daily', dt(today - timedelta(days=4), 9), 3, 'Salim Al-Hinai',
                         deposit_amount=100.0)
        salim.action_activate()

        # 6) Maryam – draft for tomorrow, documents uploaded, not signed yet
        contract(people['maryam'], '8181 G', 'daily', dt(today + timedelta(days=1), 10), 3, False,
                 deposit_amount=200.0)

        # workshop history: a finished service on the Accent
        env['sawa.rental.maintenance'].create({
            'name': '40,000 km service', 'vehicle_id': vehicles['1414 J'].id, 'maintenance_type': 'service',
            'date_start': today - timedelta(days=25), 'date_end': today - timedelta(days=24), 'odometer': 39000,
            'next_service_km': 49000, 'vendor_id': garage.id, 'cost': 35.0, 'state': 'done',
        })

        # GPS: last positions and the road each car took over the last hours
        now = fields.Datetime.now()
        routes = {
            '7788 B': ('860001001', [(23.595, 58.43), (23.67, 58.19), (23.68, 57.88), (23.75, 57.62), (23.85, 57.44),
                                     (23.97, 57.10), (24.17, 56.89), (24.347, 56.735)], 'Sohar – Falaj Al Qabail'),
            '9090 D': ('860001002', [(23.595, 58.43), (23.20, 58.02), (22.93, 57.53), (22.38, 57.53), (21.60, 57.10),
                                     (20.80, 56.70), (19.96, 56.30), (19.70, 57.20), (19.66, 57.70)], 'Duqm – Port road'),
            '5121 E': ('860001003', [(23.595, 58.43), (23.40, 58.10), (23.10, 57.80), (22.933, 57.533)], 'Nizwa – Souq'),
            '6262 F': ('860001004', [(23.595, 58.43), (23.39, 57.42), (23.30, 56.90), (23.226, 56.515)], 'Ibri – Main road'),
            '4521 A': ('860001005', [(23.571, 58.192)], 'Al Maha Auto Service – Ghala'),
            '3310 C': ('860001006', [(23.5952, 58.4291)], 'Motors – Al Khuwair'),
            '6263 F': ('860001007', [(23.5949, 58.4297)], 'Motors – Al Khuwair'),
            '8181 G': ('860001008', [(23.5955, 58.4302)], 'Motors – Al Khuwair'),
            '2020 H': ('860001009', [(23.5946, 58.4288)], 'Motors – Al Khuwair'),
            '1414 J': ('860001010', [(23.593, 58.284)], 'Muscat Airport – delivery'),
        }
        for plate, (tracker, points, place) in routes.items():
            v = vehicles[plate]
            v.rental_tracker_id = tracker
            n = len(points)
            for i, (lat, lng) in enumerate(points):
                when = now - timedelta(minutes=(n - 1 - i) * 45 + 3)
                moving = 0 < i < n - 1
                v._rental_log_position(lat, lng, when=when, speed=96.0 if moving else 0.0,
                                       place=place if i == n - 1 else None, source='gps')

        # post the invoices in date order and record the payments customers made
        moves = (ahmed | majan_c | khalid).invoice_ids.filtered(lambda m: m.state == 'draft').sorted(
            lambda m: (m.invoice_date or today, m.id))
        for m in moves:
            m.action_post()
        paid = ahmed.schedule_ids.filtered(lambda s: s.sequence <= 4).invoice_id \
            | majan_c.schedule_ids.filtered(lambda s: s.sequence == 1).invoice_id \
            | khalid.invoice_ids
        for m in paid.filtered(lambda m: m.state == 'posted'):
            env['account.payment.register'].with_context(active_model='account.move', active_ids=m.ids).create({
                'payment_date': (m.invoice_date or today) + timedelta(days=3),
            })._create_payments()
        return True
