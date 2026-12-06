{
    'name': 'Flag Assistant',
    'summary': 'In-app AI help chat: tells users where to find things and how features work',
    'version': '18.0.1.1.0',
    'category': 'Productivity',
    'author': 'The Flag Solutions',
    'license': 'LGPL-3',
    'depends': ['web', 'base_setup'],
    'external_dependencies': {'python': ['requests']},
    'data': [
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'flag_ai_assistant/static/src/chat/flag_ai_chat.js',
            'flag_ai_assistant/static/src/chat/flag_ai_chat.xml',
            'flag_ai_assistant/static/src/chat/flag_ai_chat.scss',
        ],
    },
    'installable': True,
}
