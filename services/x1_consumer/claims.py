"""Project B1 evidence and existing X1 limitations into independent claim axes."""
from copy import deepcopy
import re

from services.data_adapter.service import digest

from .finance_safety import finance_safety

VERSION = 'x1-claim-boundary-1'
AXES = ('catalog', 'official_identity', 'spatial', 'administrative_edition',
        'legal_applicability', 'finance_input', 'scenario')

IDENTITY_VALUES = ('official_site_id', 'jurisdiction', 'business_scope', 'administrative_edition')
# Explicit source or record restrictions; unknown or unverified rights are not denials.
RESTRICTED_RIGHTS = ('denied', 'revoked', 'expired', 'restricted')


def rights_restricted(source, record):
    return any(item.get('usage_rights') in RESTRICTED_RIGHTS for item in (source, record))


def selected_site_identity(view):
    source, mapping = view['source'], view['mapping']
    if source['mode'] not in ('recorded', 'live'):
        return None, 'official_crosswalk_unverified'
    if source['state'] != 'ready' or source['freshness'] != {'retrieval': 'current', 'reference': 'current'}:
        return None, 'identity_source_not_current'
    records = source['records'] or []
    if len(records) != 1 or view['snapshot_id'] != source['snapshot_id'] or mapping['snapshot_id'] != source['snapshot_id']:
        return None, 'identity_binding_mismatch'
    record = records[0]
    if (record['site_id'], record['version']) != (mapping['site_id'], mapping['site_version']):
        return None, 'identity_binding_mismatch'
    if rights_restricted(source, record):
        return None, 'official_crosswalk_unverified'
    evidence = record.get('verified_site_identity')
    if evidence is None:
        return None, 'official_crosswalk_unverified'
    expected = dict(site_id=record['site_id'], site_version=record['version'],
                    source_version=source['source_version'], source_snapshot=source['snapshot_id'])
    if not isinstance(evidence, dict) or any(evidence.get(key) != value for key, value in expected.items()):
        return None, 'identity_binding_mismatch'
    refs = evidence.get('source_refs')
    if (set(evidence) != {*expected, *IDENTITY_VALUES, 'source_refs'} or
            any(not isinstance(evidence[key], str) or not re.fullmatch(r'\S(?:.*\S)?', evidence[key])
                for key in IDENTITY_VALUES) or
            not isinstance(refs, list) or not refs or
            any(not isinstance(ref, str) or not re.fullmatch(r'https://[^\s/]+(?:/[^\s]*)?', ref)
                for ref in refs) or len(set(refs)) != len(refs)):
        return None, 'identity_evidence_incomplete'
    return deepcopy(evidence), 'verified_selected_site'


def selected_project(view):
    source, mapping = view.get('source') or {}, view.get('mapping') or {}
    records = source.get('records') or []
    project = source.get('project_review')
    if (source.get('mode') != 'recorded' or source.get('state') not in ('ready', 'partial', 'missing_fields')
            or 'stale' in (source.get('freshness') or {}).values()
            or not project or len(records) != 1
            or rights_restricted(source, records[0])
            or source.get('snapshot_id') != view.get('snapshot_id')
            or source.get('snapshot_id') != mapping.get('snapshot_id')
            or (records[0]['site_id'], records[0]['version']) != (mapping.get('site_id'), mapping.get('site_version'))):
        return None
    return project


def bound_assessment(view, project):
    source, mapping = view['source'], view['mapping']
    catalog_id = project['catalog_id']
    assessment = project.get('assessment') or {}
    return project.get('assessment_binding') == dict(
        catalog_id=catalog_id, catalog_edition=catalog_id.rpartition(':')[0],
        site_id=mapping['site_id'], site_version=mapping['site_version'],
        source_version=source['source_version'], source_snapshot=source['snapshot_id'],
        assessment_digest=digest(assessment))


def project_binding(view):
    project = selected_project(view)
    binding = project and project.get('reviewed_binding')
    if project and (project.get('identity_conflict') or
                    (project.get('assessment_binding') and not bound_assessment(view, project))):
        return None
    if (binding and binding['site_id'] == view['mapping']['site_id']
            and binding['catalog_id'] == project['catalog_id']):
        return binding
    return None


