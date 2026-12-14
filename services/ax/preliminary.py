"""Construct an unadopted preliminary review using existing calculation boundaries."""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction

from domain.quantity import c1_engine
from domain.finance.construction_benchmarks import resolve_cost_assumption
from domain.finance.c1_finance_bridge import quantity_valuation
from services.review_ui.project_review import (
    initialize_development_plan, initialize_project_finance, regional_planned_allocations,
)
from services.review_ui.legal_retrieval import retrieve as retrieve_legal
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.project_spatial_evidence import project_spatial_evidence
from services.x1_consumer import session
from services.x1_consumer.finance_input import reason as semantic_reason
from services.x1_consumer.finance_input import unsupported_totals, sync_construction_semantic_scope
from services.data_adapter.service import digest
from services.review_ui.construction_benchmarks import build_cost_adoption_request, recommend_for_session
from services.x1_consumer.sessions import SessionError

from .comparables import (PURPOSES, benchmark_cohort, collect, expected_construction_recommendation,
                          reference, scale_evidence)
from .cohort_reselection import select_for_view
from .expected_finance import expected_finance
from .expected_development import (
    catalog_site_area, complete_expected_plan, expected_ratio_references, is_auto_contract_cost,
    reference_ratios, use_published_ratios,
)


def _purposes(intent):
    if set(intent) - {'path', 'purposes', 'conditions', 'fixed', 'fixed_values'}:
        raise SessionError('ax_invalid_purposes')
    purposes = intent.get('purposes')
    if 'purposes' not in intent and intent.get('path') == 'preliminary':
        purposes = ['construction_cost', 'construction_duration', 'development_scale', 'public_sale_revenue']
    if (not isinstance(purposes, list) or not purposes or
            any(not isinstance(p, str) or p not in PURPOSES | {'public_sale_revenue'} for p in purposes) or
            len(set(purposes)) != len(purposes)):
        raise SessionError('ax_invalid_purposes')
    return set(purposes)


def comparable_workflow(reverse, context, envelope, operation_id, intent):
    if 'cohort_filters' in intent:
        purposes = _purposes({key: value for key, value in intent.items() if key != 'cohort_filters'})
        if len(purposes) != 1 or not purposes <= {'construction_cost', 'construction_duration'} or set(intent) != {'path', 'purposes', 'cohort_filters'}:
            raise SessionError('ax_unsupported_cohort_purpose', 422)
        purpose = next(iter(purposes))
        try:
            selection = select_for_view(envelope['view'], purpose, intent['cohort_filters'])
        except ValueError as error:
            selection = dict(status='unsupported', reason=str(error))
        state = selection['status']
        status = {'reference_only': 'supported', 'insufficient_data': 'partial',
                  'needs_clarification': 'needs_clarification', 'unsupported': 'unsupported',
                  'unavailable': 'blocked'}[state]
        return dict(path='comparables', operation='cohort_reselection', status=status, operation_id=operation_id,
                    outcomes={purpose: state}, binding=dict(session_id=envelope['session_id'],
                    event_version=envelope['event_version']), purposes={purpose: dict(cohort_reselection=selection)},
                    reason=selection.get('reason'), clarification=selection.get('clarification'))
    purposes = _purposes(intent)
    if 'public_sale_revenue' in purposes or set(intent) != {'path', 'purposes'}:
        raise SessionError('ax_invalid_purposes')
    view = envelope['view']
    results = collect(view, purposes, standard=True)
    product = results.get('construction_cost') or {}
    cost = product.get('evidence') or {}
    source = view.get('source') or {}
    missing_benchmark_total = (cost.get('classification') in ('supported_benchmark', 'reference_only')
                               and cost.get('unit_rate_p50_krw_m2') is not None
                               and cost.get('area_basis') == 'total_gfa_m2')
    proxy_needed = (cost.get('classification') == 'insufficient_data'
                    and cost.get('normalized_scope') == 'residential_improvement')
    if (not (source.get('project_review') or {}).get('identity_conflict')
            and cost.get('total_construction_cost_krw') is None
            and (missing_benchmark_total or proxy_needed)):
        try:
            request = initialize_development_plan(source, deepcopy(view['request']))
            if view['request']['plan'].get('total_units') is not None:
                request['plan']['total_units'] = view['request']['plan']['total_units']
            catalog_id = (source.get('project_review') or {}).get('catalog_id')
            spatial = {}
            if catalog_id:
                try:
                    spatial = project_spatial_evidence(catalog_id)
                except (InventoryUnavailable, ValueError, OSError):
                    pass
            assumptions = {}
            try:
                regional = fill_regional_allocations(source, request, dict(path='preliminary'), expected_report=True)
                if regional:
                    assumptions['regional_planned_allocations'] = regional
                prepare_expected_development(source, request, spatial,
                                             {'construction_cost', 'development_scale'}, {}, [], assumptions)
            except (InventoryUnavailable, SessionError, ValueError, TypeError, KeyError, OSError):
                # Preserve the existing scale fallback when an optional reference is unavailable.
                request = deepcopy(view['request'])
                assumptions = {}
            inputs = recommend_for_session(dict(view, request=request))['inputs_used']
            plan = request['plan']
            if plan.get('total_units') is None and inputs.get('households'):
                plan['total_units'] = inputs['households']
                plan['evidence_status'] = 'assumed'
            scale = scale_evidence(inputs, plan['reference_date'], expected_report=True)
            assumptions.update(complete_expected_plan(source, request, scale.get('gfa_per_household_m2'), scale))
            gfa = c1_engine.calculate(request['plan'])['values']['total_gfa_m2']
            if gfa is not None:
                # Recollect the cost and its cohort together on the same detached plan.
                try:
                    enriched = collect(dict(view, request=request), {'construction_cost'},
                                       standard=True, expected_report=True,
                                       expected_cost=True)['construction_cost']
                except (InventoryUnavailable, SessionError, ValueError, TypeError, KeyError, OSError):
                    # Keep a same-source fallback, but bind its target area and cohort together.
                    fallback_inputs = dict(product['inputs_used'], total_gfa_m2=str(gfa))
                    estimated = resolve_cost_assumption(**fallback_inputs)
                    if (estimated.get('source_ref') != cost.get('source_ref')
                            or estimated.get('total_construction_cost_krw') is None):
                        return comparison_result(envelope, operation_id, results)
                    try:
                        cohort = benchmark_cohort(estimated, fallback_inputs, plan['reference_date'], reference())
                    except (InventoryUnavailable, ValueError, TypeError, KeyError, OSError):
                        # The original static population is still valid for the same source.
                        # Only its target-specific nearest-case selection is no longer valid.
                        cohort = dict(product.get('benchmark_cohort') or {},
                                      target_total_gfa_m2=None, closest=[], closest_status='unavailable',
                                      closest_reason='target_cohort_refresh_failed')
                    enriched = dict(product, evidence=estimated, inputs_used=fallback_inputs,
                                    benchmark_cohort=cohort)
                if (enriched['evidence'].get('classification') in ('supported_benchmark', 'reference_only')
                        and enriched['evidence'].get('total_construction_cost_krw') is not None):
                    enriched['expected_total'] = dict(
                        status='assumed', total_gfa_m2=str(gfa),
                        area_evidence=assumptions.get('total_gfa') or dict(basis='existing_plan_total_gfa'))
                    results['construction_cost'] = enriched
        except (InventoryUnavailable, SessionError, ValueError, TypeError, KeyError, OSError):
            # A failed optional estimate must not erase the observed benchmark.
            pass
    return comparison_result(envelope, operation_id, results)


