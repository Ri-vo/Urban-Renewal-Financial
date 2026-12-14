from copy import deepcopy
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from services.market_intelligence import geographic
from services.x1_consumer.comparison import compare
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.sessions import SessionStore
from services.x1_consumer.sessions import SessionError
from tests.test_p32_adoption import post


def test_context_scope_is_bounded_and_never_guesses_coordinates():
    context, filters, pages = geographic.parse('region=서울+구로구&announced_from=2025-01-01')
    assert context == {'region': '서울특별시 구로구'}
    assert filters['radius_m'] is None and pages['announced_from'] == '2025-01-01'
    context, filters, _ = geographic.parse('pnus=1153010600101480001,1153010600101480001')
    assert context['pnus'] == ['1153010600101480001']
    assert filters['radius_m'] == 1000
    for query in ('region=서울+구로구&scope=primary', 'point=nan,37',
                  'point=127,37&pnus=1153010600101480001',
                  'region=경기도&announced_from=2026-01-01&announced_to=2025-01-01'):
        with pytest.raises(ValueError):
            geographic.parse(query)


def test_sparse_transactions_keep_observations_and_exact_area_denominator(monkeypatch):
    edition = geographic.SOURCES['transactions']
    monkeypatch.setattr(geographic, 'coverage_for', lambda *_: ({'11530': ['202610']}, '202610'))
    class Db:
        def execute(self, sql, args):
            assert sql == geographic.TRANSACTIONS
            assert args[-1] == '직거래'
            raw = dict(aptNm='테스트', dealingGbn='직거래')
            return SimpleNamespace(fetchall=lambda: [
                ('a', 1, '11530-1', date(2026,10,20), Decimal('60'), Decimal(600_000_000), '11530', 2000, raw),
                ('b', 1, '11530-1', date(2026,10,18), Decimal('80'), Decimal(840_000_000), '11530', 2000, raw),
            ])

    _, filters, _ = geographic.parse('region=서울+구로구&deal=direct')
    reply = geographic.transaction_analysis(Db(), {'transactions': {'edition_id': edition}},
                                           ['11530'], '', (), filters, 1, missing=[], parcel_regions={})
    assert reply['state'] == 'sparse'
    assert reply['summary']['transaction_count'] == 2
    assert reply['summary']['transaction_weighted_krw_per_exclusive_m2']['median'] == 10_250_000
    assert reply['observations'][1]['price_krw'] == 840_000_000
    assert reply['observations'][1]['krw_per_exclusive_m2'] == 10_500_000
    assert reply['observations'][1]['location_basis'] == 'administrative_region'


