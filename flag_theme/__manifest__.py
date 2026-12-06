{
    'name': 'Flag Theme',
    'summary': 'Rebrands the Odoo backend as "Flag": colors, title, favicon and login page',
    'version': '18.0.1.0.0',
    'category': 'Themes/Backend',
    'author': 'Flag',
    'license': 'LGPL-3',
    'depends': ['web'],
    'data': [
        'views/webclient_templates.xml',
    ],
    'assets': {
        # Brand colors: loaded before Odoo's own variables so they win
        'web._assets_primary_variables': [
            ('before', 'web/static/src/scss/primary_variables.scss',
             'flag_theme/static/src/scss/flag_colors.scss'),
        ],
        'web.assets_backend': [
            'flag_theme/static/src/scss/backend.scss',
            'flag_theme/static/src/js/flag_branding.js',
        ],
        'web.assets_frontend': [
            'flag_theme/static/src/scss/login.scss',
        ],
    },
    'installable': True,
    'application': False,
}