def comparison_result(envelope, operation_id, results):
    outcomes = {}
    for purpose, item in results.items():
        if purpose.startswith('construction_'):
            state = item['evidence']['classification']
            if state not in ('direct_contract_evidence', 'supported_benchmark', 'reference_only') and (item.get('contract_history') or {}).get('histories'):
                state = 'partial'
        elif purpose == 'development_scale':
            state = item['classification']
        else:
            state = item['state']
        outcomes[purpose] = state
    ready = {'direct_contract_evidence', 'supported_benchmark', 'reference_only'}
    status = ('supported' if all(state in ready for state in outcomes.values()) else
              'partial' if any(state in ready | {'partial'} for state in outcomes.values()) else
              'insufficient_evidence')
    return dict(path='comparables', status=status, operation_id=operation_id, outcomes=outcomes,
                binding=dict(session_id=envelope['session_id'], event_version=envelope['event_version']),
                purposes=results)


AREA = {'assumed_total_gfa_m2', 'assumed_far_gfa_m2', 'assumed_far_percent',
        'assumed_bcr_percent'}
ALLOCATION = {'general_sale', 'member_including_reserved', 'rental'}
CONDITIONS = AREA | ALLOCATION | {'total_units', 'housing_units'}


def validate_partial_allocations(plan):
    total = plan.get('total_units')
    allocations = plan.get('allocations') or {}
    known = [v for v in allocations.values() if type(v) is int]
    if type(total) is int and sum(known) > total:
        raise ValueError('known allocations exceed total units')
    products = plan.get('products')
    if type(total) is int and products is not None:
        public = sum(row['units'] for row in products if type(row.get('units')) is int)
        if public > total or (allocations.get('general_sale') is not None
                              and public > allocations['general_sale']):
            raise ValueError('known product units exceed available allocation')
        if public + sum(v for k, v in allocations.items()
                        if k != 'general_sale' and type(v) is int) > total:
            raise ValueError('known products and other allocations exceed total units')


def apply_conditions(request, intent):
    changes, fixed = intent.get('conditions', {}), intent.get('fixed', [])
    if (not isinstance(changes, dict) or set(changes) - CONDITIONS or not isinstance(fixed, list)
            or any(not isinstance(k, str) or k not in CONDITIONS for k in fixed)
            or set(changes) & set(fixed)):
        raise SessionError('ax_unsupported_or_fixed_condition', 422)
    far_fields = {'assumed_far_percent', 'assumed_far_gfa_m2'}
    if len(far_fields & changes.keys()) > 1 or (far_fields & changes.keys() and far_fields & set(fixed)):
        raise SessionError('ax_conflicting_development_conditions', 422)
    plan = request['plan']
    original = deepcopy(plan)
    if ('general_sale' in changes and 'housing_units' not in changes and
            changes['general_sale'] != (plan.get('allocations') or {}).get('general_sale')):
        if 'housing_units' in fixed:
            raise SessionError('ax_conflicting_development_conditions', 422)
        # The old notice quantities cannot be applied to a different allocation.
        # Reuse the existing reviewed supply prototype path if eligible.
        plan['products'] = None
        request['scenario']['price_rows'] = None
    for key, value in changes.items():
        if key in AREA:
            if not isinstance(value, str) or c1_engine.number(value, key, positive=True) is None:
                raise ValueError('invalid area')
            if key == 'assumed_total_gfa_m2' and plan['areas'].get(key) != value:
                plan['areas']['observed_total_gfa_m2'] = None
            if key in ('assumed_far_percent', 'assumed_far_gfa_m2'):
                plan['areas']['observed_far_gfa_m2'] = None
                plan['areas']['assumed_far_gfa_m2' if key == 'assumed_far_percent' else 'assumed_far_percent'] = None
            if key == 'assumed_bcr_percent':
                plan['areas']['building_footprint_m2'] = None
            plan['areas'][key] = value
        elif key == 'housing_units':
            products = plan.get('products') or []
            if not isinstance(value, dict) or set(value) - {r['type_id'] for r in products}:
                raise ValueError('unknown housing type')
            for product in products:
                if product['type_id'] not in value:
                    continue
                units = value[product['type_id']]
                if type(units) is not int or units < 0:
                    raise ValueError('invalid housing units')
                product['units'] = units
                prices = [r for r in request['scenario'].get('price_rows') or []
                          if r['type_id'] == product['type_id']]
                if len(prices) > 1:
                    # Do not invent new floor-specific quantities; leave valuation unknown.
                    request['scenario']['price_rows'] = None
                    continue
                if prices:
                    prices[0]['units'] = units
        else:
            if type(value) is not int or value < (1 if key == 'total_units' else 0):
                raise ValueError('invalid units')
            if key == 'total_units':
                plan[key] = value
            else:
                if plan.get('allocations') is None:
                    plan['allocations'] = dict(general_sale=None, rental=None, member_including_reserved=None)
                plan['allocations'][key] = value
    derived = {}
    if 'housing_units' in changes and 'general_sale' not in changes and 'general_sale' not in fixed:
        products = plan.get('products') or []
        if products and all(type(row.get('units')) is int for row in products):
            if plan.get('allocations') is None:
                plan['allocations'] = dict(general_sale=None, rental=None, member_including_reserved=None)
            value = sum(row['units'] for row in products)
            if value != plan['allocations']['general_sale']:
                plan['allocations']['general_sale'] = value
                derived['general_sale'] = dict(value=value, basis='sum_of_explicit_candidate_housing_units')
    allocations = plan.get('allocations') or {}
    # Preserve explicit/fixed member quantities. Where remaining inputs are known,
    # only the candidate residual member/reserved count changes; never infer
    # general-sale demand from a total count alone.
    if (({'total_units', 'general_sale', 'rental'} & changes.keys() or 'general_sale' in derived)
            and 'member_including_reserved' not in changes and 'member_including_reserved' not in fixed
            and allocations.get('member_including_reserved') is None
            and all(type(v) is int for v in (plan.get('total_units'), allocations.get('general_sale'),
                                            allocations.get('rental')))):
        value = plan['total_units'] - allocations['general_sale'] - allocations['rental']
        if value < 0:
            raise ValueError('allocation conservation')
        if value != allocations.get('member_including_reserved'):
            allocations['member_including_reserved'] = value
            derived['member_including_reserved'] = dict(value=value,
                basis='candidate_total_minus_general_sale_and_rental', status='assumed',
                limitation='Not an observed member count or entitlement.')
    validate_partial_allocations(plan)
    if plan != original:
        plan['evidence_status'] = 'assumed'
    return changes, fixed, derived