def test_user_assumption_without_official_identity_preserves_scope_and_undo(monkeypatch):
    version = 'a' * 64
    observation = dict(id='11530:202610:1:8', price_krw=900, exclusive_m2='60', date='2026-10-20')
    packet = dict(analysis=dict(sample_version=version, observations=[observation],
                                period=['2025-11-01', '2026-10-31']),
                  filters={'scope':'district'}, context={'region':'서울특별시 구로구'},
                  districts=['11530'], sources={'transactions': {'edition_id': geographic.SOURCES['transactions']}},
                  parcel_editions={})
    monkeypatch.setattr('services.market_intelligence.geographic_adoption.query', lambda *_args, **_kwargs: deepcopy(packet))
    store = SessionStore(build_pipeline)
    initial = store.create(build=lambda: build_pipeline(calculate=False))
    view = initial['view']
    assert not view['claim_boundary'].get('verified_site_identity')
    assert view['result'] is None
    sid = initial['session_id']
    server = SimpleNamespace(server_port=18767, sessions=store)
    path = f'/api/x1/sessions/{sid}/market-price/'
    intent = dict(market_query='region=서울+구로구', observation_id=observation['id'], sample_version=version,
                  row_id=view['request']['scenario']['price_rows'][0]['row_id'], price_krw=1350,
                  revision=view['revision'], event_version=initial['event_version'],
                  scenario_id=view['request']['scenario']['scenario_id'])
    assert post(server, path+'preview', dict(intent, sample_version='b'*64))[0] == 409
    status, preview = post(server, path+'preview', intent)
    assert status == 200, preview
    assert store.get(sid) == initial
    assert preview['candidate']['price_krw'] == 1350
    assert preview['candidate']['observation']['price_krw'] == 900
    confirm = dict(intent, confirmed=True, confirmation_token=preview['confirmation_token'], operation_id='geo-test')
    assert post(server, path+'apply', dict(confirm, price_krw=1400))[0] == 409
    status, applied = post(server, path+'apply', confirm)
    assert status == 200, applied
    assert post(server, path+'apply', confirm) == (200, applied)
    adopted = applied['view']['request']
    assert adopted['p32_price_adoption']['sources'] == packet['sources']
    assert adopted['p32_price_adoption']['context'] == packet['context']
    assert adopted['scenario']['price_rows'][0]['price_krw'] == 1350
    assert adopted['budget']['base_evidence']['general_sale']['status'] == 'assumed'
    assert applied['view']['result'] is None
    assert adopted['plan'] == view['request']['plan']
    assert adopted['finance'] == view['request']['finance']
    assert post(server, path+'preview', intent)[0] == 409
    baseline = build_pipeline(calculate=True).view()
    assert compare(baseline, applied['view'])['reason'] == 'run_not_current'
    calculated = store.command(sid, dict(operation='calculate', revision=applied['view']['revision'],
                                        operation_id='calculate-geo'))
    comparison = compare(baseline, calculated['view'])
    assert comparison['state'] == 'comparable', comparison['reason']
    assert comparison['metrics']['scoped_margin_after_finance']['delta'] != 0
    undone = store.command(sid, dict(operation='undo', revision=applied['view']['revision'], operation_id='undo-geo'))
    assert undone['view']['request']['scenario']['price_rows'] == view['request']['scenario']['price_rows']
    assert 'p32_price_adoption' not in undone['view']['request']


# ---- #299: 다층 유형의 지정 행 채택 ------------------------------------------------------
# 손계산 기준: S60 40세대 = 1층 10세대(1,000원) + 2층 30세대(1,100원), S85 50세대(1,200원) 한 행.
# 2층 행만 시장 가정 1,350원 채택 → S60 일반분양 = 10×1,000 + 30×1,350 = 50,500
# (채택 전 10×1,000 + 30×1,100 = 43,000), S85는 50×1,200 = 60,000 그대로.
from services.market_intelligence.geographic_adoption import evaluate
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.session import calculate, binding

GEO_VERSION = 'c' * 64
GEO_OBSERVATION = dict(id='11530:202610:1:9', price_krw=900, exclusive_m2='60', date='2026-10-20')
GEO_PACKET = dict(analysis=dict(sample_version=GEO_VERSION, observations=[GEO_OBSERVATION],
                                period=['2025-11-01', '2026-10-31']),
                  filters={'scope': 'district'}, context={'region': '서울특별시 구로구'}, districts=['11530'],
                  sources={'transactions': {'edition_id': geographic.SOURCES['transactions']}}, parcel_editions={})


def multifloor_request(template, floor_units=(10, 30), s60_units=40):
    request = deepcopy(template.request)
    a = dict(request['plan']['products'][0], units=s60_units)
    b = dict(a, type_id='S85', units=50, private_m2='85', common_m2='40', supply_m2='125', contract_m2='125')
    request['plan']['products'] = [a, b]
    request['scenario']['price_rows'] = [
        dict(row_id='S60-1F', type_id='S60', floor='1층', units=floor_units[0], price_krw=1000),
        dict(row_id='S60-2F', type_id='S60', floor='2층', units=floor_units[1], price_krw=1100),
        dict(row_id='S85-1', type_id='S85', floor='전체', units=50, price_krw=1200)]
    return request


def geo_preview(request, row_id, price=1350, revision=0):
    envelope = {'session_id': 'geo-multifloor', 'event_version': 0, 'view': {'revision': revision, 'request': request}}
    values = dict(market_query='region=서울+구로구', observation_id=GEO_OBSERVATION['id'], sample_version=GEO_VERSION,
                  row_id=row_id, price_krw=price, scenario_id=request['scenario']['scenario_id'],
                  event_version=0, revision=revision)
    return evaluate(envelope, values, deepcopy(GEO_PACKET))


