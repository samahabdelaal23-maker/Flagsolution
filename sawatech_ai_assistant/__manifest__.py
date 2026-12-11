{
    'name': 'SawaTech Assistant',
    'summary': 'In-app AI help chat: tells users where to find things and how features work',
    'version': '18.0.1.1.1',
    'category': 'Productivity',
    'author': 'SawaTech',
    'license': 'LGPL-3',
    'depends': ['web', 'base_setup'],
    'external_dependencies': {'python': ['requests']},
    'data': [
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sawatech_ai_assistant/static/src/chat/sawa_ai_chat.js',
            'sawatech_ai_assistant/static/src/chat/sawa_ai_chat.xml',
            'sawatech_ai_assistant/static/src/chat/sawa_ai_chat.scss',
        ],
    },
    'installable': True,
}
