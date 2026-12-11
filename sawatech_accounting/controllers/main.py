import io
import json

import xlsxwriter

from odoo import http
from odoo.http import content_disposition, request


class SawaReportExport(http.Controller):

    @http.route('/sawatech_accounting/xlsx', type='http', auth='user')
    def sawa_report_xlsx(self, kind='bs', options='{}', **kw):
        options = json.loads(options or '{}')
        data = request.env['sawa.financial.report'].sawa_full_lines(kind, options)
        out = io.BytesIO()
        wb = xlsxwriter.Workbook(out, {'in_memory': True})
        ws = wb.add_worksheet(data['title'][:31])
        f_title = wb.add_format({'bold': True, 'font_size': 14})
        f_head = wb.add_format({'bold': True, 'bottom': 1, 'align': 'right'})
        f_head_l = wb.add_format({'bold': True, 'bottom': 1})
        f_header = wb.add_format({'bold': True, 'bg_color': '#DDDDE1'})
        f_bold = wb.add_format({'bold': True})
        f_num = wb.add_format({'num_format': '#,##0.000'})
        f_num_b = wb.add_format({'num_format': '#,##0.000', 'bold': True, 'top': 1})
        f_pct = wb.add_format({'num_format': '0.0"%"'})
        ws.write(0, 0, data['title'], f_title)
        ws.write(1, 0, '%s · %s' % (data['company'], data['period_label']))
        ws.write(3, 0, '', f_head_l)
        for c, col in enumerate(data['columns'], start=1):
            ws.write(3, c, col['label'], f_head_l if col.get('text') else f_head)
        row = 4
        for line in data['lines']:
            kind_l = line.get('kind')
            indent = '    ' * (line.get('level') or 0)
            fmt_name = f_header if kind_l == 'header' else f_bold if kind_l in ('section', 'total', 'grand') else None
            ws.write(row, 0, indent + (line.get('name') or ''), fmt_name)
            for c, val in enumerate(line.get('values') or [], start=1):
                if 'raw' in val and val.get('text') not in ('', None):
                    if val.get('pct'):
                        ws.write_number(row, c, val['raw'] or 0, f_pct)
                    else:
                        ws.write_number(row, c, val['raw'] or 0,
                                        f_num_b if kind_l in ('total', 'grand') else f_num)
                elif val.get('text'):
                    ws.write(row, c, val['text'])
                elif kind_l == 'header':
                    ws.write(row, c, '', f_header)
            row += 1
        ws.set_column(0, 0, 55)
        ws.set_column(1, len(data['columns']), 18)
        wb.close()
        name = '%s.xlsx' % data['title']
        return request.make_response(out.getvalue(), headers=[
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Disposition', content_disposition(name)),
        ])
