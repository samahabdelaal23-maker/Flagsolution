{
    'name': 'SawaTech Vertical Base',
    'summary': 'Shared tools for SawaTech business systems: KPI dashboard and helpers',
    'version': '18.0.1.0.0',
    'category': 'Hidden',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['mail', 'account', 'sawatech_theme'],
    'data': [],
    'assets': {
        'web.assets_backend': [
            'sawatech_vertical_base/static/src/scss/dashboard.scss',
            'sawatech_vertical_base/static/src/js/dashboard.js',
            'sawatech_vertical_base/static/src/xml/dashboard.xml',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
}
