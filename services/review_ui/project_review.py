"""Bind reviewed catalog rows to retained project evidence and partial DEV1 inputs."""
import csv
import json
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode

from services.data_adapter.service import digest
from services.screening_adapter import ScreeningService
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.session import source_view
from services.x1_consumer.sessions import SessionError

ROOT = Path(__file__).resolve().parents[2]
RESEARCH = 'experiments/p33-data-acquisition/'
CATALOG_EDITION = 'molit:15160169:0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6'
# Reviewed row identities, qualified by source edition, jurisdiction and project type.
PROJECTS = {
    CATALOG_EDITION + ':806': ('gocheok4', '고척제4', '구로구', '1081', '530900000056X73'),
    CATALOG_EDITION + ':1185': ('sindang10', '신당제10', '중구', '2065', '140900000749O48'),
}
MATRIX = 'acb8219648a9840c5f5d87a2fe644e142c2d8c1d1f3bd9911c73ebeb4db27531'
SALE = 'e4046c18f025ead2a00f72745c2762d5696c64871605b710316419b00a23387f'
PARTIAL = {
    'gocheok4': ('gocheok4.partial.v3.json', '5358daf7d40e413cca4ac6e8db7cdecbd0a7f1f50692d1e1d739d4b48cb19039'),
    'sindang10': ('sindang10.partial.v2.json', 'b6e11b66ebd245aae365fb7114c4820751e97f399a4be7f68664f0a855e9e3cb'),
}
ASSOCIATION = 'https://cleanup.seoul.go.kr/assc/scrin-bbs/execute.do?cafeId='


def retained(path, expected):
    raw = (ROOT / path).read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError('project_evidence_integrity_failure')
    return raw.decode('utf8')


def observation(label, value, unit, version, date, url, sha, *, applied=False, status='observed'):
    return dict(label=label, value=value, unit=unit, version=version, date=date, url=url, sha256=sha,
                applied=applied, status=status)


def research_rows(key, fields):
    matrix = csv.DictReader(retained(RESEARCH + 'field_evidence_matrix.csv', MATRIX).splitlines())
    return {
        label: observation(label, row['normalized_value'], unit, row['document_id'],
                           row['publication_date'], row['source_url'], row['source_sha256'], status=status)
        for row in matrix if row['site_id'] == key
        for label, version, unit, status in fields
        if row['original_label'] == label and row['document_id'] == version
    }


def gocheok_inputs(source, request):
    from .sales_timing import notice
    notices = source.get('legal_notice_evidence', {}).get('notices', [])
    permit = next((item for item in notices if item['number'] == '구로구 고시 제2025-134호'), None)
    spatial = []
    plan = request['plan']
    if permit:
        recorded = permit['observations']
        def approved(label, field, unit, applied):
            return observation(label, recorded[field], unit, permit['number'], permit['publication_date'],
                               permit['official_url'], permit['sha256'], applied=applied)
        plan['areas'].update(legal_site_area_m2=recorded['site_area_m2'],
                             building_footprint_m2=recorded['building_footprint_m2'],
                             observed_total_gfa_m2=recorded['gross_floor_area_m2'])
        plan['evidence_ids'].append(permit['number'])
        spatial.extend(approved(label, field, unit, used) for label, field, unit, used in (
            ('대지면적', 'site_area_m2', '㎡', True),
            ('건축면적', 'building_footprint_m2', '㎡', True), ('총연면적', 'gross_floor_area_m2', '㎡', True),
        ))
    spatial.extend(research_rows('gocheok4', (
        ('구역면적', '구로구 2024-161', '㎡', 'observed'),
    )).values())
    sale = notice()
    data = json.loads(retained('services/review_ui/data/gocheok4_initial_sale_dataset.json', SALE))
    housing = data['site']
    plan['evidence_ids'] = [sale['sha256'], *[v for v in plan['evidence_ids'] if v.startswith('구로구 고시')]]
    plan['evidence_status'] = 'observed'
    plan['products'] = [
        dict(type_id=row['notice_type'], permit_type_id=row['permit_type'], units=row['units'],
             private_m2=row['exclusive_area_m2'], common_m2=row['residential_common_area_m2'],
             supply_m2=row['supply_area_m2'], other_common_m2=row['other_common_area_m2'],
             contract_m2=row['contract_area_m2'], allocation='general_sale')
        for row in data['housing_types']
    ]
    plan.update(total_units=housing['total_units'], allocations=dict(
        general_sale=housing['general_sale_units'], rental=housing['rental_units'],
        member_including_reserved=housing['member_units_including_reserved']))
    request['scenario']['price_rows'] = [
        dict(row_id=row['price_row_id'], type_id=row['notice_type'], floor=row['floor_group'],
             units=row['units'], price_krw=row['unit_price_krw']) for row in data['prices']
    ]
    base = request['budget']['base_evidence']['general_sale']
    base.update(status='observed', source_ref=sale['source_url'], as_of=sale['notice_date'],
                note='Published initial general-sale prices by type and floor; realized contracts and collections unknown.',
                vat_basis='included')
    def published(label, value, unit, *, status='observed', applied=True):
        return observation(label, value, unit, '2025-05-08 최초 입주자모집공고', sale['notice_date'],
                           sale['source_url'], sale['sha256'], applied=applied, status=status)
    spatial.extend(published(label, value, '세대') for label, value in (
        ('총세대수', housing['total_units']), ('일반분양', housing['general_sale_units']),
        ('임대', housing['rental_units']), ('조합원·보류지', housing['member_units_including_reserved']),
    ))
    finance = [published('최초 공고 분양대금 합계', sale['nominal_krw'], '원', status='derived'),
               published('공고상 입주 예정', housing['expected_occupancy_month'], '', applied=False)]
    finance.extend(research_rows('gocheok4', (
        ('지출', '구로구 2024-161', '원', 'estimate'),
        ('변경 공사비', '32086338/F0000107999160', '원/평', 'observed'),
        ('사업비 PF 조달금액', '968091', '원', 'observed'),
    )).values())
    return spatial, finance


