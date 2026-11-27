"""Write a values-only, macro-free XLSX from export presentation tables."""
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from math import ceil

import xlsxwriter

from .investment_projection import CASHFLOW, INPUTS, LINES, MONEY, SECTIONS, label, safe_text

NAVY = '#172B49'
BLUE = '#284C73'
MUTED = '#485B70'
LIGHT = '#EEF3F8'
MIME_LINK_LABEL = '원문 위치 열기'


class WorkbookError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _formats(book):
    common = dict(font_name='맑은 고딕', font_size=10, font_color=NAVY, valign='vcenter',
                  bottom=1, bottom_color='#DDE5EF')
    fmt = {
        'title': book.add_format(dict(common, bg_color=NAVY, font_color='#FFFFFF', font_size=21, bold=True)),
        'subtitle': book.add_format(dict(common, bg_color=LIGHT, font_color=MUTED, font_size=11)),
        'section': book.add_format(dict(common, bg_color=BLUE, font_color='#FFFFFF', bold=True, font_size=11)),
        'header': book.add_format(dict(common, bg_color=LIGHT, bold=True, text_wrap=True)),
    }
    for shade in ('white', 'stripe'):
        bg = '#FFFFFF' if shade == 'white' else '#F7F9FC'
        base = dict(common, bg_color=bg)
        for key, settings in {
            'text': {'text_wrap': True}, 'number': {'num_format': '#,##0.##########;[Red]-#,##0.##########;0'},
            'integer': {'num_format': '#,##0;[Red]-#,##0;0'},
            'summary': {'num_format': '#,##0.00;[Red]-#,##0.00;0.00'},
            'percent': {'num_format': '0.00####%'}, 'date': {'num_format': 'yyyy-mm-dd'},
            'month': {'num_format': 'yyyy-mm'},
            'link': {'font_color': '#245889', 'underline': 1, 'text_wrap': True},
        }.items():
            fmt[key, shade] = book.add_format(dict(base, **settings))
    return fmt


def _number(value):
    value = Decimal(value)
    if not value.is_finite() or len(value.normalize().as_tuple().digits) > 15:
        raise WorkbookError('export_excel_precision_limit')
    try:
        cast = float(value)
    except OverflowError:
        raise WorkbookError('export_excel_precision_limit') from None
    if Decimal(format(cast, '.15g')) != value:
        raise WorkbookError('export_excel_precision_limit')
    return int(value) if value == value.to_integral_value() else cast


def _put(sheet, r, c, value, formats, stripe, spec, row):
    unit_col = spec.get('unit')
    unit = row[unit_col] if unit_col is not None else None
    if value is None or value == '':
        sheet.write_blank(r, c, None, formats['text', stripe])
    elif type(value) in (int, Decimal):
        if c in spec.get('percent', []) or unit == '%':
            kind = 'percent'
        elif unit == '억원':
            kind = 'summary'
        else:
            kind = 'integer' if type(value) is int else 'number'
        sheet.write_number(r, c, _number(value), formats[kind, stripe])
    elif isinstance(value, date):
        monthly = c in spec.get('month', []) or unit == '월' or row[0] in spec.get('month_rows', [])
        kind = 'month' if monthly else 'date'
        sheet.write_datetime(r, c, value, formats[kind, stripe])
    elif isinstance(value, str):
        # Explicitly author a shared string even when it starts with =, +, -, @ or resembles a URL.
        sheet.write_string(r, c, value, formats['text', stripe])
    else:
        raise WorkbookError('export_projection_invalid')


def _length(value):
    return sum(2 if ord(char) > 127 else 1 for char in value)


