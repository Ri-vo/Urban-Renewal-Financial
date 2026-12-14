"""Fill missing AX development quantities using the existing C1 contract."""
from copy import deepcopy
import json
import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from domain.quantity import c1_engine as c1
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.pf_adoption import _evaluate
from services.review_ui.legal_retrieval import retrieve as retrieve_legal
from services.review_ui.project_review import member_input_preview
from services.x1_consumer.sessions import SessionError

POLICY = 'ax_expected_report_v1'
STANDARD_GFA_M2 = Decimal(130)
STANDARD_COUNTED_GFA_SHARE = Decimal('0.75')
STANDARD_RENTAL_SHARE = Decimal('0.10')
STANDARD_SALE_SHARE = Decimal('0.35')
ALLOCATION_KEYS = ('general_sale', 'member_including_reserved', 'rental')


def _apply(request, trial, ref):
    trial['evidence_status'] = 'assumed'
    if ref not in trial['evidence_ids']:
        trial['evidence_ids'].append(ref)
    try:
        c1.calculate(trial)
    except (ValueError, TypeError):
        return False
    request['plan'] = trial
    return True


def _rounded(value):
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def eligible_project_rate(envelope, pf):
    """Reuse project/borrower/facility eligibility without enabling rate adoption."""
    view = envelope['view']
    request = view['request']
    if (request['finance']['loan'].get('annual_rate_bps') or {}).get('value') is not None:
        return {}
    day = request['plan']['reference_date']
    finance = dict(request['finance'], opening_balance_date=day)
    as_of = dict(envelope, view=dict(view, request=dict(request, finance=finance)))
    candidates = []
    for item in (pf.get('observations') or []):
        if (item.get('project_relationship') or {}).get('status') != 'verified':
            continue
        try:
            result = _evaluate(as_of, dict(observation_id=item['observation_id'],
                               target='interest_rate', revision=view['revision'],
                               event_version=envelope['event_version'], information_cutoff=day,
                               carry_forward_confirmed=False), allow_disabled_adoption=True)
        except (InventoryUnavailable, SessionError):
            continue
        if result['state'] == 'eligible':
            candidates.append(result['candidate'])
    if not candidates:
        return {}
    # Distinct facilities or conflicting rates at the latest date cannot supply one project rate.
    latest = max(item['provenance']['observation_date'] for item in candidates)
    rows = [item for item in candidates if item['provenance']['observation_date'] == latest]
    keys = {(item['value'], item['provenance']['facility_id']) for item in rows}
    return rows[0] if len(keys) == 1 else {}


def catalog_site_area(project, request):
    regional = project.get('regional_evidence') or {}
    if (project.get('identity_conflict') or regional.get('catalog_id') != project.get('catalog_id')
            or not regional.get('record_id')):
        return None
    area = (regional.get('fields') or {}).get('area_m2') or {}
    # Redevelopment-zone area is a different denominator from legal site area.
    semantic = area.get('semantic')
    compatible = ('site_area', 'legal_site_area', 'development_site_area', 'redevelopment_zone_area')
    if (area.get('status') != 'observed' or semantic not in compatible
            or area.get('unit') not in ('m2', '㎡') or request['plan']['areas'].get('legal_site_area_m2') is not None):
        return None
    try:
        value = c1.number(str(area['value']), 'legal_site_area_m2', positive=True)
        # Gross zone area can contain roads and public facilities. Model an
        # explicit net share only where the source confirms the gross meaning.
        if semantic == 'redevelopment_zone_area':
            value *= Decimal('0.85')
    except (KeyError, ValueError):
        return None
    trial = deepcopy(request['plan'])
    trial['areas']['legal_site_area_m2'] = format(value, 'f')
    if _apply(request, trial, regional['record_id']):
        return dict(status='assumed', basis=('catalog_zone_area_times_standard_net_share'
                    if semantic == 'redevelopment_zone_area' else 'same_project_catalog_site_area'),
                    value=format(value, 'f'), net_share='0.85' if semantic == 'redevelopment_zone_area' else '1',
                    source=dict(regional.get('source') or {}, catalog_id=regional['catalog_id'],
                                source_column=area.get('source_column'), raw_area_m2=area['value'], semantic=semantic))
    return None


