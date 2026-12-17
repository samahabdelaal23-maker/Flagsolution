# Run inside `odoo shell -d <db>` after sawatech_gym is installed: demo trainers, members, memberships,
# machines (registered as fixed assets), exercises, workout & diet plans, member schedules and payroll.
# Safe to run twice: it stops if machines already exist.
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import fields

env = env  # noqa: F821
if env['gym.machine'].search_count([]):
    print('SEED: already seeded')
    raise SystemExit
today = fields.Date.context_today(env['gym.plan'])
now = fields.Datetime.now()
co = env.company
bank = env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', co.id)], limit=1)
cash = env['account.journal'].search([('type', '=', 'cash'), ('company_id', '=', co.id)], limit=1)

# ---------------------------------------------------------------- trainers (staff)
T = env['gym.trainer']
trainers = {}
for key, name, job, spec, salary, mc, ptc, fee in [
    ('ahmed', 'Ahmed Al Rashdi', 'Head Coach', 'Strength, Bodybuilding', 450, 5, 40, 8),
    ('sara', 'Sara Al Maskari', 'Fitness Trainer', 'Weight loss, Ladies classes', 380, 5, 40, 8),
    ('omar', 'Omar Al Siyabi', 'Fitness Trainer', 'Cardio, HIIT', 350, 4, 35, 7),
    ('nadia', 'Nadia Al Kindi', 'Nutrition Coach', 'Diet plans, Yoga', 320, 3, 30, 6),
]:
    trainers[key] = T.search([('name', '=', name)], limit=1) or T.create(
        {'name': name, 'job_title': job, 'specialties': spec, 'monthly_salary': salary,
         'membership_commission': mc, 'pt_commission': ptc, 'class_fee': fee,
         'phone': '+968 9%07d' % (hash(name) % 9999999),
         'joining_date': today - relativedelta(months=14)})
for t in T.search([]):
    if not t.monthly_salary:
        t.monthly_salary = 300
T.search([])._ensure_employee()

# ---------------------------------------------------------------- machines -> fixed assets
M = env['gym.machine']
machines = {}
for key, name, kind, zone, value, months_ago in [
    ('treadmill', 'Treadmill Pro T-900', 'cardio', 'Cardio Zone', 2400, 10),
    ('bike', 'Spin Bike S-300', 'cardio', 'Cardio Zone', 900, 10),
    ('rower', 'Rowing Machine R-50', 'cardio', 'Cardio Zone', 1100, 8),
    ('bench', 'Adjustable Bench', 'free', 'Free Weights', 280, 12),
    ('barbell', 'Olympic Barbell & Plates Set', 'free', 'Free Weights', 950, 12),
    ('dumbbells', 'Dumbbell Rack 2.5–40 kg', 'free', 'Free Weights', 1600, 12),
    ('smith', 'Smith Machine', 'strength', 'Strength Zone', 2100, 9),
    ('legpress', 'Leg Press 45°', 'strength', 'Strength Zone', 2600, 9),
    ('cable', 'Cable Crossover Station', 'strength', 'Strength Zone', 3200, 7),
    ('latpull', 'Lat Pulldown / Seated Row', 'strength', 'Strength Zone', 1900, 7),
    ('chestpress', 'Chest Press Machine', 'strength', 'Strength Zone', 1750, 6),
    ('mat', 'Yoga Mats & Bands Set', 'functional', 'Studio', 180, 5),
]:
    m = M.create({'name': name, 'kind': kind, 'zone': zone, 'purchase_value': value, 'useful_life_months': 60,
                  'purchase_date': today - relativedelta(months=months_ago, day=5), 'code': 'EQ-%03d' % (len(machines) + 1),
                  'paid_from_journal_id': bank.id})
    machines[key] = m
M.browse([m.id for m in machines.values()]).action_register_asset()
machines['rower'].state = 'maintenance'

