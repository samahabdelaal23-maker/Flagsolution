from . import models
from . import controllers
from . import wizards


def post_init_hook(env):
    """Make sure every company has a 5% sales VAT and a rental service product."""
    env['res.company'].search([])._sawa_rental_setup_defaults()
