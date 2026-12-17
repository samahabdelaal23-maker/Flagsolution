# Product records are noupdate: give the laundry card its demo videos, poster and new feature line.
from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    product = env.ref('sawatech_site.product_laundry', raise_if_not_found=False)
    if not product:
        return
    vals = {
        'video_en_url': '/sawatech_site/static/files/videos/laundry_en.mp4',
        'video_ar_url': '/sawatech_site/static/files/videos/laundry_ar.mp4',
        'poster_url': '/sawatech_site/static/img/products/laundry_poster.jpg',
    }
    if 'Picture counter' not in (product.features_en or ''):
        vals['features_en'] = 'Picture counter screen\n' + (product.features_en or '')
        vals['features_ar'] = 'شاشة كاشير بالصور\n' + (product.features_ar or '')
    product.write(vals)
