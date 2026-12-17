{
    'name': 'SawaTech Car Service',
    'summary': 'Car maintenance workshop: customers and vehicles, job cards, service types, labour and spare '
               'parts from stock, estimate approval, stage tracking with customer notifications, invoices, '
               'service history and next-service reminders',
    'version': '18.0.1.0.0',
    'category': 'Services/Car Service',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['sawatech_vertical_base', 'sawatech_dbfilter', 'stock'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'report/reports.xml',
        'views/config_views.xml',
        'views/vehicle_views.xml',
        'views/job_views.xml',
        'views/tracking_templates.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sawatech_car_service/static/src/scss/backend.scss',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
