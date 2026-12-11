{
    'name': 'SawaTech CRM',
    'summary': 'SawaTech look for the CRM: pipeline board, opportunity page, lists and the win celebration',
    'version': '18.0.1.0.2',
    'category': 'Sales/CRM',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['crm'],
    'data': [
        'views/crm_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sawatech_crm/static/src/crm.scss',
            'sawatech_crm/static/src/celebration.xml',
            'sawatech_crm/static/src/celebration.scss',
        ],
    },
    'installable': True,
}
