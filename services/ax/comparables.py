"""Purpose-specific, read-only access to existing benchmark and market evidence."""
from urllib.parse import urlencode
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import json
from pathlib import Path
from statistics import median

from services.market_intelligence.analysis import evidence_version
from services.market_intelligence.repository import get_sites

from services.market_intelligence.geographic import address_region, parse, query
from services.review_ui.construction_benchmarks import recommend_for_session
from domain.finance.construction_benchmarks import resolve_cost_assumption

from .standard_comparisons import contract_history, market_comparison


PURPOSES = frozenset({'construction_cost', 'construction_duration', 'development_scale', 'market'})


def _dates(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _dates(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_dates(item) for item in value]
    return value


@lru_cache(maxsize=1)
def reference():
    return json.loads(Path(__file__).with_name('research_reference_v1.json').read_text(encoding='utf8'),
                      parse_float=Decimal)



# Membership copied from the R3 producer's usable_residential_vat_excluded
# population at this research edition, not from the five displayed examples.
# Original: experiments/r3-benchmark-validation-consolidation/scripts/run_r3_validation.py
# and experiments/r3-construction-cost-assumptions/data/normalized_construction_cost_samples.json.
_COST_COHORT_EDITION = 'f2e587ccee6c766683e78d4f6722d144271e7164'
_COST_COHORT_VERSION = 'urf-r3-consolidated-lookup-rules-v1'
_COST_COHORT_MEMBERS = {
    'new_2024_2026': {
        'seoul': '003 005 006 010 013 018 019 020 026 027 028 035 043 046 049 057 076',
        'non_seoul': '022 031 032 033 042 054 056',
    },
    'amended_legacy_2024_2026': {
        'seoul': '023 037 039 044 058 059 060 075',
        'non_seoul': '004 011 036 048 050',
    },
}


def benchmark_cohort(item, inputs, as_of, data):
    """Expose the selected static benchmark's actual members, without new aggregation."""
    if item.get('classification') == 'direct_contract_evidence':
        return dict(status='not_applicable', reason='direct_contract_not_benchmark')
    regime, key = item.get('contract_regime'), item.get('selected_key')
    groups = _COST_COHORT_MEMBERS.get(regime) or {}
    if (item.get('classification') not in ('supported_benchmark', 'reference_only')
            or not groups or key not in ('seoul', 'non_seoul', 'nationwide')
            or item.get('benchmark_version') != _COST_COHORT_VERSION
            or data.get('edition') != _COST_COHORT_EDITION
            or item.get('source_ref') != f'{_COST_COHORT_VERSION}:cost:{key}:{regime}'
            or item.get('area_basis') != 'total_gfa_m2' or item.get('vat_basis') != 'excluded'
            or item.get('reference_month') != data.get('reference_month')
            or str(item.get('reference_index_value')) != str(data.get('reference_index_value'))):
        return dict(status='unavailable', reason='benchmark_cohort_not_linked')
    ids = ['COST-' + value for group in (groups.values() if key == 'nationwide' else [groups[key]])
           for value in group.split()]
    ids.sort()
    by_id = {row['sample_id']: row for row in data['cost']}
    rows = [by_id[value] for value in ids if value in by_id]
    if (len(by_id) != len(data['cost']) or len(rows) != len(ids)
            or len(rows) != item.get('sample_n')
            or any(row.get('contract_regime') != regime or row.get('vat_basis') != 'excluded'
                   or not row.get('total_gfa_m2') or row.get('adj_2026_10_krw_m2') is None
                   for row in rows)):
        return dict(status='unavailable', reason='benchmark_cohort_members_missing_or_incompatible')
    # Never silently cut a static population for an earlier review date.
    if not as_of or not item.get('as_of') or as_of < item['as_of'] or any(
            row['price_reference_date'] > as_of for row in rows):
        return dict(status='unavailable', reason='benchmark_cohort_after_reference_date')
    try:
        target = Decimal(str(inputs['total_gfa_m2'])) if inputs.get('total_gfa_m2') is not None else None
    except (InvalidOperation, ValueError):
        target = None
    closest = []
    if target is not None and target.is_finite() and target > 0:
        ordered = sorted(rows, key=lambda row: (
            abs(Decimal(str(row['total_gfa_m2'])) - target), row['sample_id']))
        closest = [dict(sample_id=row['sample_id'],
                        gfa_difference_m2=Decimal(str(row['total_gfa_m2'])) - target)
                   for row in ordered[:3]]
    return dict(status='reference_only', cohort_ref=dict(
                    benchmark_version=item['benchmark_version'], source_ref=item['source_ref'],
                    research_edition=data['edition'], selected_key=key, contract_regime=regime,
                    sample_ids=ids),
                sample_count=len(rows), observations=rows,
                p50_krw_m2=item['unit_rate_p50_krw_m2'],
                reference_month=item['reference_month'], reference_index_value=item['reference_index_value'],
                area_basis=item['area_basis'], vat_basis=item['vat_basis'], as_of=item['as_of'],
                target_total_gfa_m2=target if closest else None, closest=closest,
                closest_status='reference_only' if closest else 'unavailable',
                closest_reason=None if closest else 'target_total_gfa_missing',
                selection_basis='absolute_total_gfa_difference_within_selected_benchmark_cohort',
                limitation='Static R3 benchmark members; nearest cases are illustrative, not a new estimate.')


def scale_evidence(inputs, as_of, *, expected_report=False):
    data = reference()
    households = inputs['households']
    gfa = Decimal(inputs['total_gfa_m2']) if inputs['total_gfa_m2'] else None
    province = inputs['province'] or ''
    rows = [r for r in data['scale'] if r['use_approval_date'] <= as_of and
            r['households'] > 0 and r['gross_floor_area_m2'] > 0]
    eligible = [r for r in rows if households and province.startswith(r['province'])
                and households / 2 <= r['households'] <= households * 2]
    if expected_report and len(eligible) < 3:
        comparable = [r for r in rows if not households or households / 2 <= r['households'] <= households * 2]
        eligible = comparable
    rows = eligible
    rows.sort(key=lambda r: (
        not province.startswith(r['province']),
        abs(r['gross_floor_area_m2'] - gfa) if gfa else 0,
        abs(r['households'] - households) if households else 0,
        abs(r['max_above_ground_floors'] - inputs['above_floors']) if inputs['above_floors'] else 0,
        abs(r['max_underground_floors'] - inputs['below_floors']) if inputs['below_floors'] is not None else 0,
        r['project_id']))
    selected = [dict(r, gfa_per_household_m2=Decimal(r['gross_floor_area_m2']) / r['households'])
                for r in rows[:5]]
    usable = len(selected) >= 3
    return dict(classification='reference_only' if selected else 'insufficient_data',
                observations=selected, sample_count=len(selected), edition=data['edition'],
                scope=('retained_reference_cohort' if expected_report else 'same_province_similar_scale'),
                gfa_per_household_m2=median([r['gfa_per_household_m2'] for r in selected]) if usable else None,
                selection_rationale='Recent recap/title projects ordered by region, GFA, households and floors.',
                missing_fields=[] if usable else ['local_scale_matched_gfa_ratio'],
                exclusion_reasons=['Non-recap and pre-2020 projects excluded from the retained cohort.'],
                limitations=['Completed Seoul apartments; redevelopment subtype is unconfirmed.',
                             'Reference ratio is not a validated project prediction.'])


def supply_references(region, as_of, target_units, *, expected_report=False,
                      sites=None, project_site=None):
    prototypes, responses, follow_up, official = [], [], [], []
    if sites is None:
        sites = get_sites()
    if sites is None:
        return dict(state='unavailable', reason='reviewed_supply_snapshot_unavailable',
                    prototypes=[], competition=[], remaining_or_resupply=[])
    for key, entry in sites.items():
        supply = (entry.get('indicators') or {}).get('supply') or {}
        if supply.get('state') != 'observed' or supply.get('spatial_scope') != 'reviewed_site_binding':
            continue
        for notice in supply.get('announcements', []):
            day = notice.get('published_date')
            notice_region = address_region(notice.get('official_address'))
            same_project = project_site is not None and key == project_site
            if (not day or day > as_of or notice.get('state') != 'observed'
                    or (not same_project and (
                        not region or not notice_region or (notice_region != region and not expected_report)))):
                continue
            local = bool(notice_region and notice_region == region)
            source = dict(site=key, edition=evidence_version(entry), notice_key=notice['key'],
                          reference_date=day, provenance=notice.get('provenance'))
            if local and notice.get('kind') in ('remaining', 'resupply'):
                follow_up.append(dict(source=source, kind=notice['kind'], units=notice.get('notice_supply_units')))
            if local and notice.get('competition'):
                responses.append(dict(source=source, competition=notice['competition']))
            models = notice.get('models') or []
            if (notice.get('kind') != 'initial' or notice.get('models_state') != 'observed'
                    or not models or not all(type(m.get(k)) is int and m[k] >= 0
                                             for m in models for k in ('general_units', 'special_units'))):
                continue
            total = sum(m['general_units'] + m['special_units'] for m in models)
            if total > 0 and total == notice.get('notice_supply_units') == supply.get('new_supply_units'):
                if same_project:
                    if all(m.get('state') == 'observed' for m in models):
                        official.append(dict(source=dict(source, cohort_scope='selected_project'),
                                             models=models, public_sale_units=total))
                    continue
                scope = ('district' if local else
                         'province' if notice_region.split()[0] == region.split()[0] else 'national')
                prototypes.append(dict(source=dict(source, region=notice_region, cohort_scope=scope),
                                       models=models, public_sale_units=total))
    prototypes.sort(key=lambda p: (
        ('district', 'province', 'national').index(p['source']['cohort_scope']),
        abs(p['public_sale_units'] - target_units) if target_units else 0,
        p['source']['reference_date'], p['source']['site']))
    local_prototypes = [p for p in prototypes if p['source']['cohort_scope'] == 'district']
    # Require an unambiguous latest edition before using exact project quantities.
    latest_day = max((p['source']['reference_date'] for p in official), default=None)
    latest = [p for p in official if p['source']['reference_date'] == latest_day]
    selected = latest if len(latest) == 1 and latest[0]['public_sale_units'] == target_units else []
    mix = selected + prototypes[:5]
    return dict(state='reference_only' if local_prototypes else 'insufficient_data',
                reason=None if local_prototypes else 'no_eligible_initial_supply',
                prototypes=local_prototypes[:5], sample_count=len(local_prototypes), competition=responses,
                **(dict(mix_prototypes=mix, mix_sample_count=len(prototypes)) if expected_report else {}),
                remaining_or_resupply=follow_up,
                selection_rationale=('Reviewed initial notices by district, province, then national similarity.'
                                     if expected_report else
                                     'Reviewed initial notices in the same district with reconciled model totals.'))


def expected_construction_recommendation(view):
    """Use the same report-only cost policy for standalone and integrated estimates."""
    rec = recommend_for_session(view, use_direct_cost=False)
    plan = view['request']['plan']
    if rec['cost'].get('normalized_scope') == 'residential_improvement' and plan.get('total_units'):
        rec['cost'] = resolve_cost_assumption(
            province=None, project_type='redevelopment', households=plan['total_units'],
            total_gfa_m2=rec['inputs_used']['total_gfa_m2'])
        rec['expected_cost_proxy'] = dict(
            status='assumed', basis='national_residential_construction_proxy',
            original_scope='residential_improvement', sample_count=rec['cost'].get('sample_n'),
            source_ref=rec['cost'].get('source_ref'))
    return rec


def collect(view, purposes, *, standard=False, use_direct_cost=True, expected_report=False,
            expected_cost=False):
    """Return independent evidence sections without changing the review session."""
    result = {}
    project = (view.get('source') or {}).get('project_review') or {}
    vicinity = project.get('vicinity') or ''
    if isinstance(vicinity, dict):
        vicinity = vicinity.get('address') or ''
    region = address_region(vicinity)
    if not region:
        basic = (project.get('basic_information') or {}).get('fields') or {}
        region = ' '.join(filter(None, (basic.get('시도'), basic.get('시군구')))) or None
    if {'construction_cost', 'construction_duration', 'development_scale'} & purposes:
        recommendation = (expected_construction_recommendation(view) if expected_cost else
                          recommend_for_session(view) if use_direct_cost else
                          recommend_for_session(view, use_direct_cost=False))
        for purpose, key in (('construction_cost', 'cost'), ('construction_duration', 'duration')):
            if purpose in purposes:
                item = recommendation[key]
                result[purpose] = dict(evidence=item, inputs_used=recommendation['inputs_used'],
                                       unconfirmed_contract_candidates=recommendation['unconfirmed_contract_candidates'])
                if purpose == 'construction_cost' and recommendation.get('expected_cost_proxy'):
                    result[purpose]['expected_cost_proxy'] = recommendation['expected_cost_proxy']
        if 'development_scale' in purposes:
            result['development_scale'] = scale_evidence(recommendation['inputs_used'],
                                                         view['request']['plan']['reference_date'],
                                                         expected_report=expected_report)
        if 'construction_cost' in purposes:
            data = reference()
            inputs = recommendation['inputs_used']
            rows = [r for r in data['cost'] if r['contract_regime'] == inputs['contract_regime']
                    and r['price_reference_date'] <= view['request']['plan']['reference_date']]
            rows.sort(key=lambda r: (r['project_type'] != inputs['project_type'],
                                     r['province'] != inputs['province'], r['sample_id']))
            if standard:
                result['construction_cost']['benchmark_cohort'] = benchmark_cohort(
                    recommendation['cost'], inputs, view['request']['plan']['reference_date'], data)
            result['construction_cost']['historical_reference'] = dict(
                observations=rows[:5], sample_count=len(rows), edition=data['edition'],
                reference_month=data['reference_month'], reference_index_value=data['reference_index_value'],
                unit='KRW/m2', area_basis='total_gfa_m2',
                adjustment='Research-normalized KICT residential CCI values; reference only.')
    if standard and 'construction_cost' in purposes:
        try:
            result['construction_cost']['contract_history'] = (dict(state='unavailable', reason='project_identity_conflict')
                if project.get('identity_conflict') else _dates(contract_history(project, region, reference())))
        except Exception:
            result['construction_cost']['contract_history'] = dict(state='unavailable', reason='contract_history_retrieval_failed')
    if 'market' in purposes:
        if not region:
            result['market'] = dict(state='unsupported', reason='region_missing')
        else:
            try:
                # Defaults and source editions are owned by the P32 geographic contract.
                market = query(*parse(urlencode({'region': region})))
                result['market'] = dict(state='partial', observations=_dates(market),
                    limitations=['Regional supply candidates are not confirmed project relationships.',
                                 'Supply composition is not demand; competition is not a contract rate.',
                                 'Initial, remaining and resupply status requires a reviewed notice lineage.'])
            except Exception:
                result['market'] = dict(state='unavailable', reason='market_retrieval_failed',
                                        limitations=['Construction evidence is independent of market availability.'])
            try:
                plan = view['request']['plan']
                result['market']['reviewed_supply'] = supply_references(
                    region, plan['reference_date'], (plan.get('allocations') or {}).get('general_sale'),
                    expected_report=expected_report)
            except Exception:
                result['market']['reviewed_supply'] = dict(state='unavailable', reason='reviewed_supply_retrieval_failed')
    if standard and 'market' in purposes:
        try:
            result['market']['area_comparison'] = (_dates(market_comparison(region, result['market'].get('reviewed_supply') or {}))
                if region and not project.get('identity_conflict') else dict(state='unavailable', reason='region_or_identity_unconfirmed'))
        except Exception:
            result['market']['area_comparison'] = dict(state='unavailable', reason='area_comparison_retrieval_failed')
        if result['market']['area_comparison'].get('rows'):
            result['market']['state'] = 'partial'
    return result
