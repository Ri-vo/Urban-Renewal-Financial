"""Serve a three-parcel synthetic Atlas fixture through the Review HTTP handler."""
import base64
from datetime import date
from http.client import HTTPResponse
from io import BytesIO
import json
from pathlib import Path
from http.server import ThreadingHTTPServer
import sys
from time import perf_counter
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from urllib.parse import urlencode
from urllib.request import urlopen
from zipfile import ZipFile

from shapely.geometry import box, mapping

from domain.site_parcel_membership import MembershipService
from services.review_ui.atlas_parcels import PILOT_BBOX, address_key, display_address, viewport_response
from services.review_ui.r8_membership import FileEvidenceRepository
from services.review_ui.server import Handler

EDITION = 'atlas-pilot-fixture-v1'
DATE = date(2026, 11, 18)
CANDIDATE = '1153010600101480001'
MEMBERSHIP_FIXTURE = Path(__file__).with_name('fixtures') / 'atlas_membership.json'
MEMBERSHIP_SHA = '1cc6b443eb50f54d2298726f3686bdb87b30dbdb71c3c373c16ef5758a764ff4'
CROSSING = '1153010600109110000'
MOUNTAIN = '1153010600209110000'
OUTSIDE = '1153010600109120000'
GYEONGGI = '4121010300101230004'
RELATED = '4121010300101230005'
GYEONGGI_EDITION = 'atlas-gyeonggi-fixture'
REVIEW_DATE = '2026-11-08'
FIXED_VIEWPORT = (126.857, 37.5031, 126.8588, 37.5041)
ROWS = {
    CANDIDATE: (box(126.85770, 37.50351, 126.85806, 37.50374), 'Synthetic candidate'),
    CROSSING: (box(126.85835, 37.50352, 126.85893, 37.50372), 'Synthetic edge parcel'),
    OUTSIDE: (box(126.85926, 37.50351, 126.85958, 37.50378), 'Synthetic moved parcel'),
}
ADDRESS_ROWS = {
    CANDIDATE: (ROWS[CANDIDATE][0], '서울특별시 구로구 고척동 148-1'),
    CROSSING: (ROWS[CROSSING][0], '서울특별시 구로구 고척동 911'),
    MOUNTAIN: (box(126.86, 37.5042, 126.8603, 37.5045), '서울특별시 구로구 고척동 911'),
    GYEONGGI: (box(126.8694, 37.4731, 126.8696, 37.4733), '경기도 광명시 하안동 123-4'),
    '4121010200102220001': (box(126.8685, 37.4785, 126.8705, 37.4815), '경기도 광명시 철산동 222-1'),
    RELATED: (box(126.8696, 37.4731, 126.8698, 37.4733), '경기도 광명시 하안동 123-5'),
}


def parcel_feature(pnu, geom, address):
    return {'type': 'Feature', 'geometry': mapping(geom), 'properties': {
        'pnu': pnu, 'address': display_address(pnu, address), 'region': pnu[:2],
        'source_edition': EDITION if pnu.startswith('11') else GYEONGGI_EDITION,
        'reference_date': REVIEW_DATE, 'geometry_area_m2': '98.25', 'map_area_m2': 98.25,
    }}


def write_synthetic_extract(path):
    """Generate geometry only for isolated tests, not product defaults."""
    features = [parcel_feature(pnu, geom, address)
                for pnu, (geom, address) in ADDRESS_ROWS.items()]
    Path(path).write_text(json.dumps({
        'type': 'FeatureCollection', 'features': features,
    }), encoding='utf-8')
    return Path(path)


def synthetic_membership_repository():
    return FileEvidenceRepository.synthetic(MEMBERSHIP_FIXTURE, MEMBERSHIP_SHA)


class FixtureInventory:
    inventory_mode = 'synthetic'

    def candidates(self, pnus):
        return [(EDITION, DATE, pnu, mapping(geometry)) for pnu, (geometry, _) in ROWS.items()
                if pnu in pnus]

    def viewport(self, bounds, limit):
        area, coverage = box(*bounds), box(*PILOT_BBOX)
        status = 'full' if coverage.covers(area) else 'partial' if coverage.intersects(area) else 'outside'
        features = [
            {'type': 'Feature', 'properties': {'pnu': pnu, 'address': address, 'map_area_m2': 98.25}, 'geometry': mapping(geom)}
            for pnu, (geom, address) in ROWS.items() if status != 'outside' and geom.intersects(area)
        ]
        gyeonggi = [parcel_feature(pnu, geom, address) for pnu, (geom, address) in ADDRESS_ROWS.items()
                    if pnu.startswith('41') and geom.intersects(area)]
        if gyeonggi:
            sources = [{'region': '41', 'source_edition': GYEONGGI_EDITION, 'reference_date': REVIEW_DATE}]
            return gyeonggi[:limit], 'unknown', sources
        sources = [{'region': '11', 'source_edition': EDITION, 'reference_date': DATE.isoformat()}]
        return features[:limit], status, sources

    def find_parcels(self, *, pnus=(), lot=None, related=(), limit):
        addresses = [address_key(value) for value in ([lot] if lot else related)]
        return [parcel_feature(pnu, geom, address) for pnu, (geom, address) in ADDRESS_ROWS.items()
                if pnu in pnus or any(kind == pnu[10] and (address == value or address.endswith(' ' + value))
                                      for value, kind in addresses)][:limit]


