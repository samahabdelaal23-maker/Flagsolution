{
    'name': 'SawaTech Accessories Store',
    'summary': 'Accessories & jewellery: serial numbers sold from the POS, automatic warranties, repair orders '
               '(in/out of warranty), gold & silver pricing by weight, display locations, wholesale prices',
    'version': '18.0.1.0.0',
    'category': 'Sales/Retail',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['sawatech_vertical_base', 'sawatech_pos', 'pos_loyalty'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'views/product_views.xml',
        'views/warranty_repair_views.xml',
        'views/menus.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
