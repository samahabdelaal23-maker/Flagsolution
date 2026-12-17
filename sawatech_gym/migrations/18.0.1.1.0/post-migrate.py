from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['gym.trainer'].with_context(active_test=False).search([])._ensure_employee()
