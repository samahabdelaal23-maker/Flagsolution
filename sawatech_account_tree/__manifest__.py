{
    'name': 'Sawa Account Tree',
    'summary': 'Chart of Accounts drawn as a real tree: categories, types and accounts as branches',
    'version': '18.0.1.0.0',
    'category': 'Accounting/Accounting',
    'author': 'The Sawa Solutions',
    'license': 'LGPL-3',
    'depends': ['account'],
    'data': [
        'views/account_tree_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sawatech_account_tree/static/src/tree/account_tree.js',
            'sawatech_account_tree/static/src/tree/account_tree.xml',
            'sawatech_account_tree/static/src/tree/account_tree.scss',
        ],
    },
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
}
