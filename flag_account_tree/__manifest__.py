{
    'name': 'Flag Account Tree',
    'summary': 'Chart of Accounts drawn as a real tree: categories, types and accounts as branches',
    'version': '18.0.1.0.0',
    'category': 'Accounting/Accounting',
    'author': 'The Flag Solutions',
    'license': 'LGPL-3',
    'depends': ['account'],
    'data': [
        'views/account_tree_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'flag_account_tree/static/src/tree/account_tree.js',
            'flag_account_tree/static/src/tree/account_tree.xml',
            'flag_account_tree/static/src/tree/account_tree.scss',
        ],
    },
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
}
