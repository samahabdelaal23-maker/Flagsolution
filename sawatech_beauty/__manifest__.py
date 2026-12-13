{
    'name': 'SawaTech Beauty Center',
    'summary': 'Salon & beauty center: multi-service appointments booking staff + room/chair/device with conflict '
               'checks, client profiles (preferences, warnings, colour formula), session packages, consent forms '
               'with signature, staff commissions, retail POS',
    'version': '18.0.1.0.0',
    'category': 'Services/Beauty',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['sawatech_vertical_base', 'sawatech_pos'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'views/config_views.xml',
        'views/appointment_views.xml',
        'views/client_views.xml',
        'views/menus.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