def _metadata(manifest):
    ref = manifest['target']
    binding = ref['binding']
    versions = [
        ('내보내기 식별값', manifest['export_id'], '이번 파일 생성 작업'),
        ('출력 계약 판본', manifest['contract_version'], '요청과 다운로드 계약'),
        ('서식 판본', manifest['template_version'], '투자검토 서식'),
        ('출력 화면', '금융 분석' if manifest['scope'] == 'finance' else '판단과 근거', '사용자가 요청한 화면'),
        ('계산 스냅샷', label(manifest['snapshot_kind']), '계산 결과 선택 기준'),
        ('검토 세션', ref['session_id'], '버전 검증용 식별값'),
        ('이벤트 판본', ref['event_version'], '세션 이벤트 순서'),
        ('입력 개정 번호', ref['revision'], '입력 개정 판본'),
        ('계산 요청 순번', ref['request_sequence'], 'Run 식별 순번'),
        ('계산 식별값', manifest['run_id'], '검토 세션과 원본 계산 판본의 결합 식별값'),
        ('사업지 식별값', ref['site_id'], '선택한 자료상의 사업지 식별값'),
        ('사업지 판본', ref['site_version'], '선택 자료 내 사업지 판본'),
        ('개발안 식별값', binding['plan_id'], '계산에 사용된 개발안'),
        ('개발안 판본', binding['plan_version'], '계산에 사용된 개발안 판본'),
        ('물량 분석 사업지', binding['site_id'], '물량 모델에 적용한 사업지 식별값'),
        ('가정 시나리오 식별값', binding['scenario_id'], '계산에 사용된 가정 시나리오'),
        ('가정 시나리오 판본', binding['scenario_version'], '계산에 사용된 가정 시나리오 판본'),
        ('자료 목록 판본', ref['catalog_version'], '선택한 사업지 자료 목록'),
        ('개발안 원천 판본', binding['source_version'], '물량 모형에 사용한 원천'),
        ('자료 스냅샷', ref['source_snapshot'], '계산과 연결된 자료 스냅샷'),
        ('금융 모형 판본', binding['model_version'], '월별 금융 모형'),
        ('금융 계약 판본', binding['contract_version'], '금융 계산 입출력 계약'),
        ('물량 모형 판본', binding['quantity_model_version'], '개발안 물량 모형'),
        ('분석 기준일', date.fromisoformat(manifest['analysis_reference_date']), '개발안 분석 기준일'),
        ('보고서 생성 시각 (UTC)', datetime.fromisoformat(manifest['generated_at']).replace(tzinfo=None),
         '보고서 생성 시각이며 원천 자료 조회 시각과는 별개입니다.'),
    ]
    comparison = manifest['comparison']
    if comparison:
        a = comparison['baseline']
        versions.extend([
            ('대안 비교 식별값', comparison['pair_id'], '호환 판본의 비교 식별값'),
            ('기준 A 계산 요청 순번', a['request_sequence'], '기준 시나리오의 계산'),
            ('기준 A 입력 해시', a['binding']['input_hash'], '기준 A의 원본 계산 입력'),
            ('기준 A 개정 판본', a['revision'], '기준 A 입력 개정 번호'),
            ('기준 A 개발안·시나리오 판본', f"{a['binding']['plan_version']} / {a['binding']['scenario_version']}", '기준 A의 입력 판본'),
        ])
    hashes = [
        ('input_hash', '원본 계산 입력', binding['contract_version'], binding['input_hash']),
        ('quantity_hash', '원본 물량 입력', binding['quantity_model_version'], binding['quantity_hash']),
        ('scenario_hash', '원본 시나리오 입력', binding['contract_version'], binding['scenario_hash']),
        ('snapshot_hash', '동결한 출력 데이터와 설정', manifest['contract_version'], manifest['snapshot_hash']),
    ]
    hashes.extend((key, name, binding['contract_version'], binding['input_hash'])
                  for key, name in {**CASHFLOW, **MONEY, **LINES, **INPUTS}.items())
    return [
        dict(title='보고서 식별 및 판본', headers=['항목', '식별값', '설명'], rows=[
            (name, safe_text(value) if isinstance(value, str) else value, note)
            for name, value, note in versions], formats={}),
        dict(title='기술 추적', headers=['내부 필드 ID', '표시명', '원천 계약', '관련 해시'], rows=hashes, formats={}),
    ]


WIDTHS = {
    'summary': [42, 48, 27, 18, 46],
    'assumptions': [33, 36, 21, 20, 23, 20, 32, 24, 20, 18],
    'economics': [28, 34, 24, 24, 19, 20, 15, 27, 32],
    'cashflow': [19] + [21] * 18,
    'debt': [31, 22, 22, 26, 24, 20, 22, 24, 22, 35],
    'comparison': [39, 28, 23, 23, 20, 25, 38],
    'risk': [42, 24, 38, 38, 48],
    'sources': [30, 48, 40, 67, 21, 16, 16, 28, 31, 22, 25],
}
PRIMARY = {'assumptions': 1, 'economics': 1, 'cashflow': 1, 'debt': 2, 'comparison': 1, 'risk': 0, 'sources': 0}


