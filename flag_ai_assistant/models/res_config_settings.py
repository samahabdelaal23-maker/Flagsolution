from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    flag_ai_provider = fields.Selection(
        [('anthropic', 'Claude (Anthropic)'), ('gemini', 'Gemini (Google)'), ('openai', 'OpenAI')],
        string='AI provider', default='anthropic',
        config_parameter='flag_ai.provider')
    flag_ai_api_key = fields.Char(string='API key', config_parameter='flag_ai.api_key')
    flag_ai_model = fields.Char(
        string='Model', config_parameter='flag_ai.model',
        help='Leave empty to use the default model of the provider.')