def is_auto_contract_cost(request):
    evidence = request['budget']['base_evidence']['construction']
    try:
        note = json.loads(evidence.get('note') or '{}')
    except (ValueError, TypeError):
        return False
    return (isinstance(note, dict) and note.get('classification') == 'direct_contract_evidence'
            and note.get('confirmation') == 'auto_initial')


def use_published_ratios(request, references):
    applied = {}
    for metric, field, numerator, definition in (
            ('far_percent', 'assumed_far_percent', 'observed_far_gfa_m2', 'far_counted_floor_area_over_site_area'),
            ('bcr_percent', 'assumed_bcr_percent', 'building_footprint_m2', 'footprint_over_site_area')):
        evidence = references.get(metric) or {}
        plan = request['plan']
        areas = plan['areas']
        site = areas.get('legal_site_area_m2')
        arithmetic = evidence.get('arithmetic') or {}
        denominator = arithmetic.get('legal_site_area')
        if (not site or not denominator or c1.number(site, 'site') != c1.number(denominator, 'site')
                or evidence.get('definition') != definition or not arithmetic.get('scope')
                or arithmetic.get('arithmetic_status') == 'differs_from_published'
                or any(areas.get(key) is not None for key in (field, numerator))
                or (metric == 'far_percent' and areas.get('assumed_far_gfa_m2') is not None)):
            continue
        trial = deepcopy(plan)
        trial['areas'][field] = evidence['published_percent']
        if _apply(request, trial, evidence['evidence'].get('document_id') or POLICY):
            applied[metric] = evidence
    return applied


def reference_ratios(source, request):
    """Use a compatible regional planned FAR when the ordinance path has no result."""
    project = source.get('project_review') or {}
    regional = project.get('regional_evidence') or {}
    plan = request['plan']
    field = (regional.get('assumptions') or {}).get('assumed_far_percent')
    if (project.get('identity_conflict') or not field or regional.get('catalog_id') != project.get('catalog_id')
            or any(plan['areas'].get(key) is not None for key in (
                'assumed_far_percent', 'assumed_far_gfa_m2', 'observed_far_gfa_m2'))):
        return {}
    trial = deepcopy(plan)
    trial['areas']['assumed_far_percent'] = field['value']
    # A planned ratio is still useful without a site-area denominator.
    applied = bool(trial['areas'].get('legal_site_area_m2') and _apply(request, trial, field['evidence_id']))
    return {'catalog_far': dict(status='assumed', value=field['value'], source=regional['source'],
                                basis='catalog_planned_ratio', applied=applied)}


