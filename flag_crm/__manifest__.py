{
    'name': 'Flag CRM',
    'summary': 'The Flag Solutions look for the CRM: pipeline board, opportunity page, lists and the win celebration',
    'version': '18.0.1.0.0',
    'category': 'Sales/CRM',
    'author': 'The Flag Solutions',
    'license': 'LGPL-3',
    'depends': ['crm'],
    'data': [
        'views/crm_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'flag_crm/static/src/crm.scss',
            'flag_crm/static/src/celebration.xml',
            'flag_crm/static/src/celebration.scss',
        ],
    },
    'installable': True,
}