class FixtureHandler(Handler):
    def atlas_inventory(self):
        return FixtureInventory()

    def atlas_membership(self):
        return MembershipService(synthetic_membership_repository())

    def atlas_address_search(self, keyword, page=1):
        if keyword.endswith('예시로 99'):
            raise TimeoutError('synthetic timeout')
        if keyword.endswith('예시로 98'):
            return {'results': {'common': {'errorCode': 'E0002'}}}
        # Candidate fields from the MOIS variants capture. Inventory geometry is synthetic.
        captures = {
            '경인로430': [('서울특별시 구로구 경인로 430 (고척동)', '서울특별시 구로구 고척동 63-6 고척스카이돔', '1153010600', '63', '6')],
            '시청로20': [
                ('경기도 광명시 시청로 20 (철산동)', '경기도 광명시 철산동 222-1 광명시청', '4121010200', '222', '1'),
                ('경기도 광명시 시청로28번길 20 (철산동)', '경기도 광명시 철산동 229-2', '4121010200', '229', '2'),
            ],
            '시청로22': [('경기도 광명시 시청로28번길 22 (철산동)', '경기도 광명시 철산동 229-1', '4121010200', '229', '1')],
            '가화로1030-39': [('경기도 가평군 북면 가화로 1030-39', '경기도 가평군 북면 목동리 913-4 북면행정복지센터', '4182035021', '913', '4')],
        }
        address_key_text = keyword.replace(' ', '')
        rows = [dict(roadAddr=road, jibunAddr=lot, admCd=code, mtYn='0', lnbrMnnm=main, lnbrSlno=sub)
                for suffix, items in captures.items() if address_key_text.endswith(suffix)
                for road, lot, code, main, sub in items]
        return {'results': {'common': {'errorCode': '0', 'totalCount': str(len(rows)), 'currentPage': page, 'countPerPage': 20}, 'juso': rows}}



class InProcessHandler(FixtureHandler):
    def setup(self):
        self.rfile, self.wfile = self.request

    def finish(self):
        pass

    def log_message(self, *args):
        pass


class ResponseSocket:
    def __init__(self, stream):
        self.stream = stream

    def makefile(self, *_args):
        return self.stream


def exchange(path, port, *, handler=InProcessHandler):
    request = BytesIO(f'GET {path} HTTP/1.0\r\n\r\n'.encode('ascii'))
    output = BytesIO()
    start = perf_counter()
    handler((request, output), ('127.0.0.1', 0), SimpleNamespace(server_port=port))
    duration = (perf_counter() - start) * 1_000
    output.seek(0)
    response = HTTPResponse(ResponseSocket(output))
    response.begin()
    data = response.read()
    return dict(status=response.status, headers=dict(response.getheaders()),
                body=base64.b64encode(data).decode(), handler_ms=duration)


def extraction_check():
    from pyproj import CRS
    import shapefile
    from shapely import orient_polygons
    from tools.import_atlas_parcels import SEOUL_DISTRICTS, extract

    with TemporaryDirectory() as folder:
        base = Path(folder) / 'fixture'
        with shapefile.Writer(str(base), shapeType=shapefile.POLYGON) as writer:
            writer.field('A1', 'C', 19)
            writer.field('A3', 'C', 50)
            for pnu, (geom, address) in ROWS.items():
                writer.poly([list(orient_polygons(geom, exterior_cw=True).exterior.coords)])
                writer.record(pnu, address)
            # Province coverage sentinels are all outside the extraction bbox.
            for district in sorted(SEOUL_DISTRICTS - {'11530'}):
                writer.poly([list(orient_polygons(box(127.05, 37.6, 127.06, 37.61),
                                                  exterior_cw=True).exterior.coords)])
                writer.record(district + '00000' + '1' + '0001' + '0000', 'Synthetic district')
        base.with_suffix('.prj').write_text(CRS.from_epsg(4326).to_wkt(), encoding='utf8')
        source = base.with_suffix('.zip')
        with ZipFile(source, 'w') as archive:
            for suffix in ('.dbf', '.shp', '.shx', '.prj'):
                part = base.with_suffix(suffix)
                archive.write(part, part.name)
        parcels = extract(source, FIXED_VIEWPORT, 'A1', ['A3'], 'utf8')
    assert [(pnu, address) for pnu, address, _ in parcels] == [
        (pnu, ROWS[pnu][1]) for pnu in (CANDIDATE, CROSSING)
    ]


