from werkzeug.exceptions import NotFound

from odoo import fields, http
from odoo.http import request

from ..models.job import JOURNEY, STATE_AR, STATES


class CarServiceTracking(http.Controller):

    def _job(self, token):
        job = request.env['carservice.job'].sudo().search([('access_token', '=', token or '')], limit=1) \
            if token and len(token) >= 16 else None
        if not job:
            raise NotFound()
        return job

    @http.route('/car-status/<string:token>', type='http', auth='public', sitemap=False)
    def car_status(self, token, lang=None, **kw):
        job = self._job(token)
        ar = (lang or job.partner_id.lang or 'ar').startswith('ar')
        names = STATE_AR if ar else dict(STATES)
        logs = {}
        for log in job.stage_log_ids:
            logs[log.state] = log.date
        tz = job.with_context(tz=job.advisor_id.tz or 'Asia/Muscat')
        fmt = lambda d: d and fields.Datetime.context_timestamp(tz, d).strftime('%d/%m/%Y %H:%M') or ''
        journey = JOURNEY if job.state != 'waiting_parts' else \
            JOURNEY[:4] + ['waiting_parts'] + JOURNEY[4:]
        if job.state == 'cancel':
            journey = [s for s in JOURNEY if s in logs] + ['cancel']
        current = journey.index(job.state) if job.state in journey else 0
        steps = [{'key': s, 'name': names[s], 'date': fmt(logs.get(s)),
                  'status': 'done' if i < current else ('current' if i == current else 'todo')}
                 for i, s in enumerate(journey)]
        return request.render('sawatech_car_service.tracking_page', {
            'job': job, 'ar': ar, 'steps': steps, 'state_name': names[job.state],
            'promised': fmt(job.date_promised), 'company': job.company_id,
            'approved': request.params.get('approved'), 'token': token,
        })

    @http.route('/car-status/<string:token>/approve', type='http', auth='public', methods=['POST'], sitemap=False)
    def car_status_approve(self, token, **kw):
        job = self._job(token)
        if job.state == 'quotation':
            job._approve('link')
        return request.redirect('/car-status/%s?approved=1' % token, local=True)
