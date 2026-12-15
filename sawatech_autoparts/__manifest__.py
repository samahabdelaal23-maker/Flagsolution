{
    'name': 'SawaTech Auto Spare Parts',
    'summary': 'Spare parts shop: OEM and cross-reference part numbers, vehicle fitment (make / model / year) finder, '
               'workshop and fleet prices with credit limits, quotations for garages, lost-sales log for purchasing, '
               'parts counter POS and dashboard',
    'version': '18.0.1.0.0',
    'category': 'Sales/Retail',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['sawatech_vertical_base', 'sawatech_pos', 'sale_management', 'purchase_stock'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'wizards/wizard_views.xml',
        'views/vehicle_views.xml',
        'views/product_views.xml',
        'views/sale_views.xml',
        'views/partner_views.xml',
        'views/lost_sale_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': ['sawatech_autoparts/static/src/js/pos_search.js'],
    },
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
