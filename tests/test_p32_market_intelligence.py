from decimal import Decimal
import base64
import json
from urllib.parse import urlencode

from services.market_intelligence import applyhome
from services.market_intelligence.build import build
from services.market_intelligence.market import candidate_index, match_complex, normalize_transaction, summary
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