def check(port, *, in_process=False):
    extraction_check()
    query = ','.join(map(str, FIXED_VIEWPORT))
    path = f'/api/atlas/parcels?bbox={query}&zoom=17'
    if in_process:
        result = exchange(path, port)
        assert result['status'] == 200
        reply = json.loads(base64.b64decode(result['body']))
    else:
        with urlopen(f'http://127.0.0.1:{port}{path}', timeout=5) as response:
            reply = json.load(response)
    expected = {CANDIDATE, CROSSING}
    assert reply['coverage'] == 'full' and reply['state'] == 'ok'
    assert reply['source_edition'] == EDITION
    assert {feature['properties']['pnu'] for feature in reply['features']} == expected
    multi_edition_check()
    address_capacity_check(port)
    print(f'{EDITION} bbox={query}: inside={CANDIDATE}, crossing={CROSSING}, outside={OUTSIDE} omitted')


def multi_edition_check():
    sources = [
        {'region': '11', 'source_edition': 'seoul-test', 'reference_date': '2026-11-18'},
        {'region': '41', 'source_edition': 'gyeonggi-test', 'reference_date': '2026-11-17'},
    ]
    pnus = [CANDIDATE, '4121010100100650003']
    features = [
        {'type': 'Feature', 'geometry': mapping(ROWS[CANDIDATE][0]),
         'properties': {'pnu': pnu, 'address': None, **source}}
        for pnu, source in zip(pnus, sources, strict=True)
    ]
    inventory = SimpleNamespace(viewport=lambda bounds, limit: (features[:limit], 'unknown', sources))
    status, reply = viewport_response(inventory, FIXED_VIEWPORT, 24)
    assert status == 200 and reply['state'] == 'ok' and reply['coverage'] == 'unknown'
    assert reply['sources'] == sources and reply['source_edition'] is None and reply['reference_date'] is None
    assert [feature['properties']['pnu'] for feature in reply['features']] == pnus


def address_capacity_check(port):
    def get(route, **params):
        reply = exchange('/api/atlas/' + route + '?' + urlencode(params), port)
        return reply['status'], json.loads(base64.b64decode(reply['body']))

    for query, expected in [
        ('경인로430', '1153010600100630006'),
        ('시청로20', '4121010200102220001'),
        ('가화로1030-39', '4182035021109130004'),
    ]:
        status, reply = get('address-search', q=query)
        assert status == 200 and reply['state'] == 'candidates' and reply['features'] == []
        assert reply['candidates'][0]['pnu'] == expected
    _, reply = get('address-search', q='경기 광명시 시청로 22')
    assert reply['candidates'][0]['different_road']
    _, reply = get('address-search', q='경기 광명시 시청로 20')
    assert [row['pnu'] for row in reply['candidates']] == ['4121010200102220001', '4121010200102290002']
    for params, expected in [
        ({'pnu': '4121010200102220001'}, ['4121010200102220001']),
        ({'pnu': '4121010200102290002'}, []),
        ({'q': '서울 구로구 고척동 148-1'}, [CANDIDATE]),
        ({'q': '고척동 산 911'}, [MOUNTAIN]),
    ]:
        status, reply = get('address-search', **params)
        assert status == 200 and [row['properties']['pnu'] for row in reply['features']] == expected
    for number, state in [(25, 'unmatched'), (99, 'address_retryable'), (98, 'address_service_unavailable')]:
        assert get('address-search', q=f'경기도 광명시 예시로 {number}')[1]['state'] == state
    assert get('parcel-details', pnu=GYEONGGI, edition=EDITION)[0] == 409
    print('Atlas address fixture passed')


if __name__ == '__main__':
    port = int(sys.argv[2])
    if sys.argv[1] == 'check':
        check(port, in_process='--in-process' in sys.argv)
    elif sys.argv[1] == 'stdio':
        for line in sys.stdin:
            print(json.dumps(exchange(json.loads(line), port)), flush=True)
    elif sys.argv[1] == 'serve':
        ThreadingHTTPServer(('127.0.0.1', port), FixtureHandler).serve_forever()
