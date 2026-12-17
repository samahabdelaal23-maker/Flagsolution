{
    'name': 'SawaTech Laundry',
    'summary': 'Laundry & dry cleaning: per-item tags and tracking, price list by item × service × speed, '
               'scan station, racks, pickup & delivery, claims, receipts and tag printing',
    'version': '18.0.1.1.0',
    'category': 'Services/Laundry',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['sawatech_vertical_base'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'report/reports.xml',
        'views/config_views.xml',
        'views/order_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sawatech_laundry/static/src/scss/scan.scss',
            'sawatech_laundry/static/src/js/scan.js',
            'sawatech_laundry/static/src/xml/scan.xml',
            'sawatech_laundry/static/src/scss/counter.scss',
            'sawatech_laundry/static/src/js/counter.js',
            'sawatech_laundry/static/src/xml/counter.xml',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
