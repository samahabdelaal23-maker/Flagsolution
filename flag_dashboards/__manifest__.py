{
    'name': 'Flag Dashboards',
    'summary': 'A Flag overview screen for every app: key figures, a six-month chart, latest records and shortcuts',
    'version': '18.0.1.0.0',
    'category': 'Productivity',
    'author': 'The Flag Solutions',
    'license': 'LGPL-3',
    'depends': ['web', 'mail'],
    'data': [
        'views/flag_dashboard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'flag_dashboards/static/src/app_dashboard.js',
            'flag_dashboards/static/src/app_dashboard.xml',
            'flag_dashboards/static/src/app_dashboard.scss',
        ],
    },
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
}