# ---------------------------------------------------------------- exercises
E = env['gym.exercise']
ex = {}
for key, name, muscle, mach, sets, reps in [
    ('bench_press', 'Barbell Bench Press', 'chest', ['bench', 'barbell'], 4, '10'),
    ('chest_press', 'Machine Chest Press', 'chest', ['chestpress'], 3, '12'),
    ('cable_fly', 'Cable Fly', 'chest', ['cable'], 3, '15'),
    ('lat_pull', 'Lat Pulldown', 'back', ['latpull'], 4, '12'),
    ('seated_row', 'Seated Cable Row', 'back', ['latpull'], 3, '12'),
    ('db_row', 'One-arm Dumbbell Row', 'back', ['dumbbells', 'bench'], 3, '10'),
    ('squat', 'Smith Machine Squat', 'legs', ['smith'], 4, '10'),
    ('leg_press', 'Leg Press', 'legs', ['legpress'], 4, '12'),
    ('lunges', 'Dumbbell Lunges', 'legs', ['dumbbells'], 3, '12 each'),
    ('shoulder_press', 'Dumbbell Shoulder Press', 'shoulders', ['dumbbells', 'bench'], 3, '10'),
    ('lateral', 'Lateral Raise', 'shoulders', ['dumbbells'], 3, '15'),
    ('curl', 'Dumbbell Biceps Curl', 'arms', ['dumbbells'], 3, '12'),
    ('pushdown', 'Cable Triceps Pushdown', 'arms', ['cable'], 3, '12'),
    ('plank', 'Plank', 'core', ['mat'], 3, '45 sec'),
    ('crunch', 'Crunches', 'core', ['mat'], 3, '20'),
    ('treadmill', 'Treadmill Intervals', 'cardio', ['treadmill'], 1, '20 min'),
    ('bike', 'Spin Bike Ride', 'cardio', ['bike'], 1, '25 min'),
    ('rowing', 'Rowing', 'cardio', ['rower'], 1, '10 min'),
    ('stretch', 'Full Body Stretch', 'mobility', ['mat'], 1, '10 min'),
]:
    ex[key] = E.create({'name': name, 'muscle': muscle, 'default_sets': sets, 'default_reps': reps,
                        'machine_ids': [(6, 0, [machines[k].id for k in mach])]})
for e in ex.values():
    e.machine_ids.write({'exercise_ids': [(4, e.id)]})

# ---------------------------------------------------------------- workout plans (weekly schedule)
W = env['gym.workout.plan']
def plan(name, goal, level, weeks, trainer, days):
    lines = []
    for wd, focus, items in days:
        for i, k in enumerate(items):
            e = ex[k]
            lines.append((0, 0, {'weekday': wd, 'focus': focus, 'sequence': i, 'exercise_id': e.id,
                                 'sets': e.default_sets, 'reps': e.default_reps, 'rest_seconds': e.rest_seconds}))
    return W.create({'name': name, 'goal': goal, 'level': level, 'weeks': weeks, 'trainer_id': trainer.id,
                     'line_ids': lines})
wp_fatburn = plan('Fat Burn – 8 Weeks', 'weight_loss', 'beginner', 8, trainers['sara'], [
    ('5', 'Cardio & Core', ['treadmill', 'plank', 'crunch', 'stretch']),
    ('0', 'Full Body', ['leg_press', 'chest_press', 'lat_pull', 'bike']),
    ('2', 'Cardio & Legs', ['bike', 'lunges', 'plank', 'stretch']),
    ('3', 'Full Body', ['squat', 'seated_row', 'shoulder_press', 'treadmill'])])
wp_muscle = plan('Muscle Builder – Push / Pull / Legs', 'muscle', 'intermediate', 12, trainers['ahmed'], [
    ('5', 'Push: Chest & Shoulders', ['bench_press', 'cable_fly', 'shoulder_press', 'lateral', 'pushdown']),
    ('6', 'Pull: Back & Biceps', ['lat_pull', 'seated_row', 'db_row', 'curl']),
    ('0', 'Legs & Core', ['squat', 'leg_press', 'lunges', 'plank']),
    ('2', 'Push: Chest & Shoulders', ['chest_press', 'bench_press', 'lateral', 'pushdown']),
    ('3', 'Pull: Back & Biceps', ['lat_pull', 'db_row', 'curl', 'crunch'])])
wp_fit = plan('Fitness Starter – 6 Weeks', 'fitness', 'beginner', 6, trainers['omar'], [
    ('6', 'Full Body A', ['leg_press', 'chest_press', 'lat_pull', 'treadmill']),
    ('1', 'Full Body B', ['squat', 'seated_row', 'shoulder_press', 'bike']),
    ('3', 'Cardio & Mobility', ['rowing', 'plank', 'stretch'])])

# ---------------------------------------------------------------- diet plans
D = env['gym.diet.plan']
def diet(name, goal, trainer, water, items, notes):
    return D.create({'name': name, 'goal': goal, 'trainer_id': trainer.id, 'water_liters': water, 'notes': notes,
                     'line_ids': [(0, 0, dict(zip(('meal', 'food', 'quantity', 'calories', 'protein', 'carbs', 'fat'), i)))
                                  for i in items]})
dp_lean = diet('Lean 1800 kcal', 'weight_loss', trainers['nadia'], 3.0, [
    ('breakfast', 'Oats with milk and berries', '60 g oats + 200 ml', 380, 18, 55, 9),
    ('breakfast', 'Boiled eggs', '2 eggs', 140, 12, 1, 10),
    ('snack1', 'Greek yogurt', '150 g', 130, 15, 6, 4),
    ('lunch', 'Grilled chicken breast', '150 g', 250, 46, 0, 6),
    ('lunch', 'Brown rice', '120 g cooked', 150, 3, 32, 1),
    ('lunch', 'Green salad with olive oil', '1 bowl', 120, 2, 8, 9),
    ('snack2', 'Apple + almonds', '1 apple + 15 g', 180, 4, 25, 8),
    ('dinner', 'Grilled fish (hammour)', '150 g', 200, 38, 0, 5),
    ('dinner', 'Steamed vegetables', '1 plate', 100, 4, 18, 1)],
    'Drink 3 liters of water. No sugary drinks. Keep dinner 3 hours before sleep.')