def sale_total(request):
    result = calculate(request, binding(request))
    return next(line['economic_total'] for line in result['lines'] if line['id'] == 'general_sale')


def test_multifloor_type_adopts_only_the_selected_floor_row():
    template = build_pipeline(calculate=False)
    request = multifloor_request(template)
    pipeline = Pipeline(template.response, request, template.mapping, template.screening_service)
    before = deepcopy(pipeline.request)
    assert sale_total(before) == 10 * 1000 + 30 * 1100 + 50 * 1200 == 103_000
    preview = geo_preview(pipeline.request, 'S60-2F', revision=pipeline.revision)
    assert preview['state'] == 'eligible'
    candidate = preview['candidate']
    assert candidate['row_id'] == 'S60-2F' and candidate['previous_price_krw'] == 1100
    pipeline.adopt_market_price(pipeline.revision, candidate)
    after = pipeline.request
    rows = {row['row_id']: row for row in after['scenario']['price_rows']}
    assert rows['S60-2F']['price_krw'] == 1350
    # 같은 유형의 다른 층 행과 다른 유형 행은 가격·세대수·라벨이 그대로다(자동 전파 없음).
    assert rows['S60-1F'] == before['scenario']['price_rows'][0]
    assert rows['S85-1'] == before['scenario']['price_rows'][2]
    assert set(after['p32_price_adoptions']) == {'S60-2F'}
    assert after['plan'] == before['plan']
    assert sale_total(after) == 10 * 1000 + 30 * 1350 + 50 * 1200 == 110_500
    # 1층 행을 이어서 채택해도 2층 행의 근거는 남는다.
    pipeline.adopt_market_price(pipeline.revision, geo_preview(pipeline.request, 'S60-1F', 1250, pipeline.revision)['candidate'])
    assert set(pipeline.request['p32_price_adoptions']) == {'S60-1F', 'S60-2F'}
    assert sale_total(pipeline.request) == 10 * 1250 + 30 * 1350 + 50 * 1200 == 113_000
    pipeline.undo(pipeline.revision)
    assert set(pipeline.request['p32_price_adoptions']) == {'S60-2F'}


@pytest.mark.parametrize('floor_units', [(10, 20), (10, None), (0, 40), (10, True)])
def test_multifloor_type_rejects_unverified_floor_split(floor_units):
    # 10+20≠40, 미확정(null), 대상이 아닌 행 0세대 + 대상 40, bool은 세대수가 아니다.
    request = multifloor_request(build_pipeline(calculate=False), floor_units)
    target = 'S60-2F' if floor_units != (0, 40) else 'S60-1F'
    with pytest.raises(SessionError) as error:
        geo_preview(request, target)
    assert error.value.code == 'finance_target_row_unverified'


def test_single_row_type_keeps_the_units_rule_and_other_types_are_excluded():
    template = build_pipeline(calculate=False)
    request = multifloor_request(template)
    # S85는 한 행 50세대 = product 50 → 채택 가능. S60 행들(40)은 S85 합에 들어가지 않는다.
    assert geo_preview(request, 'S85-1')['candidate']['row_id'] == 'S85-1'
    mismatch = deepcopy(request)
    mismatch['plan']['products'][1]['units'] = 60
    with pytest.raises(SessionError) as error:
        geo_preview(mismatch, 'S85-1')
    assert error.value.code == 'finance_target_row_unverified'


