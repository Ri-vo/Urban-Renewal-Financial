from datetime import date
from decimal import Decimal
import base64
import json
from urllib.parse import urlencode

from services.market_intelligence import applyhome
from services.market_intelligence.build import build
from services.market_intelligence.market import (
    candidate_index, lot_pnu, match_complex, normalize_transaction, reb_address_lot, summary,
)
from services.market_intelligence.official import demand_capture
from services.market_intelligence.snapshot import write_snapshot
from tests.atlas_parcel_fixture import InProcessHandler, exchange


PAIR = ('0001', '0002')


def captured(endpoint, rows, filters=None):
    return {'complete': True, 'endpoint': endpoint, 'filters': filters or {}, 'pages': [{
        'matchCount': len(rows), 'rows': rows, 'requested_page': 1, 'http_status': 200,
        'retrieved_utc': '2026-08-01T03:00:00Z', 'sha256': 'f' * 64,
    }]}


def test_site_supply_competition_occupancy_and_unavailable_resale_are_independent():
    bases = {'HOUSE_MANAGE_NO': PAIR[0], 'PBLANC_NO': PAIR[1]}
    source = {
        'original': captured(applyhome.NOTICE, [{**bases, 'TOT_SUPLY_HSHLDCO': 236}]),
        'remaining': captured(applyhome.REMAINING,
                              [{'HOUSE_MANAGE_NO': '0001', 'PBLANC_NO': '0003', 'TOT_SUPLY_HSHLDCO': 39}]),
        'model': captured(applyhome.MODEL, [{**bases, 'MODEL_NO': '001', 'HOUSE_TY': '059.9999A',
                                            'SUPLY_HSHLDCO': 99, 'SPSPLY_HSHLDCO': 137,
                                            'SUPLY_AR': '82.1000', 'LTTOT_TOP_AMOUNT': 50000}]),
    }
    filters = applyhome.eq('HOUSE_MANAGE_NO', PAIR[0]) | applyhome.eq('PBLANC_NO', PAIR[1])
    demand = {
        'general': captured(applyhome.GENERAL_COMPETITION, [
            {**bases, 'MODEL_NO': '001', 'HOUSE_TY': '059.9999A',
             'SUBSCRPT_RANK_CODE': 1, 'RESIDE_SECD': region, 'REQ_CNT': counts,
             'SUPLY_HSHLDCO': 195, 'CMPET_RATE': rate}
            for region, counts, rate in [('01', 42, '0.22'), ('02', 0, '(△153)')]
        ], filters),
        'special': captured(applyhome.SPECIAL_COMPETITION, [
            {**bases, 'HOUSE_TY': '059.9999B', 'SPSPLY_HSHLDCO': 0}
        ], filters),
    }
    bindings = {'sites': {'sample': {
        'site_ref': ['sample_source', '001'], 'names': ['sample'], 'addresses': [],
        'urls': ['https://example.org'], 'notice_keys': [PAIR, ('0001', '0003')],
        'move_month': '2029-08',
        'target_area_evidence': {'state': 'published_models', 'models': {'059.9999A': '59.9999'}},
    }}, 'occupancy_source': {'coverage': ['2026-07', '2028-06']}}
    data = build(bindings, source, demand, {}, [], {})['sites']['sample']
    evidence = data['indicators']
    supply = evidence['supply']
    assert supply['new_supply_units'] == 236
    assert supply['announcements'][1]['notice_supply_units'] == 39
    notice = supply['announcements'][0]
    model, = notice['models']
    assert model['key'] == (*PAIR, '001')
    assert model['exclusive_m2'] == Decimal('59.9999')
    assert model['supply_m2'] == Decimal('82.1000')
    assert model['max_advertised_price_krw'] == 500_000_000
    observed, = notice['competition']['general']['models']
    assert observed['announced_general_units'] == 99
    assert observed['competition_general_units'] == 195
    assert notice['competition']['general']['totals']['competition_general_units'] == 195
    assert observed['rows'][1]['applications'] == 0
    assert observed['rows'][1]['rate']['shortfall_units'] == 153
    assert notice['competition']['special']['state'] == 'partial'
    assert evidence['occupancy']['state'] == 'out_of_coverage'
    assert evidence['resale_market']['state'] == 'unavailable'
    assert evidence['resale_market']['target_exclusive_area_evidence']['models'] == {'059.9999A': '59.9999'}
    assert not data['finance']['automatic_application']
    source['conflict'] = captured(applyhome.NOTICE, [{**bases, 'TOT_SUPLY_HSHLDCO': 999}])
    ambiguous = build(bindings, source, demand, {}, [], {})['sites']['sample']['indicators']['supply']
    assert ambiguous['state'] == 'partial' and ambiguous['new_supply_units'] is None
    assert len(ambiguous['announcements'][0]['editions']) == 2


