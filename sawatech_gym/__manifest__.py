{
    'name': 'SawaTech Gym',
    'summary': 'Gym & club management: members, memberships with freeze/renew/upgrade, check-in kiosk, '
               'classes & bookings, personal training, trainers as staff with salary and commissions, workout '
               'plans and member schedules, diet plans, machines as fixed assets, lockers, measurements, shop POS',
    'version': '18.0.1.1.0',
    'category': 'Services/Gym',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['sawatech_vertical_base', 'sawatech_pos', 'sawatech_assets', 'hr'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'wizards/wizard_views.xml',
        'views/member_views.xml',
        'views/membership_views.xml',
        'views/class_views.xml',
        'views/pt_views.xml',
        'views/other_views.xml',
        'views/training_views.xml',
        'views/staff_views.xml',
        'report/program_report.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sawatech_gym/static/src/scss/kiosk.scss',
            'sawatech_gym/static/src/js/kiosk.js',
            'sawatech_gym/static/src/xml/kiosk.xml',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
