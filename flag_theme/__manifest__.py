{
    'name': 'Flag Theme',
    'summary': 'The Flag Solutions backend: glass login, light top bar, sidebar menu, home screen, custom app icons',
    'version': '18.0.3.5.0',
    'category': 'Themes/Backend',
    'author': 'The Flag Solutions',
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
             'flag_theme/static/src/scss/flag_colors.scss'),
        ],
        'web.assets_backend': [
            'flag_theme/static/src/scss/backend.scss',
            'flag_theme/static/src/js/flag_url.js',
            'flag_theme/static/src/js/flag_branding.js',
            'flag_theme/static/src/js/flag_messaging.js',
            'flag_theme/static/src/js/flag_settings_icons.js',
            'flag_theme/static/src/home/flag_home.js',
            'flag_theme/static/src/home/flag_home.xml',
            'flag_theme/static/src/home/flag_home.scss',
            'flag_theme/static/src/sidebar/flag_sidebar.js',
            'flag_theme/static/src/sidebar/flag_sidebar.xml',
            'flag_theme/static/src/sidebar/flag_sidebar.scss',
            'flag_theme/static/src/topbar/flag_topbar.js',
            'flag_theme/static/src/topbar/flag_topbar.xml',
            'flag_theme/static/src/topbar/flag_topbar.scss',
        ],
        'web.assets_frontend': [
            'flag_theme/static/src/scss/login.scss',
            'flag_theme/static/src/js/login_extras.js',
        ],
    },
    'installable': True,
    'application': False,
}