def _write_tables(sheet, key, tables, fmt, cancel):
    widths = WIDTHS[key]
    for c, width in enumerate(widths):
        sheet.set_column(c, c, width)
    end = len(widths) - 1
    sheet.merge_range(0, 0, 0, end, '투자 검토 보고서' if key == 'summary' else SECTIONS[key], fmt['title'])
    sheet.set_row(0, 39)
    sheet.set_tab_color(NAVY if key == 'summary' else BLUE)
    sheet.hide_gridlines(2)
    sheet.set_landscape()
    sheet.set_paper(9)
    sheet.fit_to_pages(2 if key == 'cashflow' else 1, 0)
    sheet.set_margins(0.3, 0.3, 0.45, 0.45)
    sheet.set_footer('&L투자 검토 보고서&R&P / &N')
    sheet.set_zoom(85 if key == 'cashflow' else 90)
    r = 3
    chart_rows = None
    primary = PRIMARY.get(key)
    for index, table in enumerate(tables):
        if cancel.is_set():
            raise WorkbookError('export_cancelled')
        headers, rows, spec = (table[x] for x in ('headers', 'rows', 'formats'))
        last = len(headers) - 1
        sheet.set_row(r, 24)
        # Merge only section bands. One-column tables use a single cell.
        if last:
            sheet.merge_range(r, 0, r, last, table['title'], fmt['section'])
        else:
            sheet.write_string(r, 0, table['title'], fmt['section'])
        r += 1
        sheet.set_row(r, 30)
        for c, name in enumerate(headers):
            sheet.write_string(r, c, name, fmt['header'])
        header = r
        r += 1
        if rows and (index == primary or (primary is None and key != 'summary')):
            sheet.freeze_panes(r, 1)
            if key != 'sources':
                sheet.repeat_rows(header)
            sheet.autofilter(header, 0, r + len(rows) - 1, last)
        elif key != 'summary' and len(rows) > 15:
            sheet.add_table(header, 0, r + len(rows) - 1, last, {
                'style': None,
                'columns': [{'header': name, 'header_format': fmt['header']} for name in headers],
            })
        if key == 'cashflow' and index == 1:
            chart_rows = (r, r + len(rows) - 1)
        for n, row in enumerate(rows):
            if n % 128 == 0 and cancel.is_set():
                raise WorkbookError('export_cancelled')
            stripe = 'white' if n % 2 == 0 else 'stripe'
            line_count = max((sum(max(1, ceil(_length(line) / max(1, widths[c] - 4)))
                                  for line in value.split('\n'))
                              for c, value in enumerate(row) if isinstance(value, str)), default=1)
            sheet.set_row(r, min(390, max(20, line_count * 15 + 5)))
            for c, value in enumerate(row):
                if key == 'sources' and index == 0 and c == 9 and value:
                    sheet.write_url(r, c, value, fmt['link', stripe], MIME_LINK_LABEL)
                else:
                    _put(sheet, r, c, value, fmt, stripe, spec, row)
            r += 1
        r += 2
    return r, end, chart_rows


def render(snapshot, manifest, cancel):
    out = BytesIO()
    with xlsxwriter.Workbook(out, {'in_memory': True, 'strings_to_urls': False,
                                   'strings_to_formulas': False, 'strings_to_numbers': False}) as book:
        generated = datetime.fromisoformat(manifest['generated_at']).replace(tzinfo=None)
        book.set_properties({'title': '투자 검토 보고서', 'created': generated})
        fmt = _formats(book)
        sheet_bounds = {}
        for key, tables in snapshot['sheets'].items():
            sheet = book.add_worksheet(SECTIONS[key])
            if key == 'sources':
                tables = [tables[0], *_metadata(manifest), *tables[1:]]
            if key == 'summary':
                sheet.merge_range(1, 0, 1, 4, f'보고서 생성일 {generated:%Y-%m-%d} (UTC)  ·  가정 범위 내 분석', fmt['subtitle'])
                sheet.set_row(1, 24)
            sheet_bounds[key] = sheet, _write_tables(sheet, key, tables, fmt, cancel)
        for key, (sheet, (last, end, _)) in sheet_bounds.items():
            if key == 'summary' and 'cashflow' in sheet_bounds:
                start, stop = sheet_bounds['cashflow'][1][2]
                for i, (column, title, color) in enumerate((
                        (14, '월말 현금잔액', '#244B7A'), (17, '월말 차입잔액', '#557D78'))):
                    chart = book.add_chart({'type': 'line'})
                    chart.add_series({'name': title, 'categories': [SECTIONS['cashflow'], start, 0, stop, 0],
                                      'values': [SECTIONS['cashflow'], start, column, stop, column],
                                      'line': {'color': color, 'width': 2.0}})
                    chart.set_title({'name': title})
                    chart.set_x_axis({'date_axis': True, 'num_format': 'yy-mm'})
                    chart.set_y_axis({'name': '원', 'num_format': '#,##0;[Red]-#,##0;0'})
                    chart.set_legend({'none': True})
                    chart.show_blanks_as('gap')
                    chart.set_size({'width': 680, 'height': 280})
                    sheet.insert_chart(last + i * 18, 0, chart)
                sheet.set_h_pagebreaks([last])
                last += 36
            sheet.print_area(0, 0, last, end)
    return out.getvalue()
