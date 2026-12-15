{
    'name': 'SawaTech Theme',
    'summary': 'SawaTech backend: glass login, light top bar, sidebar menu, home screen, custom app icons',
    'version': '18.0.3.10.0',
    'category': 'Themes/Backend',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['web', 'mail', 'base_setup'],
    'data': [
        'views/webclient_templates.xml',
        'views/branding_views.xml',
        'data/branding_data.xml',
    ],
    'assets': {
        # Brand colors: loaded before Odoo's own variables so they win
        'web._assets_primary_variables': [
            ('before', 'web/static/src/scss/primary_variables.scss',
             'sawatech_theme/static/src/scss/sawa_colors.scss'),
        ],
        'web.assets_backend': [
            'sawatech_theme/static/src/scss/backend.scss',
            'sawatech_theme/static/src/js/sawa_url.js',
            'sawatech_theme/static/src/js/sawa_branding.js',
            'sawatech_theme/static/src/js/sawa_messaging.js',
            'sawatech_theme/static/src/js/sawa_settings_icons.js',
            'sawatech_theme/static/src/home/sawa_home.js',
            'sawatech_theme/static/src/home/sawa_home.xml',
            'sawatech_theme/static/src/home/sawa_home.scss',
            'sawatech_theme/static/src/sidebar/sawa_sidebar.js',
            'sawatech_theme/static/src/sidebar/sawa_sidebar.xml',
            'sawatech_theme/static/src/sidebar/sawa_sidebar.scss',
            'sawatech_theme/static/src/topbar/sawa_topbar.js',
            'sawatech_theme/static/src/topbar/sawa_topbar.xml',
            'sawatech_theme/static/src/topbar/sawa_topbar.scss',
        ],
        'web.assets_frontend': [
            'sawatech_theme/static/src/scss/login.scss',
            'sawatech_theme/static/src/js/login_extras.js',
        ],
    },
    'installable': True,
    'application': False,
}
