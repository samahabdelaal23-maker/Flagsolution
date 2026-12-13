import math
from datetime import datetime, time, timedelta

import pytz

FUEL_LEVELS = [
    ('0', 'Empty'), ('1', '1/8'), ('2', '1/4'), ('3', '3/8'), ('4', '1/2'),
    ('5', '5/8'), ('6', '3/4'), ('7', '7/8'), ('8', 'Full'),
]

VEHICLE_STATES = [
    ('available', 'Available'),
    ('reserved', 'Reserved'),
    ('rented', 'On Rent'),
    ('maintenance', 'Maintenance'),
    ('accident', 'Accident / Repair'),
    ('police', 'Held by Police'),
    ('out_of_service', 'Out of Service'),
    ('sold', 'Sold'),
]

CONTRACT_TYPES = [
    ('daily', 'Daily'),
    ('weekly', 'Weekly'),
    ('monthly', 'Monthly'),
    ('long_term', 'Long Term'),
    ('lease_to_own', 'Lease to Own'),
]

PERIODIC_TYPES = ('monthly', 'long_term', 'lease_to_own')


def days_between(start, end):
    return max((end - start).total_seconds(), 0.0) / 86400.0


def billable_days(start, end, grace_minutes):
    """Started days with a grace period: 2 days + 40 min (grace 60) = 2 days."""
    exact = days_between(start, end)
    full = math.floor(exact + 1e-9)
    rest_minutes = (exact - full) * 1440.0
    if rest_minutes > (grace_minutes or 0) + 1e-6:
        full += 1
    return max(full, 1)


def utc_day_bounds(env, day):
    """UTC naive datetimes for the start/end of a local day of the current user."""
    tz = pytz.timezone(env.user.tz or env.context.get('tz') or 'Asia/Muscat')
    start = tz.localize(datetime.combine(day, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
    return start, start + timedelta(days=1)
