"""P34 export acceptance against actual XLSX bytes and independent oracles."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import runpy
from threading import Event
from uuid import uuid4
from zipfile import ZipFile

from openpyxl import load_workbook
import pytest

from services.review_ui.investment_export import (
    InvestmentExports, LIMITATIONS, MIME_TYPE, SECTIONS, VERSION, reference,
)
from services.review_ui.investment_projection import CASHFLOW, STATUS, _evidence, project
from services.review_ui.investment_xlsx import WorkbookError, _number, render
from services.x1_consumer.comparison import compare
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.finance_input import convert_legacy_request, fixture_scope
from services.x1_consumer.sessions import SessionError, SessionStore
from tests.rv3_oracle import ledger

ROOT = Path(__file__).resolve().parents[1]
P33 = ROOT / 'experiments/p33-integrated'


def sindang_pipeline(price=1_600_000_000):
    fixture = runpy.run_path(str(P33 / 'scenarios.py'))['sindang'](price)
    oracle_rows = runpy.run_path(str(P33 / 'reference.py'))['reference']('sindang', 'sale_price_krw', price)['rows']
    request = convert_legacy_request(fixture['request'])
    request['finance']['loan']['interest_mode'] = 'explicit_schedule'
    for row, ref_row in zip(request['finance']['schedule'], oracle_rows):
        row['interest_paid'] = dict(
            value=int(ref_row['interest_paid']), status='assumed', unit='KRW',
            as_of=request['finance']['opening_balance_date'], note='Explicit scenario interest from reference.')
    request['p33_construction_total'] = fixture['construction_total']
    request['semantic_scope'] = fixture_scope(request)
    pipeline = build_pipeline('synthetic', calculate=False)
    pipeline.mapping['plan_site_id'] = request['plan']['site_id']
    pipeline.request = deepcopy(request)
    pipeline.attach_screening(pipeline.revision, pipeline.screening_input, pipeline.rule_id,
                              pipeline.screening_mapping | {'plan_site_id': request['plan']['site_id'],
                                                            'plan_version': request['plan']['version']})
    assert pipeline.accept(pipeline.execute(pipeline.begin(), pipeline.screening_service))
    return pipeline


def make_request(envelope, scope='finance', **settings):
    return dict(contract_version=VERSION, operation_id=uuid4().hex, scope=scope, format='xlsx', snapshot_kind='current',
                target=ref(envelope), sections=list(SECTIONS), comparison=None, decision=None) | settings


def ref(envelope):
    return reference(envelope['session_id'], envelope['event_version'], envelope['view'])


def workbook(service, request):
    session_id = request['target']['session_id']
    manifest = service.generate(session_id, request)
    delivered, data = service.download(session_id, {key: manifest[key] for key in ('operation_id', 'export_id')})
    assert manifest == delivered
    assert sha256(data).hexdigest() == manifest['sha256']
    assert len(data) == manifest['size']
    assert manifest['mime_type'] == MIME_TYPE
    book = load_workbook(BytesIO(data))
    return manifest, data, book


def rows_after(sheet, title, count):
    for idx, row in enumerate(sheet.values):
        if row[0] == title:
            rows = sheet.iter_rows(min_row=idx + 3, max_row=idx + count + 2, values_only=True)
            return list(rows)
    raise AssertionError(title)


def assert_no_active_content(book, data):
    assert all(cell.data_type != 'f' for sheet in book for row in sheet for cell in row)
    with ZipFile(BytesIO(data)) as archive:
        assert archive.testzip() is None
        assert not any('externalLink' in name or 'vbaProject' in name for name in archive.namelist())


def test_gocheok_r5_blocked_dependency_and_explicit_workbook():
    store = SessionStore(build_pipeline)
    snapshot = store.create('r5_gocheok_hybrid')
    assert snapshot['view']['result']['status'] == 'blocked_missing_inputs'
    assert snapshot['view']['result']['reason'] == 'financing_cost_requires_debt_schedule'
    manifest_r5, data_r5, book_r5 = workbook(InvestmentExports(store), make_request(snapshot))
    assert book_r5.sheetnames == list(SECTIONS.values())
    assert '차입 및 상환' not in book_r5.sheetnames
    assert_no_active_content(book_r5, data_r5)
    assert not book_r5['심사 요약']._charts
    summary_r5 = list(book_r5['심사 요약'].values)
    assert next(r for r in summary_r5 if r[0] == '일반분양 수입(R)')[1] == pytest.approx(584_993_500_000 / 100_000_000)
    assert next(r for r in summary_r5 if r[0] == '금융비용(F)')[1] is None
    assert next(r for r in summary_r5 if r[0] == '금융비용(F)')[3] == '산정 불가'
    assert next(r for r in summary_r5 if r[0] == '금융 전 최대 누적 부족액')[1] is not None
    assert next(r for r in summary_r5 if r[0] == '최대 월말 자금 부족액')[1] is None
    assert next(r for r in summary_r5 if r[0] == '모형상 월말 자금 부족 여부')[1] == '미확인'
    assumptions_r5 = list(book_r5['분석 가정'].values)
    assert next(r for r in assumptions_r5 if r[1] == '연 대출 금리')[0] == '참고 정보 (계산 미반영)'
    assert next(r for r in assumptions_r5 if r[1] == '연 대출 금리')[4] == '참고'
    assert manifest_r5['rights']['permitted_rows'] >= 0

    explicit = store.create()
    manifest_ex, data_ex, book_ex = workbook(InvestmentExports(store), make_request(explicit))
    assert book_ex.sheetnames == list(SECTIONS.values())
    assert '차입 및 상환' not in book_ex.sheetnames
    assert manifest_ex['target']['binding']['input_hash'] == explicit['view']['result']['binding']['input_hash']
    assert_no_active_content(book_ex, data_ex)
    flow = book_ex['월별 현금흐름']
    exported = rows_after(flow, '전체 월별 현금흐름 (원)', 3)
    keys = list(CASHFLOW)[1:-1]
    for index, (row, period) in enumerate(zip(exported, explicit['view']['result']['periods'], strict=True)):
        assert isinstance(row[0], datetime)
        assert row[0].strftime('%Y-%m') == period['month']
        assert row[1:len(CASHFLOW) - 1] == tuple(period[key] for key in keys)
        assert row[len(CASHFLOW) - 1] == period['cash_deficit']
    summary = list(book_ex['심사 요약'].values)
    assert next(r for r in summary if r[0] == '일반분양 수입(R)')[1] is not None
    assert next(r for r in summary if r[0] == '금융비용 후 부분 수지(R−C−F)')[1] == 412 / 100_000_000
    assert len(book_ex['심사 요약']._charts) == 1
    assert flow.auto_filter.ref and flow.freeze_panes.startswith('B')
    assert flow.print_area and flow.print_title_rows
    totals = rows_after(flow, '기간 요약 · 흐름 합계 / 첫 월초·마지막 월말 / 최대 부족액 (원)', 1)[0]
    assert totals[1] == explicit['view']['result']['periods'][0]['opening_cash']
    assert totals[list(CASHFLOW).index('closing_cash')] == explicit['view']['result']['closing_cash']
    assert totals[list(CASHFLOW).index('cash_deficit')] == explicit['view']['result']['maximum_cash_deficit']
    assert manifest_ex['rights']['permitted_rows'] == 0
    assert all(manifest_ex['sha256'] not in row for ws in book_ex for row in ws.values)


@pytest.mark.parametrize('unresolved_construction_scope', [False, True])
def test_partial_export_handles_missing_finance_schedule_and_weights(tmp_path, unresolved_construction_scope):
    from services.x1_consumer.pipeline import Pipeline

    def partial_pipeline():
        p = build_pipeline(calculate=False)
        p.request['finance']['schedule'] = None
        p.request['finance']['opening_cash'] = None
        p.request['scenario']['receipt_weights'] = None
        p.request['scenario']['payment_weights'] = None
        if unresolved_construction_scope:
            p.request['semantic_scope']['cost_finance'].pop('construction')
        p.accept(Pipeline.execute(p.begin(), p.screening_service))
        return p

    store = SessionStore(build_pipeline)
    partial = store.create(build=partial_pipeline)
    if unresolved_construction_scope:
        result = partial['view']['result']
        assert result['semantic_reason'] == 'finance_cost_scope_unresolved'
        assert not result.get('project_cash_flow')
        assert result['scoped_metrics']['revenue'] > 0
    manifest, data, book = workbook(InvestmentExports(store), make_request(partial))
    assert manifest['target']['binding']['input_hash'] == partial['view']['result']['binding']['input_hash']
    assert_no_active_content(book, data)
    summary = list(book['심사 요약'].values)
    assert next(r for r in summary if r[0] == '금융비용(F)')[1] is None
    assert next(r for r in summary if r[0] == '모형상 월말 자금 부족 여부')[1] == '미확인'
    # P8(#371): 부분 산정임을 명시하고, 미산정 지표마다 서버가 기록한 사유와 필요 입력을 함께 보인다(0 대체 없음).
    assert next(r for r in summary if r[0] == '산정 상태')[1].startswith('부분 산정 결과')
    unavailable = partial['view']['result']['unavailable_metrics']
    assert unavailable
    start = next(i for i, r in enumerate(summary) if r[0] == '미산정 지표와 필요 입력')
    listed = {r[0]: r for r in summary[start + 2:start + 2 + len(unavailable)]}
    assert len(listed) == len(unavailable) and all(r[1] == '산정 불가' and r[2] for r in listed.values())
    finance = next(r for r in summary if r[0] == '금융비용(F)')
    assert finance[3] == '산정 불가' and '월별 명시 이자·수수료 일정' in finance[4]
    revenue = next(r for r in summary if r[0] == '일반분양 수입(R)')
    assert revenue[1] == pytest.approx(partial['view']['result']['scoped_metrics']['revenue'] / 100_000_000)


def test_finance_cost_range_export_has_endpoints_without_monthly_financed_ledger():
    def build_range():
        pipeline = build_pipeline(calculate=False)
        low = dict(value=0, status='assumed', unit='KRW', as_of='2026-12-10', note='Illustrative financing range')
        pipeline.request['finance']['cost_assumption'] = dict(mode='range', lower=low, upper=dict(low, value=120))
        assert pipeline.accept(pipeline.execute(pipeline.begin(), pipeline.screening_service))
        return pipeline

    store = SessionStore(build_pipeline)
    session = store.create(build=build_range)
    result = session['view']['result']
    before = result['scoped_metrics']['scoped_margin_before_finance']
    _, data, book = workbook(InvestmentExports(store), make_request(session))
    summary = list(book['심사 요약'].values)
    assert next(row for row in summary if row[0] == '금융비용(F)')[1] is None
    assert next(row for row in summary if row[0] == '비용 하한')[1:3] == (0, before)
    assert next(row for row in summary if row[0] == '비용 상한')[1:3] == (120, before - 120)
    assert any('Illustrative financing range' in row for sheet in book for row in sheet.values)
    assert 'xl/charts/chart1.xml' not in ZipFile(BytesIO(data)).namelist()


def test_sindang_p33_total_and_comparison_oracle():
    oracle = runpy.run_path(str(P33 / 'reference.py'))['reference']
    store = SessionStore(build_pipeline)
    base = store.create(build=sindang_pipeline)
    alternative = store.create(build=lambda: sindang_pipeline(1_650_000_000))
    pair = compare(base['view'], alternative['view'])
    req = make_request(alternative, scope='decision_brief', comparison=dict(baseline=ref(base), pair_id=pair['pair_id']))
    manifest, _, book = workbook(InvestmentExports(store), req)
    assert manifest['comparison']['pair_id'] == pair['pair_id']
    expected_a, expected_b = oracle('sindang'), oracle('sindang', 'sale_price_krw', 1_650_000_000)
    monthly = rows_after(book['월별 현금흐름'], '전체 월별 현금흐름 (원)', 42)
    running = 20_000_000_000
    for i, (row, period) in enumerate(zip(monthly, alternative['view']['result']['periods'], strict=True)):
        assert row[1] == (20_000_000_000 if i == 0 else monthly[i - 1][list(CASHFLOW).index('closing_cash')])
        running = running + period['receipts'] - period['payments'] - period['interest_paid'] - period['fees_paid']
        assert row[list(CASHFLOW).index('closing_cash')] == running
    pricing = rows_after(book['분석 가정'], '직접공사비', 1)[0]
    assert pricing[:5] == ('직접공사비 총액(가정)', None, None, 616_808_000_000, STATUS['observed'])
    summaries = rows_after(book['대안 비교'], '기준 A / 대안 B 요약', 10)
    for row, key in zip(summaries, ['revenue', 'cost_before_finance', 'finance_cost', 'scoped_margin_before_finance',
                                    'scoped_margin_after_finance', 'additional_funding_required', 'remaining_funds',
                                    'closing_cash', 'maximum_cash_deficit'], strict=False):
        if key == 'revenue':
            assert row[1:4] == (672_000_000_000, 693_000_000_000, expected_b[key] - expected_a[key])
        elif key == 'cost_before_finance':
            assert row[1:4] == (616_808_000_000, 616_808_000_000, 0)
        elif key == 'finance_cost':
            assert row[1:4] == (expected_a[key], expected_b[key], expected_b[key] - expected_a[key])
    compared = rows_after(book['대안 비교'], '월별 대안 비교', 42 * 7)
    a_cash = expected_a['rows'][-1]['closing_cash']
    b_cash = expected_b['rows'][-1]['closing_cash']
    assert next(row for row in reversed(compared) if row[1] == '월말 현금잔액')[2:5] == (46_004_500_000, 67_004_500_000, b_cash - a_cash)
    assert rows_after(book['대안 비교'], '변경된 가정', 1)[0][1:3] == (1_600_000_000, 1_650_000_000)

    wrong = store.create()
    req = make_request(alternative, comparison=dict(baseline=ref(wrong), pair_id=pair['pair_id']))
    manifest, _, book = workbook(InvestmentExports(store), req)
    assert manifest['comparison'] is None
    assert manifest['sections']['comparison']['reason'] == 'different_site'
    assert rows_after(book['대안 비교'], '대안 비교 상태', 1)[0][:2] == ('비교 불가', '동일 사업지의 계산 결과가 필요합니다.')


def test_direct_assumed_selection_safety_and_optional_sections():
    store = SessionStore(build_pipeline)
    original = store.create()
    note = '=HYPERLINK("https://example.test","open")'
    formula = '=2+2'
    req = make_request(original, sections=['summary', 'assumptions', 'sources'],
                       decision=dict(value='hold', note=formula, target=ref(original)))
    manifest, data, book = workbook(InvestmentExports(store), req)
    assert book.sheetnames == ['심사 요약', '분석 가정', '출처 및 판본']
    assert not book['심사 요약']._charts
    assert next(row for row in book['심사 요약'].values if row[0] == '사업지')[1] == '사업지 미연결 · 가정 검토'
    assert rows_after(book['심사 요약'], '수동 검토 의견', 1)[0][:2] == ('보류', formula)
    assert_no_active_content(book, data)
    req = make_request(original, decision=dict(value='hold', note=note, target=ref(original)))
    _, data, book = workbook(InvestmentExports(store), req)
    assert rows_after(book['심사 요약'], '수동 검토 의견', 1)[0][1] == '보안 관련 문자열 생략'
    assert all('example.test' not in member.decode(errors='replace') for member in _xlsx_files(data))
    assert store.get(original['session_id']) == original
    assert manifest['sections']['cashflow'] == {'included': False, 'reason': 'not_selected'}
    assert _number(999_999_999_999_999) == 999_999_999_999_999
    assert _number(2_000_000_000_000_000) == 2_000_000_000_000_000
    with pytest.raises(WorkbookError, match='precision_limit'):
        _number(1_000_000_000_000_001)


def _xlsx_files(data):
    with ZipFile(BytesIO(data)) as z:
        return [z.read(name) for name in z.namelist()]


def test_projection_rights_and_secret_fields():
    store = SessionStore(build_pipeline)
    original = store.create('r5_gocheok_hybrid')
    view = deepcopy(original['view'])
    source = view['source']
    record = source['records'][0]
    item = record['fields']['site_name']['evidence']
    item.update(source_url='https://www.guro.go.kr/a?id=secret', document_locator='token very-private',
                source_id='secret provider', usage_rights='export_allowed')
    evidence = _evidence(source, record)
    assert next(row for row in evidence if row[2] == '후보 자료의 사업지 명칭')[8:10] == ('보안 관련 문자열 생략', None)
    item.update(source_url='https://www.guro.go.kr/notice/123', document_locator='본문 4쪽', source_id='구로구')
    evidence = _evidence(source, record)
    assert next(row for row in evidence if row[2] == '후보 자료의 사업지 명칭')[8:10] == ('본문 4쪽', 'https://www.guro.go.kr/notice/123')
    item['usage_rights'] = 'restricted'
    assert next(row for row in _evidence(source, record) if row[2] == '후보 자료의 사업지 명칭')[3:10] == (
        None, '미확인', None, None, None, None, None)
    with pytest.raises(SessionError, match='export_output_restricted'):
        project(view, make_request(original), None, None, 'comparison_unavailable', LIMITATIONS)


def test_p35_disclosure_is_opt_in_and_obeys_existing_output_rights():
    store = SessionStore(build_pipeline)
    original = store.create()
    marker = '가상기업심사기준-기밀표식'
    service = InvestmentExports(store)
    _, default_bytes, _ = workbook(service, make_request(original))
    assert marker.encode() not in b''.join(_xlsx_files(default_bytes))
    requested = make_request(original, decision=dict(value=None, note=marker, target=ref(original)))
    _, explicit_bytes, _ = workbook(service, requested)
    assert marker.encode() in b''.join(_xlsx_files(explicit_bytes))
    restricted = deepcopy(original['view'])
    restricted['result']['output_rights'] = 'restricted'
    with pytest.raises(SessionError, match='export_output_restricted'):
        project(restricted, requested, None, None, 'comparison_unavailable', LIMITATIONS)
    assert marker.encode() not in b''.join(_xlsx_files(default_bytes))


def test_p35_structured_snapshot_is_complete_beyond_note_limit_and_recomputed():
    store = SessionStore(build_pipeline)
    original = store.create()
    policy = dict(profile_id='a' * 32, version=3, name='가상 기업', perspective='contractor', origin='illustrative',
                  conditions=[dict(id=f'{i:032x}', metric='closing_cash', scope='project', unit='KRW', required=True,
                                   lower=dict(value=str(i + 200), inclusive=True)) for i in range(40)])
    assert len(json.dumps(policy)) > 2000
    request = make_request(original, policy_details=policy)
    service = InvestmentExports(store)
    manifest, data, book = workbook(service, request)
    rows = rows_after(book['심사 요약'], '기업 심사 조건별 결과', 40)
    assert len(rows) == 40
    assert rows[0][2:5] == ('≥ 200', '422 KRW', 'met\ncondition_met\nlower: 222')
    assert rows[-1][2] == '≥ 239'
    identity = rows_after(book['심사 요약'], '기업 심사 기준 · 사용자 선택 포함', 6)
    assert identity[0][:2] == ('프로필 ID', 'a' * 32)
    assert identity[2][:2] == ('판본', 3)
    assert identity[3][:2] == ('관점', '시공사')
    assert identity[4][1] == '가상 예시 · 실제 기업 기준이나 업계 표준 아님'
    policy['conditions'][0]['lower']['value'] = '999'
    _, unchanged = service.download(original['session_id'], {key: manifest[key] for key in ('operation_id', 'export_id')})
    assert unchanged == data
    restricted = deepcopy(original['view'])
    restricted['result']['output_rights'] = 'restricted'
    with pytest.raises(SessionError, match='export_output_restricted'):
        project(restricted, request, None, None, 'comparison_unavailable', LIMITATIONS)


def test_stale_frozen_duplicate_cancel_and_retry():
    store = SessionStore(build_pipeline)
    original = store.create()
    sid = original['session_id']
    entered, resume = Event(), Event()
    renderer_state = {'fail_once': False}

    def renderer(snapshot, manifest, cancelled):
        entered.set()
        assert resume.wait(5)
        if renderer_state.pop('fail_once', False):
            raise RuntimeError('local test transport failure')
        return render(snapshot, manifest, cancelled)

    exports = InvestmentExports(store, renderer=renderer)
    req = make_request(original)
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending = worker.submit(exports.generate, sid, req)
        assert entered.wait(5)
        with pytest.raises(SessionError, match='export_in_progress'):
            exports.generate(sid, req)
        changed = deepcopy(original['view']['request'])
        changed['scenario']['price_rows'][0]['price_krw'] = 111
        store.command(sid, dict(operation='edit', operation_id='price-edit', revision=original['view']['revision'],
                                request=changed))
        with pytest.raises(SessionError, match='export_run_unavailable'):
            exports.generate(sid, make_request(original))
        resume.set()
        result = pending.result(timeout=5)
    assert exports.generate(sid, req) == result
    book = load_workbook(BytesIO(exports.download(sid, {key: result[key] for key in ('operation_id', 'export_id')})[1]))
    assert rows_after(book['분석 가정'], '주택형별 일반분양 단가', 1)[0][7] == 10
    with pytest.raises(SessionError, match='operation_id_conflict'):
        exports.generate(sid, dict(req, scope='decision_brief'))
    other = store.create()
    with pytest.raises(SessionError, match='export_not_available'):
        exports.download(other['session_id'], {key: result[key] for key in ('operation_id', 'export_id')})
    with pytest.raises(SessionError, match='export_history_unavailable'):
        exports.generate(sid, make_request(original, snapshot_kind='historical'))

    sid = other['session_id']
    for change in ({'event_version': 6}, {'revision': 99}, {'request_sequence': 99},
                   {'site_version': 'wrong'}, {'catalog_version': 'wrong'}, {'source_snapshot': '0' * 64},
                   {'binding': ref(other)['binding'] | {'input_hash': '0' * 64}}):
        req = make_request(other, target=ref(other) | change)
        with pytest.raises(SessionError, match='export_run_unavailable'):
            exports.generate(sid, req)
    req = make_request(other)
    renderer_state['fail_once'] = True
    with pytest.raises(RuntimeError):
        exports.generate(sid, req)
    assert exports.generate(sid, req)['size'] > 0

    req = make_request(other)
    entered.clear()
    resume.clear()
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending = worker.submit(exports.generate, sid, req)
        assert entered.wait(5)
        assert exports.cancel(sid, {'operation_id': req['operation_id']}) == {'cancelled': True}
        resume.set()
        with pytest.raises(SessionError, match='export_cancelled'):
            pending.result(timeout=5)
    with pytest.raises(SessionError, match='export_cancelled'):
        exports.generate(sid, req)
    assert store.get(sid) == other


def generate_samples(destination):
    destination.mkdir(parents=True, exist_ok=True)
    store = SessionStore(build_pipeline)
    service = InvestmentExports(store)
    gocheok = store.create('r5_gocheok_hybrid')
    sindang = store.create(build=sindang_pipeline)
    alternative = store.create(build=lambda: sindang_pipeline(1_650_000_000))
    pair = compare(sindang['view'], alternative['view'])
    for name, request in {
        'gocheok4-r5': make_request(gocheok),
        'sindang10-p33-ab': make_request(alternative, scope='decision_brief',
                                       comparison=dict(baseline=ref(sindang), pair_id=pair['pair_id'])),
        'direct-assumed': make_request(store.create()),
    }.items():
        manifest, data, _ = workbook(service, request)
        (destination / f'{name}.xlsx').write_bytes(data)
        (destination / f'{name}.manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--samples', type=Path, required=True)
    generate_samples(parser.parse_args().samples)


def test_partial_export_without_periods_keeps_independent_revenue_and_unknown_horizon():
    def partial():
        p = build_pipeline(calculate=False)
        p.request['scenario'].update(periods=None, receipt_weights=None, payment_weights=None)
        p.request['finance'].update(schedule=None, opening_cash=None)
        assert p.accept(p.execute(p.begin(), p.screening_service))
        return p
    store = SessionStore(build_pipeline)
    session = store.create(build=partial)
    before = deepcopy(session)
    result = session['view']['result']
    assert result['scoped_metrics']['revenue'] == 1000
    manifest, data, book = workbook(InvestmentExports(store), make_request(session))
    assert manifest['target']['binding'] == result['binding']
    summary = list(book['심사 요약'].values)
    assert next(row for row in summary if row[0] == '일반분양 수입(R)')[1] == 1000 / 100000000
    for caption in ('분석 기간 시작', '분석 기간 종료', '분석 개월 수', '금융비용(F)', '최대 월말 자금 부족액'):
        assert next(row for row in summary if row[0] == caption)[1] is None
    assert '미산정' in next(row for row in summary if row[0] == '분석 기간 상태')[1]
    assert not book['심사 요약']._charts
    assert_no_active_content(book, data)
    assert store.get(session['session_id']) == before


@pytest.mark.parametrize('rights', ['export_allowed', 'restricted', 'unverified'])
def test_original_construction_inputs_export_separately_under_existing_rights(rights):
    original = dict(status='observed', source_ref='399-original-source', as_of='2026-12-01', vat_basis='unknown',
                    note='399-original-note', usage_rights=rights, input_snapshot=dict(
                        version='construction-observation-1', construction_rate_krw_m2='2450000',
                        construction_total=dict(value=7350000000, status='derived', source_ref='399-original-total', as_of='2026-12-01'),
                        construction_basis='explicit', construction_basis_area_m2='3000', plan_evidence_status='assumed',
                        observed_total_gfa_m2='3100', assumed_total_gfa_m2='0', finance_scope=dict(includes_finance=None)))
    def build():
        p = build_pipeline(calculate=False)
        p.request['construction_observed_evidence'] = deepcopy(original)
        assert p.accept(p.execute(p.begin(), p.screening_service))
        return p
    store = SessionStore(build_pipeline)
    session = store.create(build=build)
    manifest, data, book = workbook(InvestmentExports(store), make_request(session))
    assert manifest['target']['binding'] == session['view']['result']['binding']
    cells = [cell for ws in book for row in ws.values for cell in row]
    if rights == 'export_allowed':
        rows = {row[0]: row for row in book['출처 및 판본'].values}
        assert rows['원천 공사비 단가'][1:4] == (2450000, '원/㎡', '관측 자료')
        assert rows['원천 공사비 총액'][1:4] == (7350000000, '원', '자료에서 산출')
        assert rows['원천 지정 기준면적'][1:4] == (3000, '㎡', '가정')
        assert rows['원천 가정 총연면적'][1] == 0
        assert rows['원천 VAT 기준'][1] == '미확인'
        assert rows['원천 금융비 포함 여부'][1] == '미확인'
        assert '399-original-note' in cells and '399-original-source' in cells
    else:
        assert not any(isinstance(cell, str) and '399-original' in cell for cell in cells)
        assert 7350000000 not in cells and 2450000 not in cells
        assert '출력 제한' in cells
    assert_no_active_content(book, data)
    assert store.get(session['session_id'])['view']['request']['construction_observed_evidence'] == original


def test_legacy_construction_observation_does_not_export_current_inputs_as_original():
    def build():
        p = build_pipeline(calculate=False)
        p.request['construction_observed_evidence'] = dict(status='observed', source_ref='399-legacy',
            as_of='2026-12-01', vat_basis='unknown', note='legacy observation', usage_rights='export_allowed')
        assert p.accept(p.execute(p.begin(), p.screening_service))
        return p
    store = SessionStore(build_pipeline)
    _, _, book = workbook(InvestmentExports(store), make_request(store.create(build=build)))
    rows = {row[0]: row for row in book['출처 및 판본'].values}
    assert rows['원천 공사비 단가'][1] is None
    assert rows['원천 공사비 총액'][1] is None
    assert rows['원천 지정 기준면적'][1] is None
    assert rows['원천 VAT 기준'][1] == '미확인'


def test_empty_period_list_remains_invalid_instead_of_becoming_an_assumed_horizon():
    from domain.quantity.c1_engine import ContractError
    p = build_pipeline(calculate=False)
    p.request['scenario']['periods'] = []
    with pytest.raises(ContractError, match='periods must be unique chronological'):
        p.begin()


@pytest.mark.parametrize('price_rows', [None, []])
def test_cost_only_export_without_housing_preserves_unknowns_and_original(price_rows):
    original = dict(status='derived', source_ref='synthetic-original-total', as_of='2026-12-01',
                    vat_basis='excluded', usage_rights='export_allowed',
                    input_snapshot=dict(version='construction-observation-1', construction_total=dict(
                        value=6000, status='derived', source_ref='synthetic-original-total', as_of='2026-12-01'),
                        finance_scope=dict(includes_finance=None)))

    def build():
        p = build_pipeline(calculate=False)
        p.request['plan']['products'] = None
        p.request['scenario'].update(price_rows=price_rows, periods=None, receipt_weights=None,
                                     payment_weights=None, construction_rate_krw_m2=None)
        p.request['finance'].update(schedule=None, opening_cash=None)
        p.request['p33_construction_total'] = dict(value=6000, status='assumed', unit='KRW',
            source_ref='explicit_user_entry', as_of='2026-12-01', note='Explicit synthetic total assumption')
        p.request['construction_observed_evidence'] = deepcopy(original)
        p.request['semantic_scope']['cost_finance']['construction']['periods'] = []
        assert p.accept(p.execute(p.begin(), p.screening_service))
        return p

    store = SessionStore(build_pipeline)
    session = store.create(build=build)
    before = deepcopy(session)
    result = session['view']['result']
    assert result['scoped_metrics']['cost_before_finance'] == 6000
    assert result['scoped_metrics'].get('revenue') is None
    manifest, data, book = workbook(InvestmentExports(store), make_request(session))
    assert manifest['target']['binding'] == result['binding']
    summary = {}
    for row in book['심사 요약'].values:
        summary.setdefault(row[0], row)
    assert summary['직접공사비(C)'][1] == 6000 / 100_000_000
    for caption in ('일반분양 수입(R)', '금융비용 전 부분 수지(R−C)', '금융비용(F)',
                    '분석 기간 시작', '분석 기간 종료', '분석 개월 수'):
        assert summary[caption][1] is None
    source = {row[0]: row for row in book['출처 및 판본'].values}
    assert source['원천 공사비 총액'][1] == 6000
    assert source['원천 금융비 포함 여부'][1] == '미확인'
    assert not book['심사 요약']._charts
    assert_no_active_content(book, data)
    assert store.get(session['session_id']) == before


@pytest.mark.parametrize('declaration, expected_reason', [
    ('missing', 'semantic_classification_required'),
    ('unverified', 'semantic_scope_unverified'),
    ('unknown_finance', 'finance_cost_scope_unresolved'),
    ('inclusive_finance', 'finance_inclusive_cost_unsupported'),
])
@pytest.mark.parametrize('price', [0, 10])
def test_semantic_partial_export_preserves_only_independent_revenue(declaration, expected_reason, price):
    def build():
        p = build_pipeline(calculate=False)
        p.request['scenario'].update(periods=None, receipt_weights=None, payment_weights=None)
        p.request['scenario']['price_rows'][0]['price_krw'] = price
        p.request['finance'].update(schedule=None, opening_cash=None)
        scope = p.request['semantic_scope']
        scope['cost_finance']['construction']['periods'] = []
        if declaration == 'missing':
            p.request.pop('semantic_scope')
        elif declaration == 'unverified':
            scope['source_ref'] = ''
        else:
            scope['cost_finance']['construction']['includes_finance'] = (
                True if declaration == 'inclusive_finance' else None)
        assert p.accept(p.execute(p.begin(), p.screening_service))
        return p

    store = SessionStore(build_pipeline)
    session = store.create(build=build)
    result = session['view']['result']
    assert result['semantic_reason'] == expected_reason
    assert result['scoped_metrics']['revenue'] == price * 100
    assert result['scoped_metrics'].get('cost_before_finance') is None
    assert not result.get('project_cash_flow')
    manifest, data, book = workbook(InvestmentExports(store), make_request(session))
    assert manifest['target']['binding'] == result['binding']
    rows = {}
    for row in book['심사 요약'].values:
        rows.setdefault(row[0], row)
    assert rows['일반분양 수입(R)'][1] == price * 100 / 100_000_000
    for caption in ('직접공사비(C)', '금융비용 전 부분 수지(R−C)', '금융비용(F)', '분석 개월 수'):
        assert rows[caption][1] is None
    unavailable = rows_after(book['심사 요약'], '미산정 지표와 필요 입력', len(result['unavailable_metrics']))
    assert any(row[0] == '직접공사비(C)' and row[1] == '산정 불가' and row[2] for row in unavailable)
    assert_no_active_content(book, data)


def test_missing_price_rows_with_known_products_exports_unknown_revenue():
    def build():
        p = build_pipeline(calculate=False)
        p.request['scenario']['price_rows'] = None
        assert p.accept(p.execute(p.begin(), p.screening_service))
        return p
    store = SessionStore(build_pipeline)
    session = store.create(build=build)
    assert session['view']['result']['scoped_metrics'].get('revenue') is None
    _, _, book = workbook(InvestmentExports(store), make_request(session))
    assert next(row for row in book['심사 요약'].values if row[0] == '일반분양 수입(R)')[1] is None


@pytest.mark.parametrize('partial', [False, True])
def test_semantic_export_does_not_promote_display_only_or_unsupported_finance(partial):
    def build():
        p = build_pipeline(calculate=False)
        p.request.pop('semantic_scope')
        if partial:
            p.request['finance']['loan']['interest_mode'] = 'unsupported-test-mode'
        assert p.accept(p.execute(p.begin(), p.screening_service))
        return p
    store = SessionStore(build_pipeline)
    session = store.create(build=build)
    result = session['view']['result']
    assert result['semantic_reason'] == 'semantic_classification_required'
    assert not result.get('scoped_metrics')
    assert not result.get('periods')
    with pytest.raises(SessionError, match='export_run_unavailable'):
        workbook(InvestmentExports(store), make_request(session))


@pytest.mark.parametrize('kind', ['unknown_type', 'duplicate_row', 'units_mismatch'])
def test_housing_mapping_errors_remain_blocked(kind):
    from services.review_ui.investment_projection import _housing
    request = build_pipeline(calculate=False).request
    rows = request['scenario']['price_rows']
    if kind == 'unknown_type':
        rows[0]['type_id'] = 'not-a-known-type'
    elif kind == 'duplicate_row':
        rows.append(deepcopy(rows[0]))
    else:
        rows[0]['units'] += 1
    with pytest.raises(SessionError, match='export_housing_mapping_invalid'):
        _housing(request['plan'], request['scenario'])
