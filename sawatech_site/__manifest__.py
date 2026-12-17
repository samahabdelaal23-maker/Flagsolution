{
    'name': 'SawaTech Site',
    'summary': 'SawaTech portfolio website: services, ready-made systems with video and PDF guides, contact form',
    'version': '18.0.1.3.0',
    'category': 'Website',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['website', 'crm'],
    'data': [
        'security/ir.model.access.csv',
        'data/products.xml',
        'views/templates.xml',
        'views/backend_views.xml',
        'data/pages.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'sawatech_site/static/src/scss/site.scss',
            'sawatech_site/static/src/js/site.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
}