def expected_ratio_references(source, request, spatial, legal, application, published, catalog_far):
    """AX ratio scenarios: do not equate a zoning ceiling with calculated FAR/BCR.

    No denominator is needed to display a ratio reference. Only a valid C1
    calculation may turn that reference into a numerical area assumption.
    """
    project = source.get('project_review') or {}
    plan = request['plan']
    q = c1.calculate(plan)['values']
    refs = {}
    metrics = (
        ('far_percent', 'mathematical_far_percent', 'assumed_far_percent',
         '용적률', '48', '85', 'far_counted_floor_area_over_site_area',
         ('observed_far_gfa_m2', 'assumed_far_gfa_m2')),
        ('bcr_percent', 'bcr_percent', 'assumed_bcr_percent',
         '건폐율', '44', '84', 'footprint_over_site_area', ('building_footprint_m2',)),
    )
    if project.get('identity_conflict'):
        return refs
    by_metric = {row['constraint']['metric']: row for row in application}
    for metric, key, field, label, _, _, definition, _ in metrics:
        row = by_metric.get(metric) or {}
        if row.get('status') == 'applied_conditional':
            constraint = row['constraint']
            refs[metric] = dict(status='assumed', value=constraint['value'], label=label + '(상한 기준)',
                                basis='municipal_ordinance_upper_bound', applied=True, source=constraint['evidence'],
                                zoning=constraint.get('zoning'))
            continue
        if q[key] is not None:
            continue
        official = published.get(metric) or {}
        if (official.get('definition') == definition and official.get('published_percent') is not None
                and (official.get('arithmetic') or {}).get('arithmetic_status') != 'differs_from_published'):
            refs[metric] = dict(status='observed', value=official['published_percent'], label='계획 ' + label,
                                basis='published_plan_ratio', applied=False, source=official['evidence'])
        elif metric == 'far_percent' and catalog_far:
            refs[metric] = dict(catalog_far, label='계획 ' + label)
        elif row.get('constraint'):
            constraint = row['constraint']
            refs[metric] = dict(status='assumed', value=constraint['value'], label=label + '(상한 기준)',
                                basis='municipal_ordinance_upper_bound', applied=False, source=constraint['evidence'],
                                zoning=constraint.get('zoning'))
    needed = {metric for metric, key, *_ in metrics if q[key] is None and metric not in refs}
    if not needed:
        return refs

    spatial = spatial or {}
    zone = spatial.get('zoning') or {}
    catalog_id = project.get('catalog_id')
    if (not catalog_id or spatial.get('catalog_id') != catalog_id
            or spatial.get('catalog_edition') != catalog_id.rpartition(':')[0]
            or zone.get('state') != 'ok' or zone.get('coverage') != 'full'
            or zone.get('scope') not in ('reference_point', 'reference_parcel', 'reference_boundary')
            or not zone.get('dataset_edition')):
        return refs
    labels = {re.sub(r'\s+', '', value) for value in zone.get('classifications', []) if isinstance(value, str)}
    allowed = {'제1종전용주거지역', '제2종전용주거지역', '제1종일반주거지역',
               '제2종일반주거지역', '제3종일반주거지역', '준주거지역'}
    if not labels or not labels <= allowed:
        return refs
    # The current spatial lookup can be newer than the catalog plan. Keep its
    # date separate from the plan and use legislation as of that reference date.
    try:
        observed = date.fromisoformat(str(zone.get('observed_at'))[:10]).isoformat()
        reference = max(observed, plan['reference_date'])
    except (ValueError, TypeError):
        return refs
    if reference > date.today().isoformat():
        return refs
    legal_refs = legal
    if legal.get('reference_date') != reference or not legal.get('evidence'):
        try:
            legal_refs = retrieve_legal(source, site_id=plan['site_id'], reference_date=reference,
                                        review_topics=['development_scale'], expected_reference=True)
        except (ValueError, KeyError, TypeError, OSError, InventoryUnavailable):
            return refs
    province = ((project.get('basic_information') or {}).get('fields') or {}).get('시도')
    is_seoul = province in ('서울', '서울시', '서울특별시')
    for metric, key, field, label, municipal_article, national_article, _, numerators in metrics:
        if metric not in needed:
            continue
        for law, article in ([('L14', municipal_article)] if is_seoul else []) + [('L02', national_article)]:
            rows = [row for row in legal_refs.get('evidence', [])
                    if row.get('law_id') == law and row.get('article_id') == article
                    and row.get('method') == 'direct' and row.get('topic') == 'development_scale']
            if len(rows) != 1:
                continue
            law_row = rows[0]
            caps = []
            for zoning in sorted(labels):
                suffix = r'(\d+)퍼센트' if law == 'L14' else r'(?:\d+퍼센트\s*이상\s*)?(\d+)퍼센트\s*이하'
                matches = re.findall(r'^\s*\d+\.\s*' + re.escape(zoning)
                                     + r'\s*:\s*' + suffix + r'\s*source, request, ratio, scale):
    project = source.get('project_review') or {}
    plan = request['plan']
    if project.get('identity_conflict'):
        return {}
    trial = deepcopy(plan)
    q = c1.calculate(plan)['values']
    residential = (plan.get('project_scope_type') in ('redevelopment', 'reconstruction', 'urban_env_residential', 'residential_improvement')
                   or (q['total_units'] or 0) > 0)
    ratio_used = ratio or (STANDARD_GFA_M2 if residential else None)
    details = {}
    total = q['total_units']
    if total is None and ratio_used:
        available_gfa = q['total_gfa_m2']
        if available_gfa is None and q['far_counted_gfa_m2'] is not None:
            available_gfa = q['far_counted_gfa_m2'] / STANDARD_COUNTED_GFA_SHARE
        if available_gfa:
            total = _rounded(available_gfa / ratio_used)
            if total > 0:
                trial['total_units'] = total
                details['estimated_total_units'] = dict(status='assumed', value=total,
                    basis='gfa_per_household', counted_gfa_share=str(STANDARD_COUNTED_GFA_SHARE)
                        if q['total_gfa_m2'] is None else None)
    if total and ratio_used and q['total_gfa_m2'] is None:
        known = sum(c1.number(trial['areas'].get(k), k) or 0
                    for k in ('above_grade_excluded_m2', 'below_grade_gfa_m2'))
        minimum = (q['far_counted_gfa_m2'] or 0) + known
        estimated_gfa = max(total * ratio_used, minimum)
        trial['areas']['assumed_total_gfa_m2'] = format(estimated_gfa, '.4f')
        details['total_gfa'] = dict(status='assumed', value=trial['areas']['assumed_total_gfa_m2'],
                                    basis='reference_median' if ratio else 'standard_scenario',
                                    m2_per_household=str(ratio_used), sample_count=scale.get('sample_count') if ratio else 0,
                                    source=dict(edition=scale.get('edition')) if ratio else None)
    if details and not _apply(request, trial, POLICY):
        details.clear()
    plan = request['plan']
    q = c1.calculate(plan)['values']
    if not q['total_units'] or not residential:
        return details
    if all(q[key] is not None for key in ('general_sale_units', 'member_units', 'rental_units')):
        return details
    total = int(q['total_units'])
    trial = deepcopy(plan)
    allocations = trial.get('allocations') or dict.fromkeys(ALLOCATION_KEYS)
    trial['allocations'] = allocations
    for key, q_key in zip(ALLOCATION_KEYS, ('general_sale_units', 'member_units', 'rental_units')):
        if allocations.get(key) is None and q[q_key] is not None:
            allocations[key] = int(q[q_key])
    member = None
    if allocations['member_including_reserved'] is None:
        proxy = member_input_preview(source, plan)
        if proxy and proxy['value'] <= total - sum(value or 0 for value in allocations.values()):
            member = proxy
            allocations['member_including_reserved'] = member['value']
    budget = total - sum(value or 0 for value in allocations.values())
    missing = [key for key in ALLOCATION_KEYS if allocations[key] is None]
    if budget < 0 or not missing:
        return details
    # A single blank bucket is a residual. With two or more blanks apply
    # standard shares only within the remaining supply; retain existing zeroes.
    for key, share in (('rental', STANDARD_RENTAL_SHARE), ('general_sale', STANDARD_SALE_SHARE)):
        if key in missing and len(missing) > 1:
            value = min(budget, _rounded(total * share))
            allocations[key] = value
            budget -= value
            missing.remove(key)
    allocations[missing[0]] = budget
    if _apply(request, trial, POLICY):
        details['expected_allocations'] = dict(status='assumed', values=allocations,
            basis='residual_with_standard_shares_if_needed', member_reference=member,
            standard_rental_share=str(STANDARD_RENTAL_SHARE), standard_general_sale_share=str(STANDARD_SALE_SHARE))
    return details
, law_row['text'], re.M)
                if len(matches) == 1 and 0 < int(matches[0]) <= (100 if metric == 'bcr_percent' else 1000):
                    caps.append(int(matches[0]))
            if len(caps) != len(labels):
                continue
            value = str(min(caps))
            source_row = {k: law_row.get(k) for k in ('law_id', 'article_id', 'version_id', 'document_id',
                          'source_url', 'effective_date', 'article_effective_date', 'retained_sha256')}
            source_row['reference_date'] = reference
            detail = dict(status='assumed', value=value,
                          label=label + ('(조례 상한 기준)' if law == 'L14' else '(시행령 상한 기준)'),
                          basis='municipal_ordinance_upper_bound' if law == 'L14' else 'national_decree_upper_bound',
                          zoning=sorted(labels), zoning_source=deepcopy(zone), source=source_row, applied=False)
            # For mixed known zones, the lower ceiling is a conservative
            # scenario, not an area-weighted legal threshold.
            current = request['plan']
            if current['areas'].get('legal_site_area_m2') and not any(
                    current['areas'].get(k) is not None for k in (field, *numerators)):
                trial = deepcopy(current)
                trial['areas'][field] = value
                detail['applied'] = _apply(request, trial, 'legal:' + ':'.join(
                    str(law_row[k]) for k in ('law_id', 'version_id', 'article_id', 'retained_sha256')))
            refs[metric] = detail
            break
    return refs


