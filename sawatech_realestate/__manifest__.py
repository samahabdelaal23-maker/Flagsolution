{
    'name': 'SawaTech Real Estate Rental',
    'summary': 'Property management: buildings and units, tenants, leases with rent schedules (monthly to annual), '
               'automatic rent invoices, overdue follow-up, renewals and early termination, deposits, maintenance '
               'requests, owner statements and an occupancy dashboard',
    'version': '18.0.1.0.0',
    'category': 'Services/Real Estate',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['sawatech_vertical_base'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'wizards/wizard_views.xml',
        'views/property_views.xml',
        'views/lease_views.xml',
        'views/maintenance_views.xml',
        'views/partner_views.xml',
        'views/settings_views.xml',
        'report/reports.xml',
        'views/menus.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