def test_floor_units_edit_uses_existing_edit_and_keeps_other_row_provenance():
    # #300 잔여: 미확정 층 행 세대수를 기존 edit 명령으로 채운다. product 세대수는 그대로.
    template = build_pipeline(calculate=False)
    request = multifloor_request(template, (None, None))
    pipeline = Pipeline(template.response, request, template.mapping, template.screening_service)
    pipeline.adopt_market_price(pipeline.revision, geo_preview(pipeline.request, 'S85-1', 1500, pipeline.revision)['candidate'])
    with pytest.raises(SessionError):
        geo_preview(pipeline.request, 'S60-2F', revision=pipeline.revision)
    mismatch = deepcopy(pipeline.request)
    mismatch['scenario']['price_rows'][0]['units'], mismatch['scenario']['price_rows'][1]['units'] = 10, 20
    with pytest.raises(ValueError, match='units mismatch'):
        pipeline.edit(pipeline.revision, mismatch)
    filled = deepcopy(pipeline.request)
    filled['scenario']['price_rows'][0]['units'], filled['scenario']['price_rows'][1]['units'] = 10, 30
    pipeline.edit(pipeline.revision, filled)
    assert pipeline.request['plan']['products'] == request['plan']['products']
    assert set(pipeline.request['p32_price_adoptions']) == {'S85-1'}
    assert sale_total(pipeline.request) == 10 * 1000 + 30 * 1100 + 50 * 1500 == 118_000
    assert geo_preview(pipeline.request, 'S60-2F', revision=pipeline.revision)['state'] == 'eligible'
    pipeline.undo(pipeline.revision)
    assert [row['units'] for row in pipeline.request['scenario']['price_rows']] == [None, None, 50]


