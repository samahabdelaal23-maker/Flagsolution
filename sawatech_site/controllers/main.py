from odoo import http
from odoo.http import request


class SawaTechSite(http.Controller):

    @http.route('/sawatech/contact', type='http', auth='public', website=True, methods=['POST'], sitemap=False)
    def contact(self, **post):
        if post.get('website_url'):  # hidden trap field: bots fill it, people never see it
            return request.redirect('/?sent=1#contact')
        name = (post.get('name') or '').strip()[:120]
        if not name or not (post.get('email') or post.get('phone')):
            return request.redirect('/?sent=0#contact')
        product = request.env['sawatech.site.product'].sudo().browse(int(post.get('product_id') or 0)).exists()
        request.env['sawatech.site.inquiry'].sudo().create({
            'name': name,
            'company': (post.get('company') or '')[:120],
            'email': (post.get('email') or '')[:120],
            'phone': (post.get('phone') or '')[:40],
            'product_id': product.id,
            'message': (post.get('message') or '')[:4000],
            'language': 'ar' if post.get('lang') == 'ar' else 'en',
        })
        return request.redirect('/?sent=1#contact')
