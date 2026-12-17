{
    'name': 'SawaTech DB Filter by Header',
    'summary': 'Lets the web proxy pick the database per host name (X-Odoo-Dbfilter header), and /sw/<db>/<path> links that open a public page of one database. Server-wide module.',
    'version': '18.0.1.1.0',
    'category': 'Technical',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['base'],
    'post_load': 'post_load',
    'installable': True,
}
