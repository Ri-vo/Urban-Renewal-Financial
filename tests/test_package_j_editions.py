"""Package J lifecycle through Review HTTP against a disposable PostGIS database."""
import csv
from hashlib import sha256
import io
import json
import os
import time
from urllib.parse import urlencode

import psycopg
from psycopg.types.json import Jsonb
import pytest

from services.review_ui.atlas_catalog import ROOT, R6, _source_catalog
from services.review_ui.evidence_packets import R6_MANIFEST, R6_REVIEW
from services.source_geo.edition_refs import Exact, scoped_editions, resolve_planning_edition, Active
from services.source_geo.edition_validation import MARKET_MEMBERS, validate_dataset
from services.source_geo.ingest import ingest_catalog
from services.source_geo.planning_editions import activate, rollback
from tests.test_bf1_rebinding import call, command, server, session_path


def _artifact(tmp_path, legacy, rows):
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer)
    writer.writerow(R6.FIELDS)
    writer.writerows([[row[key] for key in R6.FIELDS] for row in rows])
    raw = buffer.getvalue().encode('cp949')
    path = tmp_path / 'alternative.csv'
    path.write_bytes(raw)
    return path, dict(legacy, sha256=sha256(raw).hexdigest(), bytes=len(raw))


def _spatial(db, scope, edition, area, pnu):
    layer, region = scope.split(':')
    source = ('ald002' if layer == 'parcel' else 'ald010') + ':' + region
    sha = sha256(edition.encode()).hexdigest()
    snapshot = source + ':' + sha
    db.execute("""INSERT INTO evidence.source_snapshots(snapshot_id,source_id,sha256,status,metadata)
        VALUES (%s,%s,%s,'observed',%s)""",
               (snapshot, source, sha, Jsonb({'edition': edition, 'validated_import': {'shards': {'sample': 1}}})))
    db.execute(f'INSERT INTO geo.{layer}_editions VALUES (%s,%s,%s,5186,%s)',
               (edition, snapshot, sha, Jsonb({'region': region})))
    geom = 'public.ST_Transform(public.ST_MakeEnvelope(126.977,37.566,126.978,37.567,4326),5186)'
    if layer == 'parcel':
        db.execute(f"INSERT INTO geo.parcels VALUES (%s,%s,'sample',1,%s,%s,'{{}}',{geom})",
                   (edition, pnu, '서울특별시 종로구 종로1가 45', area))
    else:
        db.execute(f"INSERT INTO geo.buildings VALUES (%s,'sample',1,NULL,%s,'{{}}',{geom})", (edition, pnu))
    validate_dataset(db, scope, snapshot, None)
    return snapshot


def _market(db, tmp_path, tag, price):
    members = {}
    for kind, (source, _) in MARKET_MEMBERS.items():
        sha = sha256((tag + kind).encode()).hexdigest()
        sid = source + ':' + sha
        db.execute("INSERT INTO evidence.source_snapshots(snapshot_id,source_id,sha256,status) VALUES (%s,%s,%s,'observed')",
                   (sid, source, sha))
        members[kind] = sid
    db.execute("""INSERT INTO market.apartment_transactions
          (snapshot_id,page_key,row_ordinal,apt_seq,contract_date,exclusive_area_m2,price_krw,cancelled,status,attributes,district_code,build_year)
          VALUES (%s,'sample',1,'code','2026-01-10',75,%s,false,'observed',%s,'11110',2003)""",
               (members['transactions'], price, Jsonb({'raw': {
                   'dealingGbn': '중개거래', 'sggCd': '11110', 'umdCd': '10100',
                   'landCd': '1', 'bonbun': '0045', 'bubun': '0000',
               }})))
    db.execute("""INSERT INTO evidence.source_records VALUES (%s,'page:sample','sample','observed',%s)""",
               (members['transactions'], Jsonb({'district':'11110','contract_month':'202601','outcome':'success'})))
    db.execute("INSERT INTO market.apartment_complexes VALUES (%s,'reb','code','sample',NULL,'observed','{}')",
               (members['complexes'],))
    db.execute("INSERT INTO market.sale_announcements VALUES (%s,'1','2','2026-01-01','observed','{}')", (members['supply'],))
    db.execute("INSERT INTO market.housing_models VALUES (%s,'1','2','3',75,'observed','{}')", (members['housing_models'],))
    db.execute("INSERT INTO market.subscription_competition VALUES (%s,'1','2','4','3','general',NULL,NULL,'observed','{}')",
               (members['competition'],))
    db.execute("INSERT INTO market.occupancy_records VALUES (%s,1,'sample','2027-01-01','observed','{}')", (members['occupancy'],))
    document = {'members': members, 'counts': dict.fromkeys(members, 1), 'districts': {'11110': '서울특별시 종로구'},
                'district_months': {'11110': ['202601']}}
    path = tmp_path / f'market-{tag}.json'
    path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf8')
    bundle = 'urf:market-bundle:' + sha256(path.read_bytes()).hexdigest()
    validate_dataset(db, 'market', bundle, path)
    return bundle, members


