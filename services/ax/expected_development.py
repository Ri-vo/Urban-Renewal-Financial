"""Fill missing AX development quantities using the existing C1 contract."""
from copy import deepcopy
import json
from decimal import Decimal, ROUND_HALF_UP

from domain.quantity import c1_engine as c1
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.pf_adoption import _evaluate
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
    # C1 requires a denominator; keep the reported FAR unset if it has none.
    if not trial['areas'].get('legal_site_area_m2') or not _apply(request, trial, field['evidence_id']):
        return {}
    return {'catalog_far': dict(status='assumed', value=field['value'], source=regional['source'])}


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
