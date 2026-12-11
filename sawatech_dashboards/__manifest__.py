{
    'name': 'SawaTech Dashboards',
    'summary': 'A Sawa overview screen for every app: key figures, a six-month chart, latest records and shortcuts',
    'version': '18.0.1.0.2',
    'category': 'Productivity',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['web', 'mail'],
    'data': [
        'views/sawa_dashboard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sawatech_dashboards/static/src/app_dashboard.js',
            'sawatech_dashboards/static/src/app_dashboard.xml',
            'sawatech_dashboards/static/src/app_dashboard.scss',
        ],
    },
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
}