def test_identity_requires_location_attributes_and_preserves_source_namespaces():
    row = normalize_transaction({
        'aptNm': 'Example', 'aptSeq': '11140-001', 'sggCd': '11140', 'umdCd': '11300',
        'landCd': '1', 'bonbun': '0050', 'bubun': '0000',
        'roadNm': '예시로', 'roadNmBonbun': '00300', 'roadNmBubun': '00000',
        'buildYear': '2015', 'dealYear': '2026', 'dealMonth': '8', 'dealDay': '1',
        'excluUseAr': '80', 'dealAmount': '96,000',
    })
    complex_row = {'pnu': '1114011300100500000', 'reb_id': '00099',
                   'names': ['example'], 'roads': ['예시로 300'], 'approval_year': 2015}
    assert match_complex(row, candidate_index([complex_row])) == ('cross_source_match', '00099')
    assert match_complex(row, candidate_index([complex_row, {**complex_row, 'reb_id': '00100'}])) == (
        'ambiguous', None)
    assert match_complex({**row, 'road': ''}, candidate_index([complex_row]))[1] is None
    assert match_complex({**row, 'year': 2016}, candidate_index([complex_row]))[1] is None
    result = summary([{**row, 'reb_id': '00099'}], by_verified_complex=True)
    assert result['transaction_weighted_krw_per_exclusive_m2']['median'] == 12_000_000
    assert result['krw_per_target_unit'] is None


def get(query):
    reply = exchange(f'/api/p32/market-evidence?{query}', 18767, handler=InProcessHandler)
    return reply['status'], json.loads(base64.b64decode(reply['body']))


def test_http_reads_configured_snapshot_without_upstream_calls(monkeypatch, tmp_path):
    monkeypatch.delenv('P32_MARKET_SNAPSHOT', raising=False)
    assert get('site=unknown')[0] == 503
    assert get('site=unknown&site=again')[0] == 400
    assert get(urlencode({'site': '../../secrets'}))[0] == 400
    path = tmp_path / 'market.json'
    write_snapshot(path, {'schema_version': 1, 'sites': {'sample': {'indicators': {
        'resale_market': {'state': 'spatial_unavailable'},
        'occupancy': {'state': 'verified_match', 'candidates': [{'estimated_units': 1445}]},
    }}}})
    monkeypatch.setenv('P32_MARKET_SNAPSHOT', str(path))
    assert get('site=unknown')[0] == 404
    status, data = get('site=sample')
    assert status == 200 and data['schema_version'] == 1
    assert data['indicators']['resale_market']['state'] == 'spatial_unavailable'
    assert data['indicators']['occupancy']['candidates'][0]['estimated_units'] == 1445
    write_snapshot(path, {'schema_version': 1, 'sites': {'sample': ['corrupt']}})
    assert get('site=sample')[0] == 503
    write_snapshot(path, {'schema_version': 1, 'sites': {'sample': {
        'schema_version': 9, 'indicators': {},
    }}})
    assert get('site=sample')[1]['schema_version'] == 1


def test_reb_address_recovery_requires_matching_main_lot_and_land_kind():
    source = '4121010100107880000'
    assert reb_address_lot(source, '경기도 광명시 광명동 788-1') == '4121010100107880001'
    assert reb_address_lot(source, '경기도 광명시 광명동 789-1') == source
    assert reb_address_lot(source, '경기도 광명시 광명동 산 788-1') == source
    assert reb_address_lot('4121010100107880002', '경기도 광명시 광명동 788-1') == '4121010100107880002'
    assert lot_pnu({'sggCd': '4121', 'umdCd': '010101', 'landCd': '1',
                    'bonbun': '0788', 'bubun': '0001'}) is None


def test_official_history_keeps_location_and_date_constraints():
    pnu = '4121010400113780000'
    entry = {'pnu': pnu, 'reb_id': 'one', 'names': ['new'], 'roads': ['road 1'],
             'approval_year': 2011, 'name_history': [(2026, 'old', 'new')]}
    row = {'pnu': pnu, 'transaction_complex_id': 'separate', 'name': 'Old',
           'road': 'road 1', 'year': 2011, 'date': date(2025, 1, 3)}
    index = candidate_index([entry])
    assert match_complex(row, index) == ('reb_historical_name_match', 'one')
    assert match_complex({**row, 'road': 'road 2'}, index)[1] is None
    assert match_complex({**row, 'date': date(2027, 1, 3)}, index)[1] is None
    ambiguous = candidate_index([entry, {**entry, 'reb_id': 'two'}])
    assert match_complex(row, ambiguous)[0] == 'ambiguous'


def test_malformed_price_does_not_become_valid_won_amount():
    raw = {'dealYear': '2026', 'dealMonth': '8', 'dealDay': '1', 'buildYear': '2015',
           'excluUseAr': '80', 'dealAmount': '9,60,00'}
    assert normalize_transaction(raw) is None
    assert normalize_transaction({**raw, 'dealAmount': None}) is None
    assert normalize_transaction({**raw, 'dealAmount': '96000'})['price_per_m2'] == Decimal('12000000')


