"""Dated Review evidence for the bound Gocheok 4 record."""
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path

from services.data_adapter.service import digest, read_json
from services.screening_adapter.ratio_evidence import RatioEvidence, arithmetic, compare_editions, compare_limit
from .buildinghub_history import OPERATIONS, compare_snapshots
from .administrative_identity import resolve, reconcile
from .identity_graph import discover


ROOT = Path(__file__).resolve().parents[2]
HUB_BASELINE = ROOT / 'experiments/r8-legal-api/reports/buildinghub_evidence.json'
HUB_CURRENT = Path(__file__).parent / 'data/gocheok4_buildinghub_20261122.json'
PROGRESS = ('https://cleanup.seoul.go.kr/cafe/mainIndx/cleanup-prtnelapse/vscr.do'
            '?bsnsPk=11530-900000056&cafeId=530900000056X73')
GOCHEOK_QUERY = dict(sigunguCd='11530', bjdongCd='10600', platGbCd='0', bun='0148', ji='0001', _type='xml')
EDITIONS = ('2018-257', '2022-121', '2025-134')


def _history_events(notices, change):
    events = [
        dict(id='2023-130', date='2023-07-27', kind='정비계획 변경',
             official_url='https://www.guro.go.kr/www/selectBbsNttView.do?bbsNo=667&key=1795&nttNo=192255',
             locator='구로구보 제2221호 PDF p. 2 · §§1–2', document_status='original_not_obtained',
             date_kind='publication'),
        dict(id='2024-161', date='2024-08-29', kind='관리처분계획 변경인가',
             official_url='https://www.guro.go.kr/www/selectBbsNttGosiView.do?bbsNo=663&key=1791&nttNo=44280',
             locator='공식 고시 게시물', document_status='original_not_obtained', date_kind='publication'),
        dict(id='2025-1242', date='2025-07-03', kind='사업시행계획 변경인가 공람 공고',
             official_url='https://www.guro.go.kr/www/selectBbsNttGosiView.do?bbsNo=663&key=1791&nttNo=47342',
             locator='공식 공람 공고 게시물', document_status='original_not_obtained', date_kind='publication'),
    ]
    events.extend(dict(id=None, date=date, kind='사업시행계획 변경인가',
                       official_url=PROGRESS, locator='추진경과 · 사업시행인가 탭',
                       document_status='original_not_obtained', date_kind='administrative_event')
                  for date in ('2024-09-23', '2025-01-14', '2025-02-28', '2025-03-17'))
    events.extend(dict(id=edition, date=notice['publication_date'], kind='사업시행계획 ' + kind,
                       official_url=notice['official_url'], locator=f"PDF p. {notice['pdf_page']} · §{notice['section']}",
                       document_status='original_obtained', date_kind='publication')
                  for edition, notice, kind in zip(EDITIONS, notices, ('최초인가', '변경인가', '변경인가')))
    events.append(dict(id=change['document_no'], date=change['produced_date'].replace('.', '-'),
                       kind='경미한 변경인가 처리 통보', official_url=change['source_url'],
                       locator='정보공개포털 · 등록 문서 상세', date_kind='production',
                       document_status=('official_nonpublic' if change['disclosure_status'] == '비공개'
                                        else 'disclosure_unverified'),
                       metadata_sha256=change['source_sha256']))
    return [dict(event, effective_date=None) for event in sorted(events, key=lambda row: row['date'])]


def _ratios(notice, edition, site):
    values = notice['observations']
    return [RatioEvidence(site_id=site, scope='published_project_site',
                          definition=definition, metric=metric, edition=edition,
                          reference_date=notice['publication_date'], source=notice['official_url'],
                          approved_value=values[field], legal_site_area=values['site_area_m2'],
                          building_footprint=values['building_footprint_m2'],
                          gross_floor_area=values['gross_floor_area_m2'], far_floor_area=None)
            for metric, definition, field in (
                ('BCR', 'footprint_over_site_area', 'building_coverage_ratio_pct'),
                ('FAR', 'far_counted_floor_area_over_site_area', 'floor_area_ratio_pct'))]