def analytical_capabilities(result):
    """Read only metrics produced by the current C1/DEV1 calculation."""
    result = result or {}
    values = (result.get('quantity') or {}).get('values', {})
    general_sale = next((line for line in result.get('lines') or () if line['id'] == 'general_sale'), {})
    economics, metrics = result.get('economics') or {}, result.get('scoped_metrics') or {}
    return dict(
        supply_quantity=values.get('total_units') is not None,
        sale_allocation=all(values.get(key) is not None for key in
                            ('general_sale_units', 'rental_units', 'member_units')),
        revenue=economics.get('revenue') is not None or general_sale.get('economic_total') is not None,
        partial_financial_analysis=any(metrics.get(key) is not None for key in (
            'revenue', 'cost_before_finance', 'scoped_margin_before_finance',
            'finance_cost', 'pre_financing_max_cash_shortfall')),
        cash_flow=result.get('status') == 'calculated' and bool(result.get('periods')),
    )


def claim_boundary(view):
    source = view['source']
    fields = [dict(field=k, **deepcopy(v['evidence']))
              for row in (source['records'] or []) for k, v in row['fields'].items()]
    dates = sorted({e['reference_date'] for e in fields if e.get('reference_date')})
    identity, identity_reason = selected_site_identity(view)
    def item(state, reason, scope, action, evidence=()):
        evidence = list(evidence)
        return dict(state=state, reason=reason, source=evidence,
                    as_of=sorted({e['reference_date'] for e in evidence if e.get('reference_date')}),
                    scope=scope, next_action=action)
    state = source['state']
    available = state in ('ready', 'partial', 'missing_fields') and bool(source['records'])
    source_reason = ('catalogued_snapshot' if available else
                     'filter_empty' if state == 'empty' else state)
    result = view.get('result') if view['calculation_state'] == 'current' else None
    capabilities = analytical_capabilities(result)
    calc_status = view.get('calculation_status')
    finance_reason = ('scenario_only' if result and result['status'] == 'calculated' else
                      'not_calculable' if result and result['status'] == 'blocked_missing_inputs' else
                      'not_yet_calculated' if calc_status == 'not_yet_calculated' else
                      view['calculation_state'])
    finance_action = finance_safety(view)['next_action']
    scoped_result = bool(result and result.get('scoped_metrics'))
    if scoped_result:
        finance_reason = 'scoped_metrics_available'
    catalog_action = {
        'empty': 'Change or clear search filters; this is a successful zero-result response',
        'auth_error': 'Restore source authorization, then retry; explicitly select a dated Recorded source if permitted',
        'stale': 'Inspect original source dates and refresh the snapshot; do not claim current coverage',
        'version_changed': 'Refresh the changed source snapshot and reselect the current version',
        'unsupported': 'Inspect provider support and coverage limitations; do not infer zero candidates',
    }.get(state, 'Inspect source/date; retry or explicitly select a dated fallback')
    if state == 'empty' and 'stale' in source['freshness'].values():
        catalog_action = 'Refresh the snapshot before relying on the recorded zero-result response'
    elif available:
        catalog_action = 'Review candidate evidence, dates and coverage before choosing the next task'
        if source['mode'] == 'recorded':
            catalog_action = 'Review the dated Recorded evidence and its coverage before choosing the next task'
    axes = {
        'catalog': item('limited' if available else 'unknown', source_reason,
                        'Dated source catalog; current participation opportunity not assessed',
                        catalog_action, fields),
        'official_identity': item('unknown', identity_reason,
                        'Official project, jurisdiction and scope are unconfirmed for this selection',
                        'Verify the official project crosswalk for the selected source record'),
        'spatial': item('unknown', 'official_boundary_unverified',
                        'No verified project polygon, full PNU set or legal site area',
                        'Inspect dated official boundary; separate assumptions may continue'),
        'administrative_edition': item('unknown', 'version_unverified' if identity_reason == 'official_crosswalk_unverified' else identity_reason,
                        'Address/date/partial-area agreement does not establish controlling edition',
                        'Obtain the applicable approval/amendment and authoritative linkage'),
        'legal_applicability': item('blocked', 'needs_expert',
                        'Actual legal suitability not assessed; Rule OFF; legal threshold null',
                        'Confirm legal definitions, edition, exceptions and independent reference'),
        'finance_input': item('limited' if finance_reason in ('scenario_only', 'scoped_metrics_available') else 'unknown',
                        finance_reason, 'Explicit scenario budget and modeled horizon only',
                        finance_action),
        'scenario': item('limited' if finance_reason in ('scenario_only', 'scoped_metrics_available') else 'blocked',
                        finance_reason, 'Same-Site version-bound scenario; no actual PF approval',
                        ('Compare only compatible current runs within the declared scope'
                         if finance_reason == 'scenario_only' else finance_action)),
    }
    project = selected_project(view)
    assessment = project.get('assessment', {}) if project else {}
    bound = bool(assessment and bound_assessment(view, project))
    if assessment and project.get('assessment_binding') and not bound:
        assessment = {}
    if assessment:
        for axis, key, scope, action in (
            ('catalog', 'catalog', '카탈로그 해당 행의 기록과 기입 항목', '사업 단계와 공급 계획의 원천 기준일을 확인하세요'),
            ('official_identity', 'identity', '선택한 목록 행과 공식 기관 사업 기록의 연결 범위', '사업 범위와 적용 인가는 해당 근거를 별도로 확인하세요'),
            ('spatial', 'spatial', '기록 공간 수치 또는 필지 참고 범위', '필요한 경우 공식 경계와 전체 필지 범위를 확인하세요'),
            ('administrative_edition', 'approval', '보존된 인가와 변경 고시의 기록 범위', '현재 적용 판본과 효력일을 확인하세요'),
        ):
            evidence = assessment.get(key)
            if not evidence:
                continue
            status = evidence['status']
            if status == 'verified' and not bound:
                continue
            axes[axis] = item('eligible' if axis == 'catalog' or status == 'verified'
                              else 'limited' if status in ('observed', 'reference') else 'unknown',
                              evidence['reason'], scope, action, evidence['sources'])
        legal = assessment.get('legal')
        if bound and legal and legal['sources']:
            axes['legal_applicability'] = item(
                'blocked', legal['reason'], '연결된 인가·고시 자료의 전문가 검토 범위',
                '효력일, 법적 정의, 예외 및 독립 검토 근거를 확인하세요', legal['sources'])
        evidence = assessment.get('finance')
        if evidence:
            finance_axis = axes['finance_input']
            if evidence['status'] in ('observed', 'reference'):
                finance_axis['state'] = 'limited'
            finance_axis['source'] = deepcopy(evidence['sources'])
            finance_axis['as_of'] = sorted({entry['reference_date'] for entry in evidence['sources'] if entry.get('reference_date')})
            if finance_reason not in ('scenario_only', 'scoped_metrics_available'):
                finance_axis['reason'] = evidence['reason']
        if bound and result:
            partial = any(capabilities.values())
            if partial or scoped_result or result['status'] == 'calculated':
                plan = view['request']['plan']
                scenario = view['request']['scenario']
                refs = [dict(source_id='C1/DEV1', source_version=plan['source_version'],
                             source_record_id=scenario['scenario_id'], reference_date=plan['reference_date'],
                             relationship=plan['evidence_status'])]
                if partial and not scoped_result and result['status'] == 'blocked_missing_inputs':
                    axes['scenario'] = item('limited', 'partial_scenario_available',
                        '현재 개발안의 수량 또는 가격이 있는 분양 항목을 계산한 범위',
                        '사업수지에서 누락 입력과 가정을 확인하세요', refs)
                else:
                    scenario_axis = axes['scenario']
                    scenario_axis['source'] = refs
                    scenario_axis['as_of'] = [plan['reference_date']]

    if project and project.get('identity_conflict'):
        identity = None
        axes['official_identity'] = item('blocked', 'project_identity_conflict',
            '같은 기관 식별자 또는 검토된 사업 연결 간 충돌', '공식 교차 연결을 다시 검토하세요',
            axes['official_identity']['source'])
    if identity:
        refs = [dict(source_url=ref) for ref in identity['source_refs']]
        axes['official_identity'] = item('eligible', identity_reason,
            'Verified official project, jurisdiction and scope of the selected record',
            'Use only for Site references in Pipeline', refs)
        axes['administrative_edition'] = item('eligible', identity_reason,
            'Verified edition of the selected record', 'Keep unlinked editions separate', refs)
    reviewed = project_binding(view)
    return dict(version=VERSION, source_snapshot=view['snapshot_id'],
                plan_version=view['request']['plan']['version'], axes=axes,
                source_state=state, mode=source['mode'],
                retrieved_at=source.get('retrieved_at'), reference_dates=dates,
                usage_rights='unverified', limitations=deepcopy(source.get('limitations', [])),
                legal_rule_active=False, legal_threshold=None,
                analytical_capabilities=capabilities,
                missing_inputs=deepcopy(result.get('missing_inputs', [])) if result else [],
                **({'verified_site_identity': identity} if identity else {}),
                **({'reviewed_project_binding': reviewed} if reviewed else {}))
