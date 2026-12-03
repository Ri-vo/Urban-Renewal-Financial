from copy import deepcopy
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from services.market_intelligence import geographic
from services.x1_consumer.comparison import compare
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.sessions import SessionStore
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
    assert comparison['metrics']['project_profit']['delta'] != 0
    undone = store.command(sid, dict(operation='undo', revision=applied['view']['revision'], operation_id='undo-geo'))
    assert undone['view']['request']['scenario']['price_rows'] == view['request']['scenario']['price_rows']
    assert 'p32_price_adoption' not in undone['view']['request']
