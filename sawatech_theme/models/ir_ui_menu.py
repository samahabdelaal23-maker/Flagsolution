import base64
import functools
from xml.sax.saxutils import escape

from odoo import models
from odoo.tools.misc import file_open

# Root menu xmlid -> icon file (static/src/img/apps/<name>.svg)
ICON_BY_XMLID = {
    'base.menu_administration': 'settings',
    'base.menu_management': 'apps',
}

# Module of the root menu -> icon file
ICON_BY_MODULE = {
    'account': 'accounting',
    'account_accountant': 'accounting',
    'om_account_accountant': 'accounting',
    'sale': 'sale',
    'sale_management': 'sale',
    'purchase': 'purchase',
    'stock': 'inventory',
    'contacts': 'contacts',
    'hr': 'employees',
    'hr_attendance': 'attendance',
    'hr_holidays': 'timeoff',
    'hr_expense': 'expense',
    'hr_payroll': 'payroll',
    'om_hr_payroll': 'payroll',
    'hr_recruitment': 'recruitment',
    'project': 'project',
    'hr_timesheet': 'timesheet',
    'calendar': 'calendar',
    'mail': 'discuss',
    'crm': 'crm',
    'point_of_sale': 'pos',
    'mrp': 'manufacturing',
    'website': 'website',
    'spreadsheet_dashboard': 'dashboards',
    'fleet': 'fleet',
    'maintenance': 'maintenance',
    'repair': 'maintenance',
    'survey': 'survey',
    'project_todo': 'todo',
    'note': 'todo',
    'mass_mailing': 'email',
    'im_livechat': 'livechat',
    'lunch': 'lunch',
    'event': 'event',
    'utm': 'link',
    'link_tracker': 'link',
    'website_slides': 'elearning',
    'knowledge': 'knowledge',
    'sawatech_car_rental': 'car_rental',
    'sawatech_gym': 'gym',
    'sawatech_flower': 'flower',
    'sawatech_laundry': 'laundry',
    'sawatech_clothing': 'clothing',
    'sawatech_accessories': 'accessories',
    'sawatech_beauty': 'beauty',
    'sawatech_pharmacy': 'pharmacy',
    'sawatech_realestate': 'realestate',
    'sawatech_autoparts': 'autoparts',
}

FALLBACK_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">'
    '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#2A7DD1"/><stop offset="1" stop-color="#0E3F80"/></linearGradient>'
    '<linearGradient id="gd" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#A6ECF8"/><stop offset="1" stop-color="#12C6EE"/></linearGradient></defs>'
    '<rect width="128" height="128" rx="28" fill="url(#bg)"/>'
    '<text x="64" y="84" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" '
    'font-size="54" font-weight="700" fill="url(#gd)">%s</text></svg>'
)


@functools.lru_cache(maxsize=None)
def _icon_data(name):
    with file_open('sawatech_theme/static/src/img/apps/%s.svg' % name, 'rb') as f:
        return 'data:image/svg+xml;base64,' + base64.b64encode(f.read()).decode()


@functools.lru_cache(maxsize=256)
def _letter_icon(app_name):
    letter = escape((app_name or '?').strip()[:1].upper() or '?')
    svg = FALLBACK_SVG % letter
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode()).decode()


# Bump this when the icon set changes: it changes the menus hash, so browsers
# download the menus again instead of showing old cached icons.
ICONS_VERSION = '6'


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    def load_menus(self, debug):
        menus = dict(super().load_menus(debug))
        if menus.get('root'):
            menus['root'] = dict(menus['root'], sawa_icons=ICONS_VERSION)
        return menus

    def load_web_menus(self, debug):
        """Replace every app icon with SawaTech icon set."""
        menus = super().load_web_menus(debug)
        root = menus.get('root') or {}
        for menu_id in root.get('children', []):
            menu = menus.get(menu_id)
            if not menu:
                continue
            xmlid = menu.get('xmlid') or ''
            key = ICON_BY_XMLID.get(xmlid) or ICON_BY_MODULE.get(xmlid.split('.')[0])
            web_icon = menu.get('webIcon') or ''
            if not key and ',' in web_icon:
                key = ICON_BY_MODULE.get(web_icon.split(',')[0])
            try:
                data = _icon_data(key) if key else _letter_icon(menu.get('name'))
            except OSError:
                data = _letter_icon(menu.get('name'))
            menu['webIconData'] = data
            menu['webIconDataMimetype'] = 'image/svg+xml'
        return menus