def sindang_inputs(request):
    fields = (
        ('총세대수', '세대'), ('임대', '세대'), ('분양', '세대'), ('구역면적', '㎡'),
        ('획지 합계', '㎡'), ('획지1', '㎡'), ('60㎡이하', '세대'),
        ('60㎡~85㎡이하', '세대'), ('85㎡초과', '세대'),
    )
    quantities = research_rows('sindang10', [(label, '중구 2026-21', unit, 'observed') for label, unit in fields])
    request['plan']['products'] = None  # Unknown general-sale allocation, not an observed zero.
    request['plan']['construction_basis'] = 'explicit'
    for key in ('총세대수', '임대'):
        quantities[key]['applied'] = True
    quantities['분양']['label'] = '분양 지정 (조합원 포함)'
    crosswalk = json.loads(retained(RESEARCH + 'site_crosswalk_p0.json',
                                   '5e2142958345e44c3a3d86c4e72c01111099948f2fa5f89f55d1471174141417'))
    contract = crosswalk['sindang10']['original_contract']
    dart = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423'
    counterpart = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800465'
    finance = [
        observation('컨소시엄 공사계약액 · 부가세 별도', contract['total_ex_vat'], '원',
                    'GS 51% 및 HDC 49% 최초 공시 합계', contract['date'], dart, None, status='derived'),
        observation('공시상 공사기간 · 실제 착공일 기준', contract['months_from_commencement'], '개월',
                    'HDC 최초 계약 공시', contract['date'], counterpart, None),
    ]
    return list(quantities.values()), finance


def project_catalog_id(site_id):
    for catalog_id, (_, _, _, code, _) in PROJECTS.items():
        if site_id == 'seoul:OA-22856:' + code:
            return catalog_id
    raise SessionError('project_review_unavailable', 404)