def _edition_deltas(notices, ratios):
    result = []
    for index in range(1, len(notices)):
        previous, current = (notice['observations'] for notice in notices[index - 1:index + 1])
        fields = {key: str(Decimal(current[key]) - Decimal(previous[key]))
                  for key in ('site_area_m2', 'building_footprint_m2', 'gross_floor_area_m2')}
        for key, before, after in zip(('building_coverage_ratio_pct', 'floor_area_ratio_pct'),
                                      ratios[index - 1], ratios[index]):
            fields[key] = compare_editions(before, after)['delta']
        # The 2025 notice identifies the original and first amendment; the intervening
        # events after 2022 prevent attribution of the second interval to one approval.
        result.append(dict(before=EDITIONS[index - 1], after=EDITIONS[index], delta=fields,
                           attributed_approval='2022-121' if index == 1 else None,
                           attribution_locator='2025-134 PDF p. 4 · §5' if index == 1 else None))
    return result


def _buildinghub(notice, reader=read_json, *, captures=None):
    try:
        if captures is not None:
            baseline_packet, current_packet = captures
        elif os.environ.get('URF_SOURCE_GEO_MODE', 'postgres') != 'file':
            from .source_geo_postgres import database_mode
            from .evidence_packets import buildinghub_captures
            from .atlas_parcels import InventoryUnavailable
            try:
                database_mode()
                baseline_packet, current_packet = buildinghub_captures()
            except InventoryUnavailable:
                return dict(comparisons=[], reconciliation=dict(state='unresolved', reason='missing_capture'))
        else:
            baseline_packet, current_packet = read_json(HUB_BASELINE), read_json(HUB_CURRENT)
        baseline = [event for event in baseline_packet['events']
                    if event['case'] in ('gocheok_dated_lot', 'gocheok_children')]
        current = current_packet['pages']
    except (OSError, ValueError, KeyError, TypeError):
        return dict(comparisons=[], reconciliation=dict(state='unresolved', reason='missing_capture'))

    def pages(events, operation):
        return [event for event in events if event['operation'] == operation]

    comparisons = [compare_snapshots(pages(baseline, operation), pages(current, operation), operation,
                                     expected_query=GOCHEOK_QUERY)
                   for operation in OPERATIONS]
    observed = notice['observations']
    reconciliation = dict(state='unresolved', reason='official_hub_scope_and_edition_link_unverified',
                          notice_edition=EDITIONS[-1], housing_record=None,
                          buildinghub_m2=None, notice_gross_floor_area_m2=observed['gross_floor_area_m2'],
                          candidate_gross_delta_m2=None)
    # R8 reviewed binding ties a project to a dated cadastral anchor. The
    # derived packet retains that provenance and never asserts project-to-HUB identity.
    context = reader(ROOT / 'experiments/r8-legal-api/fixtures/administrative_context.json')
    plots = reader(ROOT / 'experiments/r8-legal-api/reports/administrative_plot_evidence.json')
    bindings = context['bindings']
    valid = (digest(baseline_packet) == bindings['hub'] and digest(plots) == bindings['plots']
             and all(digest(reader(ROOT / path)) == expected
                     for path, expected in bindings['upstream'].items()))
    config = context['sites']['gocheok4']
    reviewed = json.dumps({'project': config['official_project_id'], 'pnu': config['pnu'],
                           'anchor': config['anchor_evidence']}, ensure_ascii=False, sort_keys=True)
    docs = [dict(authority='R8 reviewed administrative crosswalk',
                 source_url=config['anchor_evidence'][0]['source_uri'],
                 sha256=hashlib.sha256(reviewed.encode('utf8')).hexdigest(),
                 locator=config['anchor_evidence'][0]['locator'], content=reviewed,
                 anchor_evidence=config['anchor_evidence'],
                 assertions=[dict(kind='project_parcel', project_id=config['official_project_id'],
                                  target_id=config['pnu'])])] if valid else []
    official_docs = [dict(kind='official_notice', project_id=config['official_project_id'],
                          document_id=event['id'], authority='Guro district office',
                          source_url=event['source_uri'], sha256=event['sha256'],
                          locator='R8 administrative crosswalk amendments',
                          reference_date=event['reference_date'], event=event['event'])
                     for event in config['amendments']] if valid else []
    if valid:
        official_docs.append(dict(kind='official_notice', project_id=config['official_project_id'],
                                  document_id=EDITIONS[-1], authority=notice['authority'],
                                  source_url=notice['official_url'], sha256=notice['sha256'],
                                  locator=f"PDF {notice['pdf_page']} / {notice['section']}",
                                  publication_date=notice['publication_date']))
    # Use one capture per operation so that snapshots are never merged.
    graph = discover(config['official_project_id'], docs + official_docs,
                     [p for p in plots if p.get('case') == config['case']] +
                     [p for p in baseline if p['operation'] in ('housing_approval', 'building_permit')] +
                     [p for p in current if p['operation'] in ('housing_building', 'permit_building')],
                     previous_events=baseline, notice_id=EDITIONS[-1],
                     trusted_digests={digest(doc) for doc in official_docs})
    housing = [c for c in graph['candidates'] if c['family'] == 'housing_approval']
    discovered = housing[0]['parent_id'] if len(housing) == 1 else None
    candidate = housing[0] if discovered else {}
    totals = candidate.get('totals')
    provider = dict(
        state='partially_verified' if candidate.get('provider_population') == 'verified' else 'unresolved',
        reason=candidate.get('population_reason') or ('provider_query_only' if candidate else 'parent_not_found'),
        parent_id=discovered, operation='housing_building', building_ids=candidate.get('building_ids'),
        parcels=candidate.get('parcels'), totals=totals, provenance=candidate.get('provenance', []))
    reconciliation.update(housing_record=discovered, buildinghub_m2=totals)
    edition = housing[0]['edition'] if len(housing) == 1 else dict(
        state='unresolved', controlling='unresolved', reason='management_id_missing_or_ambiguous', evidence=[])
    relationship = resolve(config['official_project_id'], discovered, EDITIONS[-1], [])
    if len(housing) == 1:
        relationship.update(project_identity=candidate['project_identity'],
                            scope=candidate['project_scope'], scope_reason=candidate['scope_reason'],
                            approval_version=edition['state'], edition_reason=edition['reason'])
    quantities = [reconcile(provider, relationship, metric, observed[field], notice['official_url'])
                  for metric, field in (('archArea', 'building_footprint_m2'),
                                        ('totArea', 'gross_floor_area_m2'))]
    reconciliation['candidate_gross_delta_m2'] = quantities[1]['difference']
    return dict(comparisons=comparisons, reconciliation=reconciliation,
                identity_verification=dict(population=provider, relationships=relationship, graph=graph,
                                           version=edition,
                                           quantities=quantities))


def gocheok_history(site, notices, change, reader=read_json, *, captures=None):
    ratios = [_ratios(notice, edition, site) for notice, edition in zip(notices, EDITIONS)]
    return dict(
        notices=[dict(notice, edition=edition, document_status='original_obtained')
                 for notice, edition in zip(notices, EDITIONS)],
        events=_history_events(notices, change),
        edition_comparisons=_edition_deltas(notices, ratios),
        explicit_changes=[
            dict(edition='2022-121', pdf_page=33, section='8',
                 description='사업기간·자금, 조경, 세대 평면·코어, 층수, 공동이용시설 위치 변경'),
            dict(edition='2025-134', pdf_page=4, section='8',
                 description='지하주차장 내 부대복리시설, 구조·굴토계획 및 세입자 대책 변경'),
        ],
        ratios=[dict(arithmetic(item), limit_comparison=compare_limit(item)) for pair in ratios for item in pair],
        buildinghub=_buildinghub(notices[-1], reader=reader, captures=captures),
    )
