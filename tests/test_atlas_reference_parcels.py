
from types import SimpleNamespace
from urllib.parse import urlencode

from shapely.geometry import Polygon, box, mapping

from domain.site_parcel_membership import MembershipService
from services.review_ui.atlas_reference_parcels import PARCEL_LIMIT, intersect, query, reviewed_reference

AREA = box(126.85, 37.50, 126.86, 37.51)
REF = 'vworld-ned:' + 'a' * 64
VERSION = 'b' * 64
EDITION = 'test-edition'
SOURCE = {'region': '11', 'source_edition': EDITION}


def boundary(ref=REF, version=VERSION, geometry=AREA, **details):
    return {'type': 'Feature', 'geometry': mapping(geometry), 'properties': {
        'boundary_id': ref, 'source_version': version, 'linked_site_id': None, **details,
    }}


def parcel(main, geometry, edition=EDITION):
    return {'type': 'Feature', 'geometry': mapping(geometry), 'properties': {
        'pnu': f'11530106001{main:04}0000', 'source_edition': edition, 'region': '11', 'address': None,
    }}


def calculate(boundary, parcels, *, coverage='full', sources=(SOURCE,), state='ok'):
    return intersect(boundary, {'observation': 'synthetic'},
                     lambda: SimpleNamespace(viewport=lambda *_: (parcels, coverage, sources)),
                     MembershipService(None), boundary_state=state, association={'state': 'unbound'})


def test_projected_areas_touch_disjoint_invalid_and_deterministic_set():
    shell = list(AREA.exterior.coords)
    hole = list(box(126.853, 37.503, 126.857, 37.507).exterior.coords)
    ref = boundary(geometry=Polygon(shell, [hole]))
    rows = [
        parcel(1, box(126.851, 37.501, 126.852, 37.502)),
        parcel(2, box(126.849, 37.502, 126.851, 37.503)),
        parcel(3, box(126.849, 37.504, 126.850, 37.505)),
        parcel(4, box(126.854, 37.504, 126.855, 37.505)),
        parcel(5, box(126.851, 37.501, 126.852, 37.502), edition='stale'),
        parcel(6, Polygon([(126.85, 37.5), (126.86, 37.51), (126.86, 37.5), (126.85, 37.51)])),
    ]
    result = calculate(ref, rows)
    assert result['state'] == 'partial'
    assert [x['relation'] for x in result['intersections']] == [
        'positive_area', 'positive_area', 'touch_only', 'disjoint', 'invalid', 'invalid',
    ]
    full, split, *_ = result['intersections']
    assert full['parcel_fraction'] == 1 and 9500 < full['intersection_area_m2'] < 10000
    assert 0.49 < split['parcel_fraction'] < 0.51 and split['partial_parcel']
    assert result['official_membership_verified'] is False
    assert result['candidate_set_sha256'] == calculate(ref, list(reversed(rows)))['candidate_set_sha256']


def test_caps_duplicates_and_partial_coverage_cannot_publish_complete_evidence():
    row = parcel(1, AREA)
    assert calculate(boundary(), [row] * (PARCEL_LIMIT + 1))['state'] == 'parcel_limit'
    duplicate = calculate(boundary(), [row, row])
    assert duplicate['state'] == 'partial' and duplicate['candidate_pnus'] == []
    assert calculate(boundary(), [row], coverage='unknown')['state'] == 'partial'


def test_reference_version_and_site_identity_are_required():
    viewport = urlencode(dict(bbox='126.85,37.50,126.86,37.51', zoom=17, boundary_id=REF, source_version=VERSION))
    source = dict(state='ok', features=[boundary(version='c' * 64)])
    kwargs = dict(boundaries=lambda _: source, inventory=lambda: None, membership=MembershipService(None))
    assert query(viewport, **kwargs)['state'] == 'version_conflict'
    assert query('site_id=nearby-name', **kwargs)['state'] == 'unbound'
    reviewed = reviewed_reference()
    source['features'] = [boundary(ref=reviewed['boundary_id'], last_updt_dt='different',
                                   ntfc_de=reviewed['ntfc_de'])]
    assert query(urlencode({'site_id': reviewed['site_id']}), **kwargs)['state'] == 'version_conflict'


def test_exact_reference_lookup_preserves_requested_version():
    viewport = urlencode(dict(bbox='126.85,37.50,126.86,37.51', zoom=17, boundary_id=REF, source_version=VERSION))
    calls = []
    def exact(view, identifier, version):
        calls.append((identifier, version))
        return dict(state='ok', features=[boundary(version='c' * 64), boundary()])
    reply = query(viewport, boundaries=lambda _: None, exact_boundaries=exact,
                  inventory=lambda: SimpleNamespace(viewport=lambda *_: ([], 'full', (SOURCE,))),
                  membership=MembershipService(None))
    assert calls == [(REF, VERSION)]
    assert reply['state'] == 'ok' and reply['source_version'] == VERSION
    assert reply['official_membership_verified'] is False