def complete_expected_plan(source, request, ratio, scale):
    project = source.get('project_review') or {}
    plan = request['plan']
    if project.get('identity_conflict'):
        return {}
    trial = deepcopy(plan)
    q = c1.calculate(plan)['values']
    residential = (plan.get('project_scope_type') in ('redevelopment', 'reconstruction', 'urban_env_residential', 'residential_improvement')
                   or (q['total_units'] or 0) > 0)
    ratio_used = ratio or (STANDARD_GFA_M2 if residential else None)
    details = {}
    total = q['total_units']
    if total is None and ratio_used:
        available_gfa = q['total_gfa_m2']
        if available_gfa is None and q['far_counted_gfa_m2'] is not None:
            available_gfa = q['far_counted_gfa_m2'] / STANDARD_COUNTED_GFA_SHARE
        if available_gfa:
            total = _rounded(available_gfa / ratio_used)
            if total > 0:
                trial['total_units'] = total
                details['estimated_total_units'] = dict(status='assumed', value=total,
                    basis='gfa_per_household', counted_gfa_share=str(STANDARD_COUNTED_GFA_SHARE)
                        if q['total_gfa_m2'] is None else None)
    if total and ratio_used and q['total_gfa_m2'] is None:
        known = sum(c1.number(trial['areas'].get(k), k) or 0
                    for k in ('above_grade_excluded_m2', 'below_grade_gfa_m2'))
        minimum = (q['far_counted_gfa_m2'] or 0) + known
        estimated_gfa = max(total * ratio_used, minimum)
        trial['areas']['assumed_total_gfa_m2'] = format(estimated_gfa, '.4f')
        details['total_gfa'] = dict(status='assumed', value=trial['areas']['assumed_total_gfa_m2'],
                                    basis='reference_median' if ratio else 'standard_scenario',
                                    m2_per_household=str(ratio_used), sample_count=scale.get('sample_count') if ratio else 0,
                                    source=dict(edition=scale.get('edition')) if ratio else None)
    if details and not _apply(request, trial, POLICY):
        details.clear()
    plan = request['plan']
    q = c1.calculate(plan)['values']
    if not q['total_units'] or not residential:
        return details
    if all(q[key] is not None for key in ('general_sale_units', 'member_units', 'rental_units')):
        return details
    total = int(q['total_units'])
    trial = deepcopy(plan)
    allocations = trial.get('allocations') or dict.fromkeys(ALLOCATION_KEYS)
    trial['allocations'] = allocations
    for key, q_key in zip(ALLOCATION_KEYS, ('general_sale_units', 'member_units', 'rental_units')):
        if allocations.get(key) is None and q[q_key] is not None:
            allocations[key] = int(q[q_key])
    member = None
    if allocations['member_including_reserved'] is None:
        proxy = member_input_preview(source, plan)
        if proxy and proxy['value'] <= total - sum(value or 0 for value in allocations.values()):
            member = proxy
            allocations['member_including_reserved'] = member['value']
    budget = total - sum(value or 0 for value in allocations.values())
    missing = [key for key in ALLOCATION_KEYS if allocations[key] is None]
    if budget < 0 or not missing:
        return details
    # A single blank bucket is a residual. With two or more blanks apply
    # standard shares only within the remaining supply; retain existing zeroes.
    for key, share in (('rental', STANDARD_RENTAL_SHARE), ('general_sale', STANDARD_SALE_SHARE)):
        if key in missing and len(missing) > 1:
            value = min(budget, _rounded(total * share))
            allocations[key] = value
            budget -= value
            missing.remove(key)
    allocations[missing[0]] = budget
    if _apply(request, trial, POLICY):
        details['expected_allocations'] = dict(status='assumed', values=allocations,
            basis='residual_with_standard_shares_if_needed', member_reference=member,
            standard_rental_share=str(STANDARD_RENTAL_SHARE), standard_general_sale_share=str(STANDARD_SALE_SHARE))
    return details