def test_scoped_editions_http(server, monkeypatch, tmp_path):
    dsn = os.environ.get('URF_PACKAGE_J_DSN')
    if not dsn:
        pytest.skip('requires migrated, disposable urf_package_j_test PostGIS')
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', dsn)
    monkeypatch.delenv('URF_IDENTIFICATION_SNAPSHOT_FILE', raising=False)
    manifest, source, records = _source_catalog()
    with psycopg.connect(dsn, autocommit=True) as db:
        assert db.execute('SELECT current_database()').fetchone() == ('urf_package_j_test',)
        legacy = ingest_catalog(db, ROOT / 'raw/molit.csv', source)['snapshot_id']
        # Use exact pinned JSON bytes even on a Windows CRLF checkout.
        with db.transaction():
            for identity, name in [(R6_MANIFEST, 'source_manifest.json'), (R6_REVIEW, 'review_evidence.json')]:
                document = (ROOT / name).read_bytes()
                if sha256(document).hexdigest() != identity[1]:
                    document = document.replace(b'\r\n', b'\n')
                assert sha256(document).hexdigest() == identity[1]
                sid = ':'.join(identity)
                db.execute("INSERT INTO evidence.source_snapshots(snapshot_id,source_id,sha256,status) VALUES (%s,%s,%s,'observed')",
                           (sid, *identity))
                db.execute("INSERT INTO evidence.source_records VALUES (%s,'document',%s,'observed',%s)",
                           (sid, identity[0], Jsonb({'text': document.decode('utf8')})))
            for item in manifest:
                if item['file'] != 'molit.csv':
                    family = 'r6:source:' + item['file']
                    db.execute("INSERT INTO evidence.source_snapshots(snapshot_id,source_id,sha256,status) VALUES (%s,%s,%s,'observed')",
                               (family + ':' + item['sha256'], family, item['sha256']))
        assert validate_dataset(db, 'catalog', legacy, ROOT / 'raw/molit.csv')['count'] == 1566
        activate(db, legacy, scope='catalog')
        assert call(server, '/api/atlas/catalog')['total_snapshot_records'] == 1566
        prior_catalog_id = legacy + ':2'
        old_path = '/api/review/project-source?' + urlencode({'catalog_id': prior_catalog_id})
        old = call(server, old_path)['response']
        simulation = command(server, call(server, '/api/x1/sessions', {'case':'synthetic'}, status=201), 'calculate')
        extra = dict(records[0]['raw'])
        extra.update(zip(R6.FIELDS[:3], ['서울특별시','종로구','종로1가45번지일대']))
        artifact, provenance = _artifact(tmp_path, source, [records[2]['raw'], records[0]['raw'], extra])
        new = ingest_catalog(db, artifact, provenance)['snapshot_id']
        with pytest.raises(ValueError, match='not_validated'):
            activate(db, new, scope='catalog')
        with pytest.raises(ValueError, match='snapshot_artifact_mismatch'):
            validate_dataset(db, 'catalog', new, ROOT / 'raw/molit.csv')
        validate_dataset(db, 'catalog', new, artifact)
        pnu = '1111010100100450000'
        # The historical regional pins remain exact during staged rollout.
        from services.review_ui.source_geo_postgres import PARCEL_EDITIONS, BUILDING_EDITIONS
        for layer, pins in [('parcel', PARCEL_EDITIONS), ('building', BUILDING_EDITIONS)]:
            for edition, digest in pins.items():
                db.execute(f'INSERT INTO geo.{layer}_editions VALUES (%s,%s,%s,5186,%s)',
                           (edition, 'test:' + digest, digest, Jsonb({'region': edition.split('_')[2]})))
        first_parcel = _spatial(db, 'parcel:11', 'J-서울-A', 100, pnu)
        second_parcel = _spatial(db, 'parcel:11', 'J-서울-B', 200, pnu)
        building = _spatial(db, 'building:11', 'J-building', None, pnu)
        activate(db, first_parcel, scope='parcel:11')
        activate(db, building, scope='building:11')
        market_a, members_a = _market(db, tmp_path, 'A', 100_000_000)
        market_b, members_b = _market(db, tmp_path, 'B', 200_000_000)
        activate(db, market_a, scope='market')
        planning = resolve_planning_edition(db, selection=Active())
        with psycopg.connect(dsn) as reader:
            reader.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            assert scoped_editions(reader, ('catalog',))['catalog'][0].edition_id == legacy
            activate(db, new, scope='catalog')
            assert scoped_editions(reader, ('catalog',))['catalog'][0].edition_id == legacy
        begin = time.perf_counter()
        active = call(server, '/api/atlas/catalog?page_size=2')
        print('catalog_http_ms', round((time.perf_counter()-begin)*1000, 1))
        assert active['total_snapshot_records'] == 3
        assert active['records'][0]['raw_fields'] == records[2]['raw']
        assert active['records'][1]['catalog_id'] == new + ':3'
        assert active['records'][1]['verification'] == 'unverified'
        assert call(server, '/api/atlas/catalog?page=2&page_size=2&edition=' + new)['records'][0]['raw_fields'] == extra
        current_path = '/api/review/project-source?catalog_id=' + new + ':4'
        first_links = call(server, current_path)['response']['project_review']['identification']
        assert first_links['state'] == 'ready'
        assert call(server, current_path)['response']['project_review']['identification'] == first_links
        digest = 'a' * 64
        contract_source = 'kind:package-j-test'
        contract_snapshot = contract_source + ':' + digest
        db.execute("INSERT INTO evidence.source_snapshots(snapshot_id,source_id,sha256,status) VALUES (%s,%s,%s,'observed')",
                   (contract_snapshot, contract_source, digest))
        db.execute("INSERT INTO evidence.contract_disclosures VALUES (%s,'1',NULL,NULL,%s,NULL,'observed','{}')",
                   (contract_snapshot, extra['구역명칭']))
        refreshed = call(server, current_path)['response']['project_review']['identification']
        assert refreshed['dependency_revision'] > first_links['dependency_revision']
        assert any(row['edition'] == contract_snapshot for row in refreshed['relationships'])
        assert call(server, old_path)['response']['snapshot_id'] == old['snapshot_id']
        assert call(server, session_path(simulation))['view'] == simulation['view']
        assert call(server, '/api/atlas/projects')['projects'][0]['location']['parcel_edition'] == 'J-서울-A'
        assert call(server, '/api/atlas/spatial-summary?pnu=' + pnu)['parcel_area_m2'] == 100
        activate(db, second_parcel, scope='parcel:11')
        assert call(server, '/api/atlas/spatial-summary?pnu=' + pnu)['parcel_area_m2'] == 200
        assert call(server, '/api/atlas/spatial-summary?pnu=4911010100100010000')['missing_pnus']
        path = '/api/p32/geographic-market?' + urlencode({'region':'서울특별시 종로구'})
        assert call(server, path)['sources']['transactions']['edition_id'] == members_a['transactions']
        activate(db, market_b, scope='market')
        selected = call(server, path)
        assert selected['sources']['transactions']['edition_id'] == members_b['transactions']
        assert selected['analysis']['district_months'] == {'11110': 1}
        assert selected['analysis']['observations'][0]['price_krw'] == 200_000_000
        around = call(server, '/api/p32/geographic-market?' + urlencode({'point':'126.9775,37.5665','scope':'primary'}))
        assert around['analysis']['observations'][0]['parcel_edition'] == 'J-서울-B'
        assert scoped_editions(db, ('catalog',), selection=Exact(legacy))['catalog'][0].edition_id == legacy
        assert resolve_planning_edition(db, selection=Active()) == planning
        assert rollback(db, scope='parcel:11') == first_parcel
        assert rollback(db, scope='market') == market_a
        assert rollback(db, scope='catalog') == legacy
        assert call(server, '/api/atlas/catalog')['total_snapshot_records'] == 1566
        assert call(server, '/api/atlas/catalog?edition=' + new)['total_snapshot_records'] == 3
        assert call(server, old_path)['response']['snapshot_id'] == old['snapshot_id']