def fill_regional_allocations(source, request, intent, *, expected_report=False):
    """Use same-row regional plan quantities only where official/user inputs are absent."""
    changes = set(intent.get('conditions') or {})
    fixed = set(intent.get('fixed') or [])
    if (changes | fixed) & (ALLOCATION | {'total_units', 'housing_units'}):
        return None
    plan = request['plan']
    allocations = plan.get('allocations') or {}
    if not expected_report and (plan.get('products') is not None or allocations.get('general_sale') is not None
                                or plan.get('evidence_status') == 'assumed'):
        return None
    data = (regional_planned_allocations(source, include_redevelopment_proxy=True, allow_linked=True)
            if expected_report else regional_planned_allocations(source))
    if not data or (not expected_report and data['source']['reference_date'] != plan['reference_date']):
        return None
    total, rental, member = data['total_units'], data['rental'], data['planned_member_units']
    if plan.get('total_units') not in (None, total):
        return None
    if any(allocations.get(key) is not None and value is not None and allocations[key] != value
           for key, value in (('rental', rental), ('member_including_reserved', member))):
        return None
    trial = deepcopy(plan)
    trial['total_units'] = total
    if trial.get('allocations') is None:
        trial['allocations'] = dict.fromkeys(ALLOCATION)
    values = trial['allocations']
    if values['rental'] is None:
        values['rental'] = rental
    # Known official member/reserved count takes precedence. The regional
    # planned member count is not a confirmed entitlement or reserved count.
    if values['member_including_reserved'] is None and member is not None:
        values['member_including_reserved'] = member
    # Only an eligible same-row existing-household count may substitute for
    # missing planned/official allocation; explicit source rental zero is valid.
    proxy = data.get('existing_households')
    proxy_id = data.get('existing_households_evidence_id')
    use_proxy = (values['member_including_reserved'] is None and type(rental) is int
                 and type(proxy) is int and proxy > 0 and bool(proxy_id))
    if use_proxy:
        values['member_including_reserved'] = proxy
    if values['general_sale'] is None and all(
            type(values[key]) is int for key in ('member_including_reserved', 'rental')):
        residual = total - values['member_including_reserved'] - values['rental']
        if residual < 0:
            return None
        values['general_sale'] = residual
    if trial == plan:
        return None
    trial['evidence_status'] = 'assumed'
    trial['evidence_ids'].append(data['evidence_id'])
    if use_proxy:
        trial['evidence_ids'].append(proxy_id)
    try:
        validate_partial_allocations(trial)
        c1_engine.calculate(trial)
    except (ValueError, TypeError):
        return None
    request['plan'] = trial
    return dict(status='assumed',
                basis=('same_row_existing_household_proxy_residual' if use_proxy
                       else 'same_row_plan_allocation_residual'),
                source=data['source'], values=deepcopy(values), total_units=total,
                **(dict(existing_households=proxy, existing_households_evidence_id=proxy_id)
                   if use_proxy else {}),
                limitation=('Existing households are a proxy for member/reserved allocation, not an actual member count, entitlement or contribution denominator. Other/reserved allocations are unverified; residual is approximate.'
                            if use_proxy else 'Planned counts, not actual allocation or entitlement. Other/reserved allocations are unverified; residual is approximate.'))


def fill_supply(request, market, fixed, *, use_notice_prices=True):
    plan, scenario = request['plan'], request['scenario']
    if plan.get('products') is not None or scenario.get('price_rows') or 'housing_units' in fixed:
        return None
    total = (plan.get('allocations') or {}).get('general_sale')
    if type(total) is not int or total <= 0:
        return None
    supply = market.get('reviewed_supply') or {}
    prototypes = (supply.get('mix_prototypes') or supply.get('prototypes') or [])
    for prototype in prototypes:
        models = sorted(prototype['models'], key=lambda row: tuple(row['key']))
        if any(not m.get('exclusive_m2') or not m.get('supply_m2') for m in models):
            continue
        ids = [m['key'][-1] for m in models]
        if len(set(ids)) != len(ids):
            continue
        shares = [Fraction(total * (m['general_units'] + m['special_units']),
                           prototype['public_sale_units']) for m in models]
        counts = [int(x) for x in shares]
        order = sorted(range(len(models)), key=lambda i: (counts[i] - shares[i], ids[i]))
        for i in order[:total - sum(counts)]:
            counts[i] += 1
        trial = deepcopy(plan)
        trial['evidence_status'] = 'assumed'
        trial['products'] = [dict(type_id=k, permit_type_id=k, units=n, allocation='general_sale',
                                  private_m2=str(m['exclusive_m2']), supply_m2=str(m['supply_m2']))
                             for k, n, m in zip(ids, counts, models) if n]
        try:
            c1_engine.calculate(trial)
        except c1_engine.ContractError:
            continue
        request['plan'] = trial
        prices = {k: m.get('max_advertised_price_krw') for k, m in zip(ids, models)}
        scenario['price_rows'] = [
            dict(row_id='ax-notice-' + row['type_id'], type_id=row['type_id'], floor=None,
                 units=row['units'], price_krw=prices[row['type_id']] if
                 use_notice_prices and type(prices[row['type_id']]) is int and prices[row['type_id']] > 0 else None)
            for row in trial['products']]
        return prototype['source']
    return None


def condition_values(plan, keys):
    values = {}
    for key in keys:
        if key in AREA:
            values[key] = plan['areas'].get(key)
        elif key in ALLOCATION:
            values[key] = (plan.get('allocations') or {}).get(key)
        elif key == 'housing_units':
            products = plan.get('products')
            values[key] = None if products is None else {row['type_id']: row['units'] for row in products}
        else:
            values[key] = plan.get(key)
    return values