def test_district_fallback_preserves_eligible_1km_and_recovers_insufficient_radius():
    """Verify P1->P2->P3 district fallback in geographic.query without redundant DB queries or adjacent district bleed."""
    from datetime import date
    from unittest.mock import patch
    from services.market_intelligence import geographic

    class FakeResult:
        def __init__(self, rows):
            self._rows = rows
        def fetchall(self):
            return list(self._rows)
        def fetchone(self):
            return self._rows[0] if self._rows else None

    class FakeDB:
        def __init__(self, tx_rows, distance_rows, *, has_coverage=True):
            self.tx_rows = tx_rows
            self.distance_rows = distance_rows
            self.has_coverage = has_coverage
            self.tx_queries = 0

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def transaction(self):
            return self

        def execute(self, sql, params=()):
            if 'SET TRANSACTION' in sql:
                return FakeResult([])
            if 'evidence.source_snapshots' in sql:
                return FakeResult([])
            if 'evidence.source_records' in sql:
                if not self.has_coverage:
                    return FakeResult([])
                return FakeResult([('11590', '202610'), ('11560', '202610')])
            if 'FROM market.apartment_transactions' in sql:
                self.tx_queries += 1
                allowed = set(params[1])
                return FakeResult([r for r in self.tx_rows if r[6] in allowed])
            if 'ST_Distance' in sql:
                return FakeResult(self.distance_rows)
            if 'FROM market.apartment_complexes' in sql:
                return FakeResult([])
            return FakeResult([])

    def make_tx(idx, apt, dist_code, bonbun, price=900_000_000):
        raw = {
            'aptNm': f'단지{idx}', 'sggCd': dist_code, 'umdCd': '10100', 'landCd': '1',
            'bonbun': f'{bonbun:04d}', 'bubun': '0000', 'dealingGbn': '중개거래',
        }
        return (f'{dist_code}:202610:1', idx, apt, date(2026, 10, idx), Decimal('84.5'), price, dist_code, 2022, raw)

    # 3 transactions in 11590 (same district) WITHOUT coordinates + 1 in 11560 (adjacent district)
    tx_rows = [
        make_tx(1, '11590-1', '11590', 10),
        make_tx(2, '11590-2', '11590', 20),
        make_tx(3, '11590-3', '11590', 30),
        make_tx(4, '11560-9', '11560', 40),
    ]
    sources = {'transactions': {'edition_id': 'ed-tx-1'}}
    parcel_refs_stub = {}

    # Case 1: 1km radius has only 1 located complex -> P2 same-district fallback activates with ZERO extra tx queries!
    db_fallback = FakeDB(tx_rows, [('1159010100100100000', 250.0, 'p-ed')])
    with patch.object(geographic, 'database_mode', return_value=True), \
         patch.object(geographic, 'connection', return_value=db_fallback), \
         patch.object(geographic, 'scoped_editions', return_value={}), \
         patch.object(geographic, 'pinned_sources', return_value=sources), \
         patch.object(geographic, 'parcel_refs', return_value=parcel_refs_stub), \
         patch.object(geographic, 'spatial_scope', return_value=('SCOPE', (), ['11560', '11590'], ['서울특별시 동작구'], [])):
        reply = geographic.query(
            {'point': [126.94, 37.50]},
            {'scope': 'primary', 'months': 12, 'radius_m': 1000, 'area_min': '59', 'area_max': '85',
             'age_min': None, 'age_max': None, 'property_type': 'apartment', 'include': [], 'exclude': [], 'deal': 'brokered'},
            {'page': 1, 'supply_page': 1, 'occupancy_page': 1},
            include_regional=False,
        )
    assert db_fallback.tx_queries == 1  # Zero redundant DB queries!
    assert reply['analysis']['geographic_basis'] == 'district_fallback'
    assert reply['analysis']['fallback_used'] is True
    assert reply['analysis']['effective_scope'] == 'district'
    assert reply['analysis']['effective_radius_m'] is None
    assert reply['districts'] == ['11590']  # Never expands into adjacent 11560!
    assert reply['analysis']['summary']['transaction_count'] == 3
    assert reply['analysis']['summary']['complex_count'] == 3
    assert all(obs['location_basis'] == 'administrative_region' and obs['distance_m'] is None for obs in reply['analysis']['observations'])

    # Case 2: 1km radius already has >=3 tx and >=3 complexes -> P1 preserved unchanged!
    db_radius = FakeDB(tx_rows, [
        ('1159010100100100000', 250.0, 'p-ed'),
        ('1159010100100200000', 450.0, 'p-ed'),
        ('1159010100100300000', 750.0, 'p-ed'),
    ])
    with patch.object(geographic, 'database_mode', return_value=True), \
         patch.object(geographic, 'connection', return_value=db_radius), \
         patch.object(geographic, 'scoped_editions', return_value={}), \
         patch.object(geographic, 'pinned_sources', return_value=sources), \
         patch.object(geographic, 'parcel_refs', return_value=parcel_refs_stub), \
         patch.object(geographic, 'spatial_scope', return_value=('SCOPE', (), ['11590'], ['서울특별시 동작구'], [])):
        reply_p1 = geographic.query(
            {'point': [126.94, 37.50]},
            {'scope': 'primary', 'months': 12, 'radius_m': 1000, 'area_min': '59', 'area_max': '85',
             'age_min': None, 'age_max': None, 'property_type': 'apartment', 'include': [], 'exclude': [], 'deal': 'brokered'},
            {'page': 1, 'supply_page': 1, 'occupancy_page': 1},
            include_regional=False,
        )
    assert reply_p1['analysis']['geographic_basis'] == 'radius'
    assert reply_p1['analysis']['fallback_used'] is False
    assert reply_p1['analysis']['effective_scope'] == 'radius'
    assert reply_p1['analysis']['effective_radius_m'] == 1000

    # Case 3: Insufficient district evidence (<3 complexes) remains unavailable (P3)
    db_sparse = FakeDB(tx_rows[:2], [])
    with patch.object(geographic, 'database_mode', return_value=True), \
         patch.object(geographic, 'connection', return_value=db_sparse), \
         patch.object(geographic, 'scoped_editions', return_value={}), \
         patch.object(geographic, 'pinned_sources', return_value=sources), \
         patch.object(geographic, 'parcel_refs', return_value=parcel_refs_stub), \
         patch.object(geographic, 'spatial_scope', return_value=('SCOPE', (), ['11590'], ['서울특별시 동작구'], [])):
        reply_p3 = geographic.query(
            {'point': [126.94, 37.50]},
            {'scope': 'primary', 'months': 12, 'radius_m': 1000, 'area_min': '59', 'area_max': '85',
             'age_min': None, 'age_max': None, 'property_type': 'apartment', 'include': [], 'exclude': [], 'deal': 'brokered'},
            {'page': 1, 'supply_page': 1, 'occupancy_page': 1},
            include_regional=False,
        )
    assert reply_p3['analysis']['geographic_basis'] == 'unavailable'
    assert reply_p3['analysis']['fallback_used'] is False
    assert reply_p3['analysis']['fallback_reason'] == 'insufficient_district_evidence'
