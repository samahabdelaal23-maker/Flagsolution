{
    'name': 'Flag Theme',
    'summary': 'Rebrands Odoo as The Flag Solutions: colors, logo, login page and a new home screen',
    'version': '18.0.1.2.0',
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
            'flag_theme/static/src/home/flag_home.js',
            'flag_theme/static/src/home/flag_home.xml',
            'flag_theme/static/src/home/flag_home.scss',
        ],
        'web.assets_frontend': [
            'flag_theme/static/src/scss/login.scss',
            'flag_theme/static/src/js/login_tilt.js',
        ],
    },
    'installable': True,
    'application': False,
}
