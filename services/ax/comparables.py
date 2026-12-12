"""Purpose-specific, read-only access to existing benchmark and market evidence."""
from urllib.parse import urlencode
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path
from statistics import median

from services.market_intelligence.analysis import evidence_version
from services.market_intelligence.repository import get_sites

from services.market_intelligence.geographic import address_region, parse, query
from services.review_ui.construction_benchmarks import recommend_for_session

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


def scale_evidence(inputs, as_of):
    data = reference()
    households = inputs['households']
    gfa = Decimal(inputs['total_gfa_m2']) if inputs['total_gfa_m2'] else None
    province = inputs['province'] or ''
    rows = [r for r in data['scale'] if r['use_approval_date'] <= as_of and
            r['households'] > 0 and r['gross_floor_area_m2'] > 0]
    eligible = [r for r in rows if households and province.startswith(r['province'])
                and households / 2 <= r['households'] <= households * 2]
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
                gfa_per_household_m2=median([r['gfa_per_household_m2'] for r in selected]) if usable else None,
                selection_rationale='Recent recap/title projects ordered by region, GFA, households and floors.',
                missing_fields=[] if usable else ['local_scale_matched_gfa_ratio'],
                exclusion_reasons=['Non-recap and pre-2020 projects excluded from the retained cohort.'],
                limitations=['Completed Seoul apartments; redevelopment subtype is unconfirmed.',
                             'Reference ratio is not a validated project prediction.'])


def supply_references(region, as_of, target_units):
    prototypes, responses, follow_up = [], [], []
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
            if (not day or day > as_of or address_region(notice.get('official_address')) != region
                    or notice.get('state') != 'observed'):
                continue
            source = dict(site=key, edition=evidence_version(entry), notice_key=notice['key'],
                          reference_date=day, provenance=notice.get('provenance'))
            if notice.get('kind') in ('remaining', 'resupply'):
                follow_up.append(dict(source=source, kind=notice['kind'], units=notice.get('notice_supply_units')))
            if notice.get('competition'):
                responses.append(dict(source=source, competition=notice['competition']))
            models = notice.get('models') or []
            if (notice.get('kind') != 'initial' or notice.get('models_state') != 'observed'
                    or not models or not all(type(m.get(k)) is int and m[k] >= 0
                                             for m in models for k in ('general_units', 'special_units'))):
                continue
            total = sum(m['general_units'] + m['special_units'] for m in models)
            if total > 0 and total == notice.get('notice_supply_units') == supply.get('new_supply_units'):
                prototypes.append(dict(source=source, models=models, public_sale_units=total))
    prototypes.sort(key=lambda p: (abs(p['public_sale_units'] - target_units) if target_units else 0,
                                   p['source']['reference_date'], p['source']['site']))
    return dict(state='reference_only' if prototypes else 'insufficient_data',
                reason=None if prototypes else 'no_eligible_initial_supply',
                prototypes=prototypes[:5], sample_count=len(prototypes), competition=responses,
                remaining_or_resupply=follow_up,
                selection_rationale='Reviewed initial notices in the same district with reconciled model totals.')


def collect(view, purposes, *, standard=False, use_direct_cost=True):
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
        recommendation = (recommend_for_session(view) if use_direct_cost else
                          recommend_for_session(view, use_direct_cost=False))
        for purpose, key in (('construction_cost', 'cost'), ('construction_duration', 'duration')):
            if purpose in purposes:
                item = recommendation[key]
                result[purpose] = dict(evidence=item, inputs_used=recommendation['inputs_used'],
                                       unconfirmed_contract_candidates=recommendation['unconfirmed_contract_candidates'])
        if 'development_scale' in purposes:
            result['development_scale'] = scale_evidence(recommendation['inputs_used'],
                                                         view['request']['plan']['reference_date'])
        if 'construction_cost' in purposes:
            data = reference()
            inputs = recommendation['inputs_used']
            rows = [r for r in data['cost'] if r['contract_regime'] == inputs['contract_regime']
                    and r['price_reference_date'] <= view['request']['plan']['reference_date']]
            rows.sort(key=lambda r: (r['project_type'] != inputs['project_type'],
                                     r['province'] != inputs['province'], r['sample_id']))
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
                    region, plan['reference_date'], (plan.get('allocations') or {}).get('general_sale'))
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