dp_bulk = diet('Muscle Gain 2800 kcal', 'muscle', trainers['nadia'], 3.5, [
    ('breakfast', 'Eggs omelette with cheese', '4 eggs + 30 g', 420, 30, 3, 31),
    ('breakfast', 'Whole-grain bread', '2 slices', 160, 6, 30, 2),
    ('snack1', 'Banana + peanut butter', '1 banana + 30 g', 280, 8, 32, 16),
    ('lunch', 'Lean beef', '200 g', 420, 52, 0, 22),
    ('lunch', 'Rice', '200 g cooked', 260, 5, 57, 1),
    ('pre', 'Dates + coffee', '5 dates', 140, 1, 37, 0),
    ('post', 'Whey protein shake with milk', '1 scoop + 300 ml', 300, 35, 20, 7),
    ('dinner', 'Chicken with sweet potato', '200 g + 200 g', 520, 48, 40, 14),
    ('dinner', 'Salad', '1 bowl', 80, 2, 8, 4)],
    'Eat every 3 hours. Protein after every workout. Sleep 8 hours.')

# ---------------------------------------------------------------- members and memberships
Plan = env['gym.plan']
monthly = Plan.search([('duration_unit', '=', 'month'), ('duration_value', '=', 1)], limit=1) or Plan.search([], limit=1)
quarter = Plan.search([('duration_unit', '=', 'month'), ('duration_value', '=', 3)], limit=1) or monthly
annual = Plan.search([('duration_unit', '=', 'year')], limit=1) or quarter
monthly.write({'workout_plan_id': wp_fit.id})
Partner = env['res.partner']
people = [('Khalid Al Balushi', 'male', annual, wp_muscle, dp_bulk, 'ahmed', 40),
          ('Fatma Al Harthy', 'female', quarter, wp_fatburn, dp_lean, 'sara', 20),
          ('Salim Al Hinai', 'male', quarter, wp_muscle, dp_bulk, 'ahmed', 12),
          ('Maryam Al Lawati', 'female', monthly, wp_fatburn, dp_lean, 'sara', 6),
          ('Yousuf Al Saadi', 'male', monthly, wp_fit, False, 'omar', 3),
          ('Aisha Al Busaidi', 'female', quarter, wp_fatburn, dp_lean, 'nadia', 25),
          ('Hamed Al Amri', 'male', annual, wp_fit, dp_lean, 'omar', 60),
          ('Noor Al Riyami', 'female', monthly, wp_fit, False, 'sara', 2),
          ('John Carter', 'male', monthly, wp_muscle, dp_bulk, 'ahmed', 9),
          ('Laila Al Farsi', 'female', quarter, wp_fatburn, dp_lean, 'nadia', 15)]
Mem = env['gym.membership']
for i, (name, gender, plan_, wp, dp, tkey, days_ago) in enumerate(people):
    p = Partner.create({'name': name, 'gym_member': True, 'gym_gender': gender, 'mobile': '+968 9%03d %04d' % (100 + i, 2000 + i * 37),
                        'gym_birthdate': today - relativedelta(years=22 + i * 2)})
    mem = Mem.create({'member_id': p.id, 'plan_id': plan_.id, 'date_start': today - timedelta(days=days_ago),
                      'trainer_id': trainers[tkey].id, 'workout_plan_id': wp.id, 'diet_plan_id': dp.id if dp else False})
    mem.action_activate()
    inv = mem.invoice_id
    if inv:
        if inv.state == 'draft':
            inv.invoice_date = mem.date_start if mem.date_start.month == today.month else today
            inv.action_post()
        if i not in (4, 7):  # two unpaid
            env['account.payment.register'].with_context(active_model='account.move', active_ids=inv.ids).create(
                {'journal_id': (cash if i % 2 else bank).id})._create_payments()
    if mem.session_ids:
        mem.session_ids.filtered(lambda s: s.date < today)[:-1].write({'state': 'done'})
        mem.session_ids.filtered(lambda s: s.date < today)[-1:].write({'state': 'missed'})

# ---------------------------------------------------------------- payroll for this month
payouts = env['gym.trainer.payout'].browse(env['gym.trainer.payout'].action_generate_month()['domain'][0][2])
for p in payouts.filtered(lambda r: r.trainer_id == trainers['ahmed']):
    p.bonus = 30
env.cr.commit()
print('SEED: done', M.search_count([]), 'machines,', len(payouts), 'payouts,',
      env['gym.member.session'].search_count([]), 'training days')