def legal_evidence(source, plan, purposes, changes):
    topics = {'development_scale', 'area_definition'}
    if 'public_sale_revenue' in purposes or ({'total_units', 'housing_units'} | ALLOCATION) & changes.keys():
        topics.add('housing_mix')
    if {'assumed_far_percent', 'assumed_far_gfa_m2'} & changes.keys():
        topics.add('far_relaxation')
    try:
        return retrieve_legal(source, site_id=plan['site_id'], reference_date=plan['reference_date'],
                              review_topics=sorted(topics))
    except (ValueError, KeyError, TypeError, OSError):
        return dict(status='unavailable', dependency='#426', applicability='needs_expert',
                    legal_outcome='needs_expert', current_legal_threshold=None,
                    activation_enabled=False, review_topics=sorted(topics),
                    reason='legal_retrieval_unavailable',
                    legal_constraints=dict(status='unavailable', constraints=[], missing=[
                        dict(reason='legal_retrieval_unavailable')]))



def _published_scale_references(source, plan):
    """Reuse bound regulatory ratios, not parcel registry or a legal maximum."""
    if not source or not source.get('project_review'):
        return {}
    from services.review_ui.project_regulatory_evaluation import evaluate_project_regulations
    try:
        evaluated = evaluate_project_regulations(source)
        if evaluated['binding']['status'] != 'verified':
            return {}
        result = {}
        for metric, key in (('FAR', 'far_percent'), ('BCR', 'bcr_percent')):
            ratio = evaluated['ratios'][metric]
            if ratio['status'] != 'observed':
                continue
            rows = [row for row in ratio['observations']
                    if row.get('published_percent') and row['arithmetic'].get('source_verified')
                    and row['evidence'].get('reference_date')
                    and row['evidence']['reference_date'] <= plan['reference_date']]
            if not rows:
                continue
            latest = max(row['evidence']['reference_date'] for row in rows)
            rows = [row for row in rows if row['evidence']['reference_date'] == latest]
            values = {(Decimal(row['published_percent']), row['arithmetic'].get('legal_site_area'),
                       row['arithmetic'].get('scope'), row.get('definition')) for row in rows}
            if len(values) == 1:
                result[key] = rows[0]
        return result
    except (ValueError, KeyError, TypeError, AttributeError, ArithmeticError):
        return {}


def apply_legal_constraints(request, legal, purposes, changes, fixed, *, source=None, expected_report=False):
    """Use conditional ordinary limits only for a missing scale candidate.

    Existing observed/user values remain intact; a reference limit is not
    permission, an expected design, or an actual approved building size.
    """
    applied = []
    locked = set(changes) | set(fixed)
    published = _published_scale_references(source, request['plan'])
    for constraint in (legal.get('legal_constraints') or {}).get('constraints', []):
        metric = constraint['metric']
        if metric not in ('far_percent', 'bcr_percent') or constraint['operator'] != '<=':
            continue
        plan = request['plan']
        q = c1_engine.calculate(plan)['values']
        is_far = metric == 'far_percent'
        field = 'assumed_far_percent' if is_far else 'assumed_bcr_percent'
        q_key = 'mathematical_far_percent' if is_far else 'bcr_percent'
        coupled = {field, 'assumed_far_gfa_m2'} if is_far else {field}
        before = q[q_key]
        cap = c1_engine.number(constraint['value'], field, positive=True)
        numerator = constraint['numerator']
        before_area = q[numerator]
        if coupled & set(changes):
            prior_kind = 'user_requested'
        elif coupled & set(fixed):
            prior_kind = 'user_fixed'
        elif any(plan['areas'].get(k) is not None for k in
                 ({'assumed_far_percent', 'assumed_far_gfa_m2'} if is_far else {field})):
            prior_kind = 'existing_assumption'
        elif plan['areas'].get('observed_far_gfa_m2' if is_far else 'building_footprint_m2') is not None:
            prior_kind = 'existing_area_observation_or_input'
        else:
            prior_kind = 'derived_or_missing'
        row = dict(constraint=constraint, candidate_field=field, quantity_field=q_key,
                   before_value=None if before is None else str(before),
                   before_area_m2=None if before_area is None else str(before_area),
                   before_source_kind=prior_kind)
        applied.append(row)
        official = published.get(metric)
        official_value = None
        if official:
            row['published_plan_reference'] = official
            observed = official['arithmetic']
            reference_area = c1_engine.number(observed.get('legal_site_area'), 'legal_site_area_m2', positive=True)
            expected_definition = ('far_counted_floor_area_over_site_area' if is_far
                                   else 'footprint_over_site_area')
            if (reference_area is not None and reference_area == q['legal_site_area_m2']
                    and official.get('definition') == expected_definition
                    and observed.get('scope') and 'legal_site_area_m2' not in changes
                    and observed.get('arithmetic_status') != 'differs_from_published'):
                official_value = c1_engine.number(official['published_percent'], field, positive=True)
                row['comparable_published_percent'] = str(official_value)
        if before is not None:
            row['status'] = ('conditional_limit_conflict' if before > cap else 'within_conditional_limit')
            row['fixed_or_requested'] = bool(coupled & locked)
            continue
        if coupled & locked:
            row['status'] = 'unconfirmed_fixed_or_requested'
            continue
        if 'development_scale' not in purposes:
            row['status'] = 'not_requested_scale_scenario'
            continue
        areas = plan['areas']
        if not q['legal_site_area_m2']:
            row['status'] = 'missing_legal_site_area'
            continue
        # Never discard observed numerators or pre-existing assumptions, even
        # when the ratio itself cannot be computed.
        fields = ('observed_far_gfa_m2', 'assumed_far_gfa_m2', 'assumed_far_percent') if is_far else (
            'building_footprint_m2', 'assumed_bcr_percent')
        if any(areas.get(key) is not None for key in fields):
            row['status'] = 'existing_area_preserved'
            continue
        trial = deepcopy(plan)
        if official and official_value is None and not expected_report:
            row['status'] = 'published_plan_reference_not_comparable'
            continue
        trial['areas'][field] = str(official_value) if official_value is not None else constraint['value']
        trial['evidence_status'] = 'assumed'
        if official_value is not None:
            evidence = official['evidence']
            ref = 'published-plan:' + ':'.join(str(evidence.get(k)) for k in
                                               ('document_id', 'edition', 'source_sha256'))
        else:
            evidence = constraint['evidence']
            ref = 'legal:' + ':'.join(str(evidence[k]) for k in
                                     ('law_id', 'version_id', 'article_id', 'retained_sha256'))
        if ref not in trial['evidence_ids']:
            trial['evidence_ids'].append(ref)
        try:
            c1_engine.calculate(trial)
        except c1_engine.ContractError as exc:
            row['reason'] = str(exc)
            row['status'] = 'not_applied_c1_conflict'
            if official_value is None and is_far and str(exc) == 'known FAR components exceed assumed counted GFA':
                row['status'] = 'conditional_limit_conflict'
                row['known_components_exceed_limit'] = True
                row['fixed_or_requested'] = bool(locked & ({'housing_units', 'total_units'} | ALLOCATION))
            continue
        request['plan'] = trial
        row['status'] = 'applied_published_reference' if official_value is not None else 'applied_conditional'
        row['basis'] = ('published_plan_ratio_assumption_not_current_legal_limit' if official_value is not None
                        else 'conditional_upper_bound_scenario_not_expected_design')
    return applied


