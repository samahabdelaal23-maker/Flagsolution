{
    'name': 'SawaTech Flower Shop',
    'summary': 'Flower shop: bouquet recipes from fresh stock (FEFO batches, wastage), orders with card '
               'messages and custom designs, production board, deliveries by zone, subscriptions, POS',
    'version': '18.0.1.0.0',
    'category': 'Sales/Flower Shop',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['sawatech_vertical_base', 'sawatech_pos'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'views/stock_views.xml',
        'views/product_views.xml',
        'report/card_report.xml',
        'views/order_views.xml',
        'views/menus.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
