{
    'name': 'SawaTech Pharmacy',
    'summary': 'Pharmacy: medicines with batches and expiry (FEFO), prescriptions with drug-interaction and '
               'allergy checks, patients, insurance co-pay split, expiry watch, POS counter and dashboard',
    'version': '18.0.1.0.0',
    'category': 'Sales/Pharmacy',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['sawatech_vertical_base', 'sawatech_pos', 'product_expiry', 'purchase_stock'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'views/product_views.xml',
        'views/patient_views.xml',
        'views/prescription_views.xml',
        'views/stock_views.xml',
        'views/menus.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