def finalize_legal_constraints(application, quantity):
    values = (quantity or {}).get('values') or {}
    for row in application:
        metric = row['quantity_field']
        value = values.get(metric)
        row['after_value'] = None if value is None else str(value)
        area = values.get(row['constraint']['numerator'])
        row['after_area_m2'] = None if area is None else str(area)
        row['area_delta_m2'] = (str(area - Decimal(row['before_area_m2']))
                                if area is not None and row['before_area_m2'] is not None else None)
        row['delta'] = (str(value - Decimal(row['before_value']))
                        if value is not None and row['before_value'] is not None else None)
        if row.get('known_components_exceed_limit'):
            row['final_check'] = 'above_conditional_limit'
        elif value is None:
            row['final_check'] = 'unconfirmed'
        else:
            cap = c1_engine.number(row['constraint']['value'], metric, positive=True)
            if value > cap and row.get('comparable_published_percent') is not None and (
                    value == Decimal(row['comparable_published_percent'])):
                row['final_check'] = 'matches_published_plan_above_general_reference'
            else:
                row['final_check'] = 'above_conditional_limit' if value > cap else 'within_conditional_limit'
    return application


def prepare_expected_development(source, request, spatial, purposes, changes, fixed, assumptions):
    """Shared AX expected-plan inputs and legal references, on a detached request only."""
    plan = request['plan']
    project = source.get('project_review') or {}
    catalog_id = project.get('catalog_id')
    basic = project.get('basic_information') or {}
    raw_total = (basic.get('fields') or {}).get('공급 예정 세대수')
    if (not project.get('identity_conflict') and catalog_id
            and basic.get('catalog_edition') == catalog_id.rpartition(':')[0]
            and basic.get('status') == 'observed' and plan.get('total_units') is None
            and isinstance(raw_total, str) and raw_total.isascii() and raw_total.isdecimal()
            and 0 < int(raw_total) < 10**9):
        trial = deepcopy(plan)
        trial['total_units'] = int(raw_total)
        trial['evidence_status'] = 'assumed'
        trial['evidence_ids'].append(catalog_id)
        try:
            validate_partial_allocations(trial)
            c1_engine.calculate(trial)
        except (ValueError, TypeError):
            pass
        else:
            request['plan'] = plan = trial
            assumptions['catalog_total_units'] = dict(status='assumed', value=int(raw_total),
                source={key: basic.get(key) for key in ('reference_date', 'source_url', 'catalog_edition')})
    if catalog_area := catalog_site_area(source, request):
        assumptions['reference_site_area'] = catalog_area
        plan = request['plan']
    boundary = (spatial or {}).get('boundary') or {}
    if (catalog_id and not project.get('identity_conflict')
            and (spatial or {}).get('catalog_id') == catalog_id
            and (spatial or {}).get('catalog_edition') == catalog_id.rpartition(':')[0]
            and boundary.get('scope') == 'reference_boundary'
            and boundary.get('boundary_id') and boundary.get('source_version')
            and plan['areas'].get('legal_site_area_m2') is None):
        trial = deepcopy(plan)
        try:
            area = c1_engine.number(str(boundary.get('area_m2')), 'legal_site_area_m2', positive=True)
            trial['areas']['legal_site_area_m2'] = format(area, 'f')
            trial['evidence_status'] = 'assumed'
            trial['evidence_ids'].append(str(boundary['boundary_id']))
            c1_engine.calculate(trial)
        except (ValueError, TypeError):
            pass
        else:
            request['plan'] = trial
            assumptions['reference_site_area'] = dict(status='assumed', value=format(area, 'f'),
                basis='reference_boundary_area', source=deepcopy(boundary))
    published_refs = _published_scale_references(source, request['plan'])
    published = use_published_ratios(request, published_refs)
    if published:
        assumptions['published_plan_ratios'] = dict(status='observed', source=published)
    # Same-project planned ratio precedes generic zoning ceilings.
    if not published_refs.get('far_percent'):
        assumptions.update(reference_ratios(source, request))
    legal = legal_evidence(source, request['plan'], purposes, changes)
    legal_application = apply_legal_constraints(request, legal, purposes, changes, fixed, source=source,
                                                expected_report=True)
    ratio_refs = expected_ratio_references(source, request, spatial, legal, legal_application,
                                            published_refs, assumptions.get('catalog_far'))
    if ratio_refs:
        assumptions['expected_ratios'] = ratio_refs
    return legal, legal_application


