import base64

from odoo.tools import file_open


def post_init_hook(env):
    """Make the SawaTech page the home page of every website and brand the site."""
    with file_open('sawatech_site/static/img/sawatech_logo_dark.png', 'rb') as f:
        logo = base64.b64encode(f.read())
    with file_open('sawatech_site/static/img/favicon.png', 'rb') as f:
        favicon = base64.b64encode(f.read())
    for website in env['website'].search([]):
        website.write({'name': 'SawaTech', 'homepage_url': '/welcome', 'logo': logo, 'favicon': favicon})
