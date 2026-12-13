from . import models
from . import wizards


def post_init_hook(env):
    env['res.company'].search([])._sawa_ensure_accounting()
    cats = env['pos.category'].browse([env.ref('sawatech_gym.pos_cat_%s' % k).id for k in ('passes', 'supplements', 'drinks', 'snacks', 'gear')])
    env['pos.config']._sawa_setup_shop('Gym Shop', cats)
