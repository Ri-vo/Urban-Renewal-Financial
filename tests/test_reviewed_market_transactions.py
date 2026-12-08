import json
import sys
from types import SimpleNamespace
from xml.etree import ElementTree

import pytest

from services.market_intelligence import geographic
from services.source_geo import market_ingest
from services.source_geo.edition_validation import MARKET_MEMBERS, _market
from services.source_geo.market_transaction_source import ENDPOINT, SOURCE, UNITS, reviewed_transactions


@pytest.fixture
def captured(tmp_path):
    manifest = tmp_path / 'manifest.json'
    scope = tmp_path / 'scope.json'
    raw = {'aptSeq': '11110-1', 'sggCd': '11110', 'dealYear': '2026', 'dealMonth': '11',
           'dealDay': '9', 'excluUseAr': '84.50', 'dealAmount': '90,000', 'buildYear': '2010',
           'cdealType': '', 'cdealDay': ''}
    acquired = '2026-12-02T00:00:00+00:00'

    def capture_page(month, number, total, rows):
        path = tmp_path / f'11110-{month}-{number}.xml'
        document = ElementTree.fromstring(f'<response><header><resultCode>000</resultCode></header>'
            f'<body><items/><pageNo>{number}</pageNo><numOfRows>1</numOfRows>'
            f'<totalCount>{total}</totalCount></body></response>')
        for row in rows:
            item = ElementTree.SubElement(document.find('body/items'), 'item')
            for key, value in row.items():
                ElementTree.SubElement(item, key).text = value
        path.write_bytes(ElementTree.tostring(document))
        digest = market_ingest.file_hash(path)
        return dict(params={'LAWD_CD': '11110', 'DEAL_YMD': month, 'pageNo': str(number), 'numOfRows': '1'},
                    saved_path=path.name, saved_sha256=digest, response_sha256=digest,
                    source=SOURCE, endpoint=ENDPOINT, kind='rest', retrieved_at=acquired,
                    outcome='success' if rows else 'empty', http_status=200, service_code='000',
                    total_count=total, record_count=len(rows))

    def save(change=None, *, units=UNITS):
        groups = [
            dict(district='11110', month='202611', complete=True, pages=[
                capture_page('202611', 1, 2, [raw]),
                capture_page('202611', 2, 2, [{**raw, 'cdealType': 'O'}]),
            ]),
            dict(district='11110', month='202612', complete=True, pages=[capture_page('202612', 1, 0, [])]),
        ]
        if change:
            change(groups, raw, capture_page)
        manifest.write_text(json.dumps({'source': SOURCE, 'completed_utc': acquired, 'groups': groups}), encoding='utf8')
        scope.write_text(json.dumps({'source': SOURCE, 'units': units, 'district_months': {'11110': ['202611', '202612']},
                                     'manifest_sha256': market_ingest.file_hash(manifest)}), encoding='utf8')
        return manifest, scope

    return save


def test_reviewed_cli_accepts_new_counts_but_replay_stays_pinned(captured, monkeypatch, capsys):
    manifest, scope = captured()
    with pytest.raises(ValueError, match='transaction capture scope mismatch'):
        market_ingest.retained_manifest(manifest.parent)
    monkeypatch.setattr(sys, 'argv', ['market_ingest', '--transaction-manifest', str(manifest),
        '--transaction-scope', str(scope), '--checkpoint', str(manifest.parent / 'checkpoint.json'),
        '--report', str(manifest.parent / 'report.json'), '--preflight'])
    market_ingest.main()
    report = json.loads(capsys.readouterr().out)['transactions']
    assert report['source_rows'] == 2 and report['page_evidence_rows'] == 3
    assert report['district_months'] == {'11110': ['202611', '202612']}

    source = reviewed_transactions(manifest, scope)
    rows = list(market_ingest.generated('transactions', source, 'edition'))
    assert [(r[1], r[6], r[7], r[-1]) for r in rows] == [
        ('11110:202611:1', 900_000_000, False, 'unknown'),
        ('11110:202611:2', 900_000_000, True, 'unknown'),
    ]
    evidence = list(market_ingest.generated('page_evidence', source, 'edition'))
    assert evidence[-1][-1].obj['outcome'] == 'empty'
    assert evidence[-1][-1].obj['row_count'] == 0


@pytest.mark.parametrize(('change', 'error'), [
    (lambda groups, *_: groups.pop(), 'district-months missing'),
    (lambda groups, *_: groups.append(groups[0]), 'duplicate or incomplete'),
    (lambda groups, *_: groups[0]['pages'].pop(), 'pages missing'),
    (lambda groups, *_: groups[0]['pages'][1].update(saved_path=groups[0]['pages'][0]['saved_path']),
     'page identity'),
    (lambda groups, *_: groups[0]['pages'][0].update(http_status=503), 'provider response failed'),
    (lambda groups, raw, page: groups[0]['pages'].__setitem__(0, page('202611', 1, 2, [{**raw, 'dealMonth': '10'}])),
     'outside reviewed district-month'),
    (lambda groups, raw, page: groups[0]['pages'].__setitem__(0, page('202611', 1, 2, [{**raw, 'excluUseAr': 'NaN'}])),
     'invalid transaction schema'),
])
def test_new_capture_refuses_invalid_source(captured, change, error):
    with pytest.raises(ValueError, match=error):
        reviewed_transactions(*captured(change))


def test_new_capture_refuses_wrong_units_and_changed_bytes(captured):
    with pytest.raises(ValueError, match='units'):
        reviewed_transactions(*captured(units={**UNITS, 'dealAmount': 'KRW'}))
    manifest, scope = captured()
    page = manifest.parent / '11110-202611-1.xml'
    page.write_bytes(page.read_bytes() + b' ')
    with pytest.raises(ValueError, match='page hash mismatch'):
        reviewed_transactions(manifest, scope)
    manifest.write_bytes(manifest.read_bytes() + b' ')
    with pytest.raises(ValueError, match='manifest hash mismatch'):
        reviewed_transactions(manifest, scope)


def test_reviewed_market_bundle_and_read_coverage_require_empty_page_evidence(captured):
    source = reviewed_transactions(*captured())
    members = {key: f'{provider}:{"a" * 64}' for key, (provider, _) in MARKET_MEMBERS.items()}
    counts = {key: 2 if key == 'transactions' else 1 for key in members}
    manifest = dict(members=members, counts=counts, districts={'11110': '서울특별시 종로구'},
                    district_months=source['meta']['district_months'])

    def query(sql, params):
        if sql.startswith('SELECT source_id'):
            provider, digest = params[0].rsplit(':', 1)
            return [(provider, digest, 'observed', source['meta'] if params[0] == members['transactions'] else {})]
        if 'SELECT count(*) FROM market.' in sql:
            return [(2 if params[0] == members['transactions'] else 1,)]
        if 'FROM evidence.source_records' in sql:
            assert "IN ('success','empty')" in sql
            return [(page_count,)] if 'count(*)' in sql else [('11110', '202611'), ('11110', '202612')]
        assert 'NOT EXISTS' in sql
        return []

    db = SimpleNamespace(execute=lambda sql, params: SimpleNamespace(
        fetchone=lambda: next(iter(query(sql, params)), None), fetchall=lambda: query(sql, params)))
    page_count = 3
    assert _market(db, json.dumps(manifest)) == manifest
    assert geographic.coverage_for(db, members['transactions'], ['11110']) == (
        {'11110': {'202611', '202612'}}, '202612')
    page_count = 2
    with pytest.raises(ValueError, match='reviewed_market_transactions_incomplete'):
        _market(db, json.dumps(manifest))