def test_recorded_competition_with_no_pages_is_unavailable():
    endpoint = applyhome.GENERAL_COMPETITION
    filters = applyhome.eq('HOUSE_MANAGE_NO', PAIR[0]) | applyhome.eq('PBLANC_NO', PAIR[1])
    selected, history, failed = demand_capture(
        {'attempt': {'endpoint': endpoint, 'filters': filters, 'complete': False, 'pages': []}},
        endpoint, PAIR,
    )
    assert selected is None
    assert history[0]['retrievals'] == []
    assert failed is True


def test_exploratory_housing_prices_preserve_complex_gate_and_units():
    from services.market_intelligence.housing_price import SCOPES, sample_stats

    area = Decimal('60')
    end = date(2026, 10, 31)
    rows = [{'reb_id': key, 'area': Decimal('50'), 'distance_m': 200,
             'date': date(2026, 10, 1), 'year': 2010, 'price_krw': 500_000_000,
             'price_per_m2': Decimal('10000000')} for key in ('a', 'b', 'c')]
    limited = sample_stats(rows[:2], area, end, SCOPES['relaxed'])
    assert limited['state'] == 'insufficient_sample'
    assert limited['normalized_price_distribution_krw'] is None
    assert limited['observed_transaction_price_krw']['median'] == 500_000_000
    result = sample_stats(rows, area, end, SCOPES['relaxed'])
    assert result['normalized_price_distribution_krw']['median'] == 600_000_000
    assert result['complex_balanced_distribution_krw']['median'] == 600_000_000
    assert result['distance_area_age_recency_weighted_median_krw'] == 600_000_000


def test_http_hypothetical_area_is_additive_and_does_not_touch_finance(monkeypatch, tmp_path):
    path = tmp_path / 'market.json'
    basis = {'distribution_krw_per_exclusive_m2': {'q1': 8000000, 'median': 10000000, 'q3': 11000000}}
    market = {'windows': [{'krw_per_target_unit': None}],
              'exploratory_housing_prices': {'indicative_basis': basis}}
    finance = {'automatic_application': False, 'status': 'evidence_only'}
    write_snapshot(path, {'schema_version': 1, 'sites': {'sample': {
        'indicators': {'resale_market': market}, 'finance': finance,
    }}})
    monkeypatch.setenv('P32_MARKET_SNAPSHOT', str(path))
    status, response = get('site=sample&area_m2=59.5')
    assert status == 200
    result = response['indicators']['resale_market']
    assert result['hypothetical_housing_price']['state'] == 'hypothetical_scenario'
    assert result['hypothetical_housing_price']['price_distribution_krw']['median'] == 595_000_000
    assert result['windows'] == market['windows'] and response['finance'] == finance
    assert get('site=sample')[1]['indicators']['resale_market'] == market
    for bad in ('NaN', '0', '501', '59&area_m2=60'):
        assert get('site=sample&area_m2=' + bad)[0] == 400


def test_range_diagnostics_age_boundaries_floor_matching_and_dominance():
    from services.market_intelligence.housing_review import range_diagnostics

    when = date(2026, 7, 1)
    area = Decimal(60)

    def rows(key, age, copies=1):
        return [{'date': when, 'year': when.year - age, 'area': area, 'reb_id': key,
                 'floor': str(floor), 'price_krw': price, 'price_per_m2': Decimal(price) / area}
                for _ in range(2 * copies) for floor, price in ((2, 600000000), (12, 660000000))]

    primary = rows('a', 5, 2) + rows('b', 6) + rows('c', 20)
    age_scope = primary + rows('d', 21)
    result = range_diagnostics(primary, age_scope, primary, primary, area)
    bands = result['building_age_at_contract_years']
    assert [bands[k]['transaction_count'] for k in ('0_5', '6_10', '11_20', '21_plus')] == [8, 4, 4, 4]
    assert all(x['transaction_weighted_krw'] is None for x in bands.values())
    assert result['floor']['complex_balanced_median_difference_pct'] == 10.0
    # Moving a high-floor trade into a different quarter must not create a matched stratum.
    split = [{**r, 'date': date(2026, 10, 1)} if r['floor'] == '12' else r for r in primary]
    assert range_diagnostics(split, age_scope, [], [], area)['floor']['complex_count'] == 0
    reduced = result['without_largest_complexes']
    assert reduced['excluded_complex_ids'] == ['a']
    assert reduced['complex_count'] == 2 and reduced['transaction_weighted_krw'] is None


def test_sale_benchmark_keeps_notice_and_market_definitions_separate():
    from services.market_intelligence.housing_review import sale_benchmark

    sample = {'complex_count': 3, 'transaction_count': 8,
              'normalized_price_distribution_krw': {'q1': 800, 'median': 1000, 'q3': 1100}}
    comparison = sale_benchmark(sample, 1200, '2026-11-18', '2026-10-31', 6)
    assert comparison['notice_relative_to_window'] == 'notice_after_window'
    assert comparison['contract_window'] == ['2026-05-01', '2026-10-31']
    assert comparison['announced_max_vs_resale_median_pct'] == 20
    assert comparison['announced_max_vs_resale_iqr'] == 'above'
    assert sale_benchmark({}, 1200, '2023-10-01', '2026-10-31', 24)['resale_normalized_krw'] is None
