{
    'name': 'SawaTech Fixed Assets',
    'summary': 'Fixed asset register with purchase entries, monthly straight-line depreciation posted to the '
               'books, book values and disposal (sale / write-off) with gain or loss',
    'version': '18.0.1.0.0',
    'category': 'Accounting/Accounting',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['account'],
    'data': [
        'security/ir.model.access.csv',
        'data/data.xml',
        'views/asset_views.xml',
    ],
    'installable': True,
}
