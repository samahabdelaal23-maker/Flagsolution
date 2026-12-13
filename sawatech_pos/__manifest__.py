{
    'name': 'SawaTech POS Look',
    'summary': 'Clean SawaTech styling for the Point of Sale: big category tiles, soft product cards',
    'version': '18.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['point_of_sale', 'sawatech_theme'],
    'assets': {
        'point_of_sale._assets_pos': [
            'sawatech_pos/static/src/scss/pos.scss',
        ],
    },
    'installable': True,
}
