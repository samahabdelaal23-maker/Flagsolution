{
    'name': 'SawaTech Clothing Store',
    'summary': 'Clothing retail: models with size × colour variants, brands, seasons, size guides, multi-branch '
               'stock ("available in branch X"), styled POS with returns/exchanges, gift cards & store credit',
    'version': '18.0.1.0.0',
    'category': 'Sales/Retail',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['sawatech_vertical_base', 'sawatech_pos', 'pos_loyalty'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'views/views.xml',
        'views/menus.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