def inspect_project(catalog_id):
    from .atlas_catalog import search
    from .source_geo_postgres import catalog, database_mode
    from .sources import inspect
    if catalog_id not in PROJECTS:
        raise SessionError('project_review_unavailable', 404)
    key, name, district, code, official = PROJECTS[catalog_id]
    results = (catalog if database_mode() else search)(urlencode(dict(q=name, city=district)))
    rows = [row for row in results['records'] if row['catalog_id'] == catalog_id]
    if len(rows) != 1 or any(rows[0]['raw_fields'][field] != expected for field, expected in (
            ('구역명칭', name), ('시도', '서울특별시'), ('시군구', district), ('사업유형', '1)재개발(주택정비)'))):
        raise SessionError('project_catalog_binding_changed', 409)
    row = rows[0]
    filename, hash_value = PARTIAL[key]
    request = json.loads(retained(RESEARCH + 'fixtures/' + filename, hash_value))
    site_id = 'seoul:OA-22856:' + code
    if key == 'gocheok4':
        source = inspect('recorded')['response']
        site, = [site for site in source['records'] if site['site_id'] == site_id]
        if (site['version'] != '07fc3b2ee27f98099fa661ede66c2dcfc363a9f80bfc0e0d0f323df23a0f1bcd'
                or str(site['fields']['source_code']['value']) != code):
            raise SessionError('project_catalog_binding_changed', 409)
        evidence = source.get('legal_notice_evidence')
        if evidence and evidence['official_project_id'] != official:
            raise SessionError('project_catalog_binding_changed', 409)
        spatial, finance = gocheok_inputs(source, request)
    else:
        crosswalk = json.loads(retained(RESEARCH + 'site_crosswalk.json',
                                        'fdd5eb7ed6dcbe2951a290192d296ec636aa96ade7129c3ba562311c2989d54c'))
        refs = crosswalk['sites'][key]
        anchor = refs['oa'][-1]
        if anchor['source_code'] != code or anchor['district'] != district or refs['association_page']['params']['cafeId'] != official:
            raise SessionError('project_catalog_binding_changed', 409)
        edition = anchor['reference_date']
        field_evidence = dict(status='observed', reference_date=edition,
                              retrieved_at=anchor['acquired_utc'], source_url=anchor['download'],
                              response_sha256=anchor['sha256'], source_id='OA-22856')
        site = dict(site_id=site_id, version=digest(anchor), fields={
            field: dict(value=anchor[column], evidence=field_evidence)
            for field, column in [('site_name', 'site_name'), ('district', 'district'),
                                  ('project_type', 'project_type'), ('lot_address', 'lot_address')]
        })
        source = dict(contract_version='b1-data-v1', source='sites', mode='recorded', state='partial',
                      source_version='OA-22856@' + edition, freshness=dict(retrieval='recorded', reference='unverified'),
                      limitations=[])
        spatial, finance = sindang_inputs(request)
    project = dict(catalog_id=catalog_id, key=key, official_project_id=official, identity_url=ASSOCIATION + official,
                   catalog_date=row['source_snapshot']['reference_date'], status='partial',
                   spatial=spatial, finance=finance)
    source.update(records=[site], total_count=1, project_review=project)
    source['limitations'] = [*source.get('limitations', []), 'Dated project records; current approval, complete parcel membership and financing terms are unverified.']
    evidence = source.pop('legal_notice_evidence', None)
    source.pop('snapshot_id', None)
    source['snapshot_id'] = digest(dict(source=source, legal_evidence=evidence, request=request))
    if evidence:
        evidence.pop('version', None)
        evidence['source_snapshot'] = source['snapshot_id']
        source['legal_notice_evidence'] = dict(evidence, version=digest(evidence))
    for value in (request['plan'], request['scenario']):
        value['site_id'] = site_id
    request['budget']['scope_note'] = 'Recorded project inputs. Unavailable terms and cost scope remain unknown.'
    return dict(contract_version='review-source-1', fixture_case='recorded', simulated=False,
                response=source, view=source_view(source), financial_mapping_verified=False), request


def build_project(source, request):
    site, = source['records']
    plan = request['plan']
    mapping = dict(site_id=site['site_id'], site_version=site['version'], snapshot_id=source['snapshot_id'],
                   plan_site_id=plan['site_id'], basis='Reviewed dated catalog and project records; partial project inputs.')
    pipeline = Pipeline(source, request, mapping, ScreeningService())
    # Evaluate the actual project scope. Unsupported rules stay unknown, with no synthetic payload.
    screening_id = site['site_id']
    payload = dict(site_id=screening_id, site_version=site['version'], plan_version=str(plan['version']),
                   parcel_ids=[], zoning=[], areas={}, evidence=[], jurisdiction_code=None,
                   redevelopment_type='housing_redevelopment', review_as_of=plan['reference_date'],
                   plan_chain_status='unverified', exceptions_status='unverified', source_conflict=False)
    pipeline.attach_screening(pipeline.revision, payload, 'SC-03', dict(
        source_site_id=site['site_id'], source_site_version=site['version'], source_snapshot=source['snapshot_id'],
        plan_site_id=plan['site_id'], plan_version=plan['version'], screening_site_id=screening_id,
        screening_site_version=site['version'], screening_plan_version=payload['plan_version'],
        basis='Recorded project, legal rules inactive and parcel membership unverified.'))
    return pipeline