def preliminary_workflow(reverse, context, envelope, operation_id, intent, *, shared_comparisons=None,
                         report_baseline=None, expected_report=False, spatial=None, macro=None, project_pf=None):
    purposes = _purposes(intent)
    if expected_report and (report_baseline is None or intent.get('conditions') or intent.get('fixed') or intent.get('fixed_values')):
        raise SessionError('ax_invalid_expected_report_policy')
    view = envelope['view']
    source = view.get('source') or {}
    request = initialize_development_plan(source, deepcopy(view['request']))
    original_total = view['request']['plan'].get('total_units')
    if original_total is not None:
        request['plan']['total_units'] = original_total
    initialized_plan = deepcopy(request['plan'])
    numeric = intent.get('fixed_values', {})
    if (not isinstance(numeric, dict) or set(numeric) - {'total_units', 'general_sale_units'}
            or any(type(value) is not int or value <= 0 for value in numeric.values())):
        raise SessionError('ax_invalid_fixed_values', 422)
    numeric = {'general_sale' if field == 'general_sale_units' else field: value
               for field, value in numeric.items()}
    if numeric:
        baseline_values = condition_values(view['request']['plan'], numeric)
        if any(baseline_values[field] is None for field in numeric):
            raise SessionError('ax_fixed_conditions_missing', 422)
        if any(baseline_values[field] != value for field, value in numeric.items()):
            raise SessionError('ax_conflicting_development_conditions', 422)
        if not isinstance(intent.get('fixed', []), list):
            raise SessionError('ax_unsupported_or_fixed_condition', 422)
        condition_intent = dict(intent, fixed=list(intent.get('fixed', [])) + list(numeric))
    else:
        condition_intent = intent
    try:
        changes, fixed, derived = apply_conditions(request, condition_intent)
        fixed_values = condition_values(view['request']['plan'], fixed)
        if condition_values(request['plan'], fixed) != fixed_values:
            raise ValueError('fixed condition changed during initialization')
        c1_engine.calculate(request['plan'])
    except (ValueError, TypeError):
        raise SessionError('ax_conflicting_development_conditions', 422) from None
    assumptions = {}
    if 'public_sale_revenue' in purposes:
        regional = fill_regional_allocations(source, request, intent, expected_report=expected_report)
        if regional:
            assumptions['regional_planned_allocations'] = regional
    if expected_report:
        legal, legal_application = prepare_expected_development(
            source, request, spatial, purposes, changes, fixed, assumptions)
    else:
        legal = legal_evidence(source, request['plan'], purposes, changes)
        legal_application = apply_legal_constraints(request, legal, purposes, changes, fixed, source=source)
    legal_changed = any(row['status'] in ('applied_conditional', 'applied_published_reference')
                        for row in legal_application)
    if legal_changed:
        assumptions['legal_scale'] = dict(status='assumed', basis=(
            'published_plan_ratio_reference' if any(row['status'] == 'applied_published_reference'
                                                   for row in legal_application)
            else 'conditional_ordinary_ordinance_upper_bound_scenario'))
    plan = request['plan']
    baseline_plan = view['request']['plan']
    physical_change = not expected_report and (bool(changes) or legal_changed) and (plan.get('total_units') != initialized_plan.get('total_units') or
                       any(plan['areas'].get(k) != initialized_plan['areas'].get(k) for k in AREA) or
                       any(plan.get(k) != initialized_plan.get(k) for k in ('allocations', 'products')))
    if physical_change:
        # Use only already bound price rows for unchanged housing types. This
        # is a fixed-price comparison, not a new observed notice.
        base_evidence = request['budget']['base_evidence']
        old_sale = base_evidence['general_sale']
        rows = request['scenario'].get('price_rows') or []
        if rows and any(row.get('price_krw') is not None for row in rows):
            base_evidence['general_sale'] = dict(old_sale, status='assumed',
                note='Existing bound per-unit prices held constant for the candidate; not a new observed notice.')
            assumptions['fixed_sale_prices'] = dict(status='assumed', basis='existing_bound_price_rows',
                                                     source=old_sale.get('source_ref'))
        else:
            base_evidence['general_sale'] = dict(status='unknown', source_ref=None,
                as_of=None, vat_basis='unknown', note=None)
        for key in ('p32_price_adoption', 'p32_price_adoptions'):
            request.pop(key, None)
        if not rows:
            request.pop('sale_price_benchmarks', None)
        request.pop('p33_construction_total', None)
        request.pop('construction_observed_evidence', None)
        old_cost = base_evidence['construction']
        scope = ((request.get('semantic_scope') or {}).get('cost_finance') or {}).get('construction') or {}
        # Only reuse a total-GFA unit rate whose existing Finance scope is
        # already explicit; other bases require the existing benchmark path.
        keep_rate = (request['scenario'].get('construction_rate_krw_m2') is not None
                     and plan.get('construction_basis') == 'total_gfa_m2'
                     and old_cost.get('vat_basis') in ('included', 'excluded', 'not_applicable')
                     and scope.get('includes_finance') is False
                     and bool(old_cost.get('source_ref')))
        benchmark = request.get('construction_benchmark')
        if benchmark is not None:
            benchmark.pop('duration', None)
        if keep_rate:
            base_evidence['construction'] = dict(old_cost, status='assumed',
                note='Existing total-GFA unit rate held constant for the candidate; not a revised contract.')
            assumptions['fixed_construction_rate'] = dict(status='assumed', basis='existing_total_gfa_unit_rate',
                source=old_cost['source_ref'], value=request['scenario']['construction_rate_krw_m2'])
            sync_construction_semantic_scope(request)
        else:
            request['scenario']['construction_rate_krw_m2'] = None
            plan['construction_basis_area_m2'] = None
            base_evidence['construction'] = dict(status='unknown', source_ref=None,
                as_of=None, vat_basis='unknown', note=None)
            if benchmark is not None:
                benchmark.pop('cost', None)
            sync_construction_semantic_scope(request, preserve_includes_finance=False)
        before = c1_engine.calculate(initialized_plan)['values']
        after = c1_engine.calculate(plan)['values']
        retained = {key: after[key] for key in ('total_gfa_m2', 'far_counted_gfa_m2')
                    if before[key] is not None and before[key] == after[key]}
        if initialized_plan.get('total_units') != plan.get('total_units') and retained:
            assumptions['retained_development_areas'] = dict(status='assumed', values=retained,
                basis='unchanged_baseline_area', limitation='Area per household changes; design feasibility is unverified.')
    rows = request['scenario'].get('price_rows')
    needs_market = ('public_sale_revenue' in purposes and
                    (not plan.get('products') or not rows or
                     any(row.get('price_krw') is None or row.get('units') is None for row in rows)))
    wanted = purposes - {'public_sale_revenue'}
    if needs_market:
        wanted.add('market')
    if 'construction_cost' in purposes:
        wanted.add('development_scale')
    # Reuse observations only for an identical request and complete purpose set.
    if (shared_comparisons is not None and wanted <= shared_comparisons.keys()
            and (expected_report or request == view['request'])):
        evidence = deepcopy({key: shared_comparisons[key] for key in wanted})
    else:
        evidence = collect(dict(view, request=request), wanted, standard=True,
                           use_direct_cost=not physical_change, expected_report=expected_report)
    if physical_change and 'construction_cost' in evidence:
        evidence['construction_cost']['candidate_applicability'] = (
            'Original project contract evidence requires reassessment for the modified plan.')
    if derived:
        assumptions['derived_allocations'] = derived
    q = c1_engine.calculate(plan)
    scale = evidence.get('development_scale', {})
    ratio = scale.get('gfa_per_household_m2')
    if expected_report:
        assumptions.update(complete_expected_plan(source, request, ratio, scale))
        plan = request['plan']
        q = c1_engine.calculate(plan)
    if (not expected_report and 'construction_cost' in purposes and ratio and q['values']['total_gfa_m2'] is None
            and plan.get('total_units') and 'assumed_total_gfa_m2' not in fixed
            and not request.get('p33_construction_total')
            and (physical_change or evidence['construction_cost']['evidence'].get('total_construction_cost_krw') is None)
            and not (plan.get('construction_basis') == 'explicit' and
                     plan.get('construction_basis_area_m2') is not None)
            and not (source.get('project_review') or {}).get('identity_conflict')):
        trial = deepcopy(plan)
        trial['areas']['assumed_total_gfa_m2'] = format(plan['total_units'] * ratio, '.4f')
        trial['evidence_status'] = 'assumed'
        trial['evidence_ids'].extend(r['project_id'] for r in scale['observations'])
        try:
            c1_engine.calculate(trial)
        except c1_engine.ContractError:
            pass
        else:
            request['plan'] = trial
            plan = trial
            assumptions['total_gfa'] = dict(value=trial['areas']['assumed_total_gfa_m2'],
                                            evidence='development_scale', status='assumed',
                                             source={key: scale.get(key) for key in ('reference_date', 'source_url', 'edition')})
    if needs_market:
        market_ev = evidence.get('market', {})
        if expected_report and plan.get('products') is None:
            supply = fill_supply(request, market_ev, fixed, use_notice_prices=False)
            if supply is None and (plan.get('allocations') or {}).get('general_sale'):
                standard_models = [
                    dict(key=['59'], exclusive_m2='59', supply_m2='82', general_units=60, special_units=0),
                    dict(key=['84'], exclusive_m2='84', supply_m2='110', general_units=40, special_units=0)]
                standard_source = dict(edition='ax_expected_report_v1', basis='standard_housing_mix_59_84',
                                       reference_date=plan['reference_date'], sample_count=0)
                model = dict(models=standard_models, public_sale_units=100, source=standard_source)
                supply = fill_supply(request, {'reviewed_supply': {'prototypes': [model]}}, fixed,
                                     use_notice_prices=False)
            if supply:
                assumptions['housing_units'] = dict(source=supply, status='assumed')
                plan = request['plan']
        if plan.get('products') is not None:
            from services.market_intelligence.sale_price_benchmark import populate_sale_price_benchmarks
            request, sale_bench_res = populate_sale_price_benchmarks(
                source,
                request,
                create_missing_rows=True,
                expected_report=expected_report,
                market_comparison_data=market_ev.get('area_comparison'),
                reviewed_supply=market_ev.get('reviewed_supply'),
            )
            applied_bench_rows = (request.get('sale_price_benchmarks') or {}).get('rows') or {}
            expanded_refs = (request.get('sale_price_benchmarks') or {}).get('references') or {}
            if applied_bench_rows:
                assumptions['sale_price_benchmarks'] = {
                    'benchmark_version': request['sale_price_benchmarks'].get('benchmark_version'),
                    'region': request['sale_price_benchmarks'].get('region'),
                    'source_edition': request['sale_price_benchmarks'].get('source_edition'),
                    'rows': deepcopy(applied_bench_rows),
                    'unresolved_types': [
                        item['type_id'] for item in sale_bench_res.get('rows', [])
                        if item.get('eligibility_status') not in ('eligible', 'preserved', 'expected_reference')
                    ],
                }
            if expanded_refs:
                assumptions['sale_price_reference_alternatives'] = {
                    'benchmark_version': request['sale_price_benchmarks'].get('benchmark_version'),
                    'region': request['sale_price_benchmarks'].get('region'),
                    'source_edition': request['sale_price_benchmarks'].get('source_edition'),
                    'applied_to_baseline': False,
                    'rows': deepcopy(expanded_refs),
                }
        elif not expected_report and (supply := fill_supply(request, market_ev, fixed)):
            assumptions['housing_units'] = dict(source=supply, status='assumed')
            assumptions['sale_prices'] = dict(source=supply, status='assumed',
                basis='comparable_notice_max_advertised_price', vat_basis='unknown')
            request['budget']['base_evidence']['general_sale'] = dict(
                status='assumed', source_ref=supply['edition'], as_of=supply['reference_date'],
                vat_basis='unknown', note='Comparable maximum advertised prices, preview only.')
    if (physical_change and 'construction_cost' in purposes
            and request['scenario'].get('construction_rate_krw_m2') is None):
        cost = evidence['construction_cost']['evidence']
        if cost.get('classification') == 'supported_benchmark' and cost.get('unit_rate_p50_krw_m2') is not None:
            request = build_cost_adoption_request(request, {'cost': cost}, confirmation='auto_initial')
            assumptions['construction_rate'] = dict(status='assumed', source=cost.get('source_ref'),
                                                   basis='eligible_candidate_benchmark')
    request = initialize_project_finance(source, request, cost='construction_cost' in purposes and not physical_change,
                                         duration='construction_duration' in purposes and not physical_change,
                                         sale_prices=False)
    if expected_report:
        cost = request['budget']['base_evidence']['construction']
        replace_auto = is_auto_contract_cost(request) and semantic_reason(request)
        no_cost = (request['scenario'].get('construction_rate_krw_m2') is None
                   and not request.get('p33_construction_total'))
        if (replace_auto or no_cost) and c1_engine.calculate(request['plan'])['values']['total_gfa_m2']:
            rec = expected_construction_recommendation(dict(view, request=request))
            if rec.get('expected_cost_proxy'):
                assumptions['construction_cost_proxy'] = rec['expected_cost_proxy']
            if rec['cost'].get('unit_rate_p50_krw_m2') is not None:
                if replace_auto:
                    assumptions['construction_cost_reference_replaced'] = dict(
                        status='assumed', basis='observed_cost_scope_unresolved', source=deepcopy(cost))
                request = build_cost_adoption_request(
                    request, rec, preserve_construction_basis=request['plan'].get('construction_basis_area_m2') is not None,
                    confirmation='auto_initial')
    finance = None
    baseline_is_expected = report_baseline and report_baseline.reference.get('report_basis') == 'expected_report'
    if expected_report or (baseline_is_expected and request != view['request']):
        if baseline_is_expected and (report_baseline.provenance['assumptions'].get('expected') or {}).get('financing'):
            # Recompute AX interest only; retain the original fees for each month.
            request['finance']['schedule'] = [dict(row, interest_paid=None)
                for row in (request['finance'].get('schedule') or [])]
        try:
            request, expected_assumptions, finance = expected_finance(
                request, source.get('project_review') or {}, macro, project_pf)
        except (ValueError, TypeError, KeyError):
            pass
        else:
            assumptions.update(expected_assumptions)
    if condition_values(request['plan'], fixed) != fixed_values:
        raise SessionError('ax_conflicting_development_conditions', 422)
    missing, limitations = [], ([] if expected_report else [
        'Candidate is a preview until explicit approval creates a separate session.',
        'Legal applicability remains unconfirmed and requires expert review.',
        'Comparable notice maximum prices yield a hypothetical revenue scenario, not a verified target price, legal ceiling, revenue forecast or approved Finance input.',
    ])
    if physical_change:
        limitations.append('Retained prices, rates, areas and schedules are comparison assumptions, not revised observed terms. Previous direct contract totals and duration evidence require reassessment.')
        if 'construction_duration' in purposes:
            missing.append('candidate_construction_duration_evidence')
    if 'development_scale' in purposes and not scale.get('observations'):
        missing.append('eligible_scope_and_edition_matched_development_scale')
    if needs_market and 'sale_prices' not in assumptions and 'sale_price_benchmarks' not in assumptions:
        missing.append('reviewed_initial_supply_prototype_and_price_binding')
        limitations.append('Revenue requires compatible price rows with an eligible price basis.')
    try:
        validate_partial_allocations(request['plan'])
        quantity = c1_engine.calculate(request['plan'])
    except (c1_engine.ContractError, TypeError):
        quantity = None
        missing.append('valid_development_plan')
        limitations.append('C1 quantity calculation is unavailable for the supplied inputs.')
    finalize_legal_constraints(legal_application, quantity)
    legal_conflict = any(row['final_check'] == 'above_conditional_limit'
                         and row.get('fixed_or_requested') for row in legal_application)
    if legal_conflict:
        limitations.append('Requested or fixed condition exceeds an ordinary conditional reference limit; retained for independent comparison, not a constrained alternative.')
    any_legal_conflict = any(row['final_check'] == 'above_conditional_limit' for row in legal_application)
    if any_legal_conflict:
        missing.append('conditional_legal_limit_conflict_review')
        limitations.append('A retained or requested candidate exceeds a conditional reference limit; no legal applicability or compliance conclusion is made.')
    if {'construction_cost', 'public_sale_revenue'} & purposes:
        try:
            if finance is not None:
                pass  # Already evaluated by the detached expected-finance path.
            elif report_baseline is not None and request == view['request']:
                finance = report_baseline.result
                if finance is None:
                    missing.append(report_baseline.provenance['reason'])
            else:
                finance = session.calculate(request, session.binding(request))
        except (ValueError, TypeError, KeyError):
            missing.append('valid_finance_inputs')
            limitations.append('Finance calculation is unavailable for the supplied inputs.')
        if finance:
            missing.extend(item for item in finance.get('missing_inputs', []) if item not in missing)
    line_values = {line['id']: line.get('economic_total') for line in (finance or {}).get('lines', [])}
    metrics = (finance or {}).get('scoped_metrics') or {}
    unavailable = (finance or {}).get('unavailable_metrics') or {}
    invalid = unsupported_totals(request) if (finance or {}).get('semantic_reason') else set()
    cost_value = (line_values.get('construction', metrics.get('cost_before_finance'))
                  if 'cost_before_finance' not in invalid and 'cost_before_finance' not in unavailable else None)
    revenue_value = (line_values.get('general_sale', metrics.get('revenue'))
                     if 'revenue' not in invalid and 'revenue' not in unavailable else None)
    notice_ceiling = None
    if 'sale_prices' in assumptions:
        try:
            _, valuation = quantity_valuation(request['plan'], request['scenario'])
            notice_ceiling = valuation['general_sale_revenue_krw']
        except c1_engine.ContractError:
            pass
        if notice_ceiling is None:
            missing.append('complete_notice_price_rows')
    if 'construction_cost' in purposes and cost_value is None:
        missing.append('eligible_direct_cost_or_rate_and_construction_area')
    duration = (request.get('construction_benchmark') or {}).get('duration')
    schedule = request.get('project_schedule') or {}
    has_duration = not physical_change and bool(duration or (schedule.get('construction_start') and schedule.get('construction_end')))
    supported = {
        'construction_cost': cost_value is not None,
        'public_sale_revenue': revenue_value is not None,
        'construction_duration': has_duration,
        'development_scale': bool(scale.get('observations')) or legal_changed,
        'market': 'observations' in evidence.get('market', {}),
    }
    outcomes = {p: 'supported' if supported[p] else 'insufficient_evidence' for p in sorted(purposes)}
    status = ('supported' if all(supported[p] for p in purposes) else
              'partial' if any(supported[p] for p in purposes) or assumptions or notice_ceiling is not None else 'insufficient_evidence')
    if any_legal_conflict and status == 'supported':
        status = 'partial'
    approval = None
    approval_reason = None
    approval_request = request
    approval_scope = 'candidate_request'
    if 'sale_prices' in assumptions:
        # Explicitly expose a quantity-only alternative; the reference valuation
        # remains in the preview, never in the adopted request.
        approval_request = deepcopy(request)
        for row in approval_request['scenario'].get('price_rows') or []:
            row['price_krw'] = None
        approval_request['budget']['base_evidence']['general_sale'] = dict(
            status='unknown', source_ref=None, as_of=None, vat_basis='unknown', note=None)
        approval_scope = 'development_conditions_excluding_notice_reference_prices'
    if report_baseline is not None:
        approval_reason = 'read_only_report'
    elif legal_conflict:
        approval_reason = 'conditional_legal_limit_conflicts_with_requested_or_fixed_condition'
    elif quantity is None or finance is None and {'construction_cost', 'public_sale_revenue'} & purposes:
        approval_reason = 'candidate_validation_unavailable'
    elif not source.get('project_review') or source['project_review'].get('identity_conflict'):
        approval_reason = 'project_identity_unconfirmed'
    elif approval_request == view['request']:
        approval_reason = 'candidate_unchanged'
    else:
        approval = dict(path='preliminary_apply', preview_intent=deepcopy(intent),
                        event_version=envelope['event_version'], scope=approval_scope,
                        candidate_hash=digest(dict(session_id=envelope['session_id'],
                            event_version=envelope['event_version'], source_snapshot=view['snapshot_id'],
                            request=approval_request, intent=intent, scope=approval_scope)))
    return dict(path='preliminary', status=status, operation_id=operation_id,
                approval=approval, approval_reason=approval_reason,
                approval_candidate_request=approval_request if approval and approval_scope != 'candidate_request' else None,
                outcomes=outcomes, assumptions=assumptions, requested_conditions=changes, fixed=fixed,
                legal=legal, legal_constraint_application=legal_application, fixed_values=fixed_values,
                baseline_plan=deepcopy(baseline_plan),
                baseline_quantity=view.get('quantity_result'), baseline_finance=view.get('result'),
                binding=dict(session_id=envelope['session_id'], event_version=envelope['event_version'],
                             revision=view['revision'], source_snapshot=view['snapshot_id']),
                construction_cost_krw=cost_value if 'construction_cost' in purposes else None,
                public_sale_revenue_krw=revenue_value if 'public_sale_revenue' in purposes else None,
                construction_duration=duration if 'construction_duration' in purposes else None,
                notice_price_ceiling_revenue_krw=notice_ceiling, candidate_request=request, evidence=evidence, quantity=quantity, finance=finance,
                missing_inputs=missing, limitations=limitations)
