{
    'name': 'Flag Accounting',
    'summary': 'Grouped chart of accounts with automatic codes, on-screen financial reports and a new accounting dashboard',
    'version': '18.0.1.0.1',
    'category': 'Accounting/Accounting',
    'author': 'The Flag Solutions',
    'license': 'LGPL-3',
    'depends': ['account'],
    'data': [
        'views/flag_accounting_views.xml',
        'views/dashboard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'flag_accounting/static/src/coa/coa.js',
            'flag_accounting/static/src/coa/coa.xml',
            'flag_accounting/static/src/coa/coa.scss',
            'flag_accounting/static/src/report/report.js',
            'flag_accounting/static/src/report/report.xml',
            'flag_accounting/static/src/report/report.scss',
            'flag_accounting/static/src/dashboard/dashboard_graph.js',
            'flag_accounting/static/src/dashboard/dashboard.scss',
        ],
    },
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
}
