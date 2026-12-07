"""Offline P33 import of the existing reviewed project bindings and DEV1 starting inputs."""
import csv
import json
import re
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode

from services.data_adapter.service import digest

ROOT = Path(__file__).resolve().parents[2]
RESEARCH = 'experiments/p33-data-acquisition/'
CATALOG_EDITION = 'molit:15160169:0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6'
# Reviewed row identities, qualified by source edition, jurisdiction and project type.
REVIEWED_SEEDS = {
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


def observation(label, value, unit, version, date, url, sha, *, applied=False, status='observed', field=None):
    # field: 표시 문구와 별개인 안정 업무 키(#294). 소비자가 고르는 행에만 붙인다.
    # project_review의 snapshot 해시에서는 빠진다(기존 저장본 호환, project_review.snapshot_source).
    row = dict(label=label, value=value, unit=unit, version=version, date=date, url=url, sha256=sha,
               applied=applied, status=status)
    if field is not None:
        row['field'] = field
    return row


def matrix_rows():
    return list(csv.DictReader(retained(RESEARCH + 'field_evidence_matrix.csv', MATRIX).splitlines()))


def research_rows(key, fields):
    matrix = matrix_rows()
    return {
        label: observation(label, row['normalized_value'], unit, row['document_id'],
                           row['publication_date'], row['source_url'], row['source_sha256'], status=status)
        for row in matrix if row['site_id'] == key
        for label, version, unit, status in fields
        if row['original_label'] == label and row['document_id'] == version
    }


def normalize_published_sale_schedule(payment_rules, *, expected_occupancy_month=None, source_ref=None):
    """Normalize structured published general-sale payment rules without fabricating missing values."""
    if not isinstance(payment_rules, dict):
        return None
    entries = []

    def _to_bps(raw_rate):
        if raw_rate is None:
            return None
        try:
            dec = Decimal(str(raw_rate))
        except Exception:
            return None
        if not dec.is_finite() or dec <= 0 or dec > 1:
            return None
        bps = int((dec * 10_000).to_integral_value())
        return bps if 0 < bps <= 10_000 else None

    def _to_month(raw_date):
        if isinstance(raw_date, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', raw_date):
            return raw_date[:7]
        if isinstance(raw_date, str) and re.fullmatch(r'\d{4}-\d{2}', raw_date):
            return raw_date
        return None

    deposit_first = payment_rules.get('deposit_first') if isinstance(payment_rules.get('deposit_first'), dict) else {}
    deposit_second = payment_rules.get('deposit_second') if isinstance(payment_rules.get('deposit_second'), dict) else {}
    if deposit_first or deposit_second:
        dep_month = _to_month(deposit_first.get('scheduled_date'))
        dep_bps = _to_bps(deposit_second.get('rate_of_unit_price'))
        entries.append({
            'kind': 'deposit',
            'label': '계약금' if dep_bps is None else f'계약금 ({dep_bps / 100:g}%)',
            'month': dep_month,
            'scheduled_date': deposit_first.get('scheduled_date'),
            'due_rule': deposit_first.get('due_rule'),
            'first_deposit_per_unit_krw': deposit_first.get('amount_per_unit_krw'),
            'bps': dep_bps,
            'status': 'published' if dep_month and dep_bps is not None else 'date_unconfirmed' if dep_bps is not None else 'unconfirmed',
        })

    for inst in payment_rules.get('installments') or []:
        if not isinstance(inst, dict):
            continue
        scheduled = inst.get('scheduled_date')
        month_val = _to_month(scheduled)
        bps = _to_bps(inst.get('rate_of_unit_price'))
        seq = inst.get('sequence')
        entries.append({
            'kind': 'installment',
            'label': f'중도금 {seq}차' if seq is not None else '중도금',
            'sequence': seq,
            'month': month_val,
            'scheduled_date': scheduled,
            'due_rule': inst.get('due_rule'),
            'bps': bps,
            'status': 'published' if month_val and bps is not None else 'date_unconfirmed' if bps is not None else 'unconfirmed',
        })

    balance = payment_rules.get('balance') if isinstance(payment_rules.get('balance'), dict) else None
    if balance:
        bal_scheduled = balance.get('scheduled_date')
        bal_month = _to_month(bal_scheduled)
        bal_bps = _to_bps(balance.get('rate_of_unit_price'))
        ref_month = _to_month(expected_occupancy_month)
        entries.append({
            'kind': 'balance',
            'label': '잔금' if bal_bps is None else f'잔금 ({bal_bps / 100:g}%)',
            'month': bal_month,
            'scheduled_date': bal_scheduled,
            'reference_month': ref_month,
            'due_rule': balance.get('due_rule'),
            'bps': bal_bps,
            'status': 'published' if bal_month and bal_bps is not None else 'date_unconfirmed' if bal_bps is not None else 'unconfirmed',
        })

    if not entries:
        return None
    has_all_dates = all(e['month'] is not None for e in entries)
    has_all_bps = all(type(e['bps']) is int for e in entries) and sum(e['bps'] for e in entries) == 10_000
    status = 'published' if (has_all_dates and has_all_bps) else 'published_partial'
    return {
        'source_ref': source_ref,
        'reference_date': payment_rules.get('reference_date'),
        'sale_start': _to_month(payment_rules.get('sale_start')),
        'expected_occupancy_month': _to_month(expected_occupancy_month),
        'status': status,
        'actual_receipts_verified': payment_rules.get('actual_receipts') is not None,
        'note': payment_rules.get('note'),
        'entries': entries,
    }


def gocheok_inputs(source, request):
    from .gocheok_notice import notice
    notices = source.get('legal_notice_evidence', {}).get('notices', [])
    permit = next((item for item in notices if item['number'] == '구로구 고시 제2025-134호'), None)
    spatial = []
    plan = request['plan']
    if permit:
        recorded = permit['observations']
        def approved(label, field, unit, applied):
            return observation(label, recorded[field], unit, permit['number'], permit['publication_date'],
                               permit['official_url'], permit['sha256'], applied=applied, field=field)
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
    def published(label, value, unit, *, status='observed', applied=True, field=None):
        return observation(label, value, unit, '2025-05-08 최초 입주자모집공고', sale['notice_date'],
                           sale['source_url'], sale['sha256'], applied=applied, status=status, field=field)
    spatial.extend(published(label, value, '세대', field=field) for label, value, field in (
        ('총세대수', housing['total_units'], 'total_units'),
        ('일반분양', housing['general_sale_units'], 'general_sale_units'),
        ('임대', housing['rental_units'], 'rental_units'),
        ('조합원·보류지', housing['member_units_including_reserved'], 'member_units_including_reserved'),
    ))
    finance = [published('최초 공고 분양대금 합계', sale['nominal_krw'], '원', status='derived', field='general_sale_nominal_total'),
               published('공고상 입주 예정', housing['expected_occupancy_month'], '', applied=False)]
    normalized_schedule = normalize_published_sale_schedule(
        data.get('payment_rules'),
        expected_occupancy_month=housing.get('expected_occupancy_month'),
        source_ref=sale['sha256'],
    )
    if normalized_schedule is not None:
        source['published_sale_schedule'] = normalized_schedule
    gocheok_fin = research_rows('gocheok4', (
        ('지출', '구로구 2024-161', '원', 'estimate'),
        ('변경 공사비', '32086338/F0000107999160', '원/평', 'observed'),
        ('사업비 PF 조달금액', '968091', '원', 'observed'),
    ))
    if '변경 공사비' in gocheok_fin:
        gocheok_fin['변경 공사비']['field'] = 'construction_cost_amendment'
    finance.extend(gocheok_fin.values())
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
    quantities['획지 합계']['field'] = 'lot_area_total'
    quantities['획지1']['field'] = 'lot_area_1'
    crosswalk = json.loads(retained(RESEARCH + 'site_crosswalk_p0.json',
                                   '5e2142958345e44c3a3d86c4e72c01111099948f2fa5f89f55d1471174141417'))
    contract = crosswalk['sindang10']['original_contract']
    dart = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423'
    counterpart = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800465'
    finance = [
        observation('컨소시엄 공사계약액 · 부가세 별도', contract['total_ex_vat'], '원',
                    'GS 51% 및 HDC 49% 최초 공시 합계', contract['date'], dart, None, status='derived',
                    field='construction_contract'),
        observation('공시상 공사기간 · 실제 착공일 기준', contract['months_from_commencement'], '개월',
                    'HDC 최초 계약 공시', contract['date'], counterpart, None, field='construction_period_months'),
    ]
    return list(quantities.values()), finance



def reviewed_file(path):
    from services.review_ui.legal_packets import HASHES
    key = path.relative_to(ROOT).as_posix()
    return json.loads(retained(key, HASHES[key]))


def reviewed_seed(catalog_id):
    from services.review_ui.atlas_catalog import search
    from services.review_ui.legal_notices import reviewed_notices
    from services.data_adapter.service import DataService
    key, name, district, code, official = REVIEWED_SEEDS[catalog_id]
    results = search(urlencode(dict(q=name, city=district)))
    rows = [row for row in results['records'] if row['catalog_id'] == catalog_id]
    if len(rows) != 1 or any(rows[0]['raw_fields'][field] != expected for field, expected in (
            ('구역명칭', name), ('시도', '서울특별시'), ('시군구', district), ('사업유형', '1)재개발(주택정비)'))):
        raise ValueError('project_catalog_binding_changed')
    row = rows[0]
    filename, hash_value = PARTIAL[key]
    request = json.loads(retained(RESEARCH + 'fixtures/' + filename, hash_value))
    site_id = 'seoul:OA-22856:' + code
    if key == 'gocheok4':
        source = DataService(now='2026-11-06T00:00:00+00:00').query('sites', mode='recorded')
        site, = [site for site in source['records'] if site['site_id'] == site_id]
        if (site['version'] != '07fc3b2ee27f98099fa661ede66c2dcfc363a9f80bfc0e0d0f323df23a0f1bcd'
                or str(site['fields']['source_code']['value']) != code):
            raise ValueError('project_catalog_binding_changed')
        from services.review_ui.evidence_packets import HUB_BASELINE, HUB_CURRENT
        from services.review_ui.legal_history import HUB_BASELINE as BASELINE_PATH, HUB_CURRENT as CURRENT_PATH
        captures = tuple(json.loads(retained(path.relative_to(ROOT).as_posix(), identity[1]))
                         for path, identity in ((BASELINE_PATH, HUB_BASELINE), (CURRENT_PATH, HUB_CURRENT)))
        evidence = reviewed_notices(site, reader=reviewed_file, captures=captures)
        source['legal_notice_evidence'] = evidence
        if evidence and evidence['official_project_id'] != official:
            raise ValueError('project_catalog_binding_changed')
        spatial, finance = gocheok_inputs(source, request)
    else:
        crosswalk = json.loads(retained(RESEARCH + 'site_crosswalk.json',
                                        'fdd5eb7ed6dcbe2951a290192d296ec636aa96ade7129c3ba562311c2989d54c'))
        refs = crosswalk['sites'][key]
        anchor = refs['oa'][-1]
        if anchor['source_code'] != code or anchor['district'] != district or refs['association_page']['params']['cafeId'] != official:
            raise ValueError('project_catalog_binding_changed')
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
    return row, site, source, request, spatial, finance
