"""Shared market-based sale price benchmark resolver and automatic lifecycle helpers.

Reuses P32 market intelligence, Standard AX #409 market comparison, reviewed
supply references, and scenario.price_rows without duplicating aggregation.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode, urlsplit

from services.market_intelligence.analysis import evidence_version
from services.market_intelligence.geographic import (
    address_region, area_band, parse as parse_market_query,
    query as query_geographic_market, region_name,
)
from services.market_intelligence.housing_review import MIN_COMPLEXES
from services.market_intelligence.market import distribution
from services.market_intelligence.repository import get_sites
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.x1_consumer.sessions import SessionError

BENCHMARK_VERSION = 'urf-sale-price-benchmark-v1'
MIN_TRANSACTIONS = 3
EXPANDED_LEVELS = (
    ('L2', 5, 10, 'comparable_expanded_area_transactions', 'area_normalized_district_expanded_area_transaction_median'),
    ('L3', 10, 5, 'comparable_expanded_age_transactions', 'area_normalized_district_expanded_age_transaction_median'),
    ('L4', 10, 15, 'comparable_expanded_age_area_transactions', 'area_normalized_district_expanded_age_area_transaction_median'),
)
EXPANDED_BENCHMARK_LEVELS = frozenset(level for level, *_ in EXPANDED_LEVELS)
EXPANDED_SOURCE_CLASSIFICATIONS = frozenset(cls for *_, cls, _ in EXPANDED_LEVELS)
LEGACY_SOURCE_CLASSIFICATIONS = frozenset({
    'official_project_sale_notice',
    'comparable_new_apartment_transactions',
    'comparable_initial_sale_notices',
})
TRANSACTION_SOURCE_CLASSIFICATIONS = frozenset({'comparable_new_apartment_transactions'}) | EXPANDED_SOURCE_CLASSIFICATIONS


def default_price_rows(plan: dict) -> list[dict]:
    """Generate unpriced general-sale rows from plan.products when scenario.price_rows is absent."""
    return [
        dict(row_id=f'studio-{i}', type_id=p['type_id'], units=p['units'], price_krw=None, floor='미지정')
        for i, p in enumerate(plan.get('products') or [])
        if isinstance(p, dict) and p.get('allocation') == 'general_sale'
        and isinstance(p.get('type_id'), str) and _pos_int(p.get('units'))
    ]


def _pos_dec(value) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        dec = Decimal(str(value).strip())
        return dec if dec.is_finite() and dec > 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _pos_int(value) -> int | None:
    return value if type(value) is int and value > 0 else None


def product_private_m2(request: dict, type_id: str | None) -> str | None:
    matches = [p.get('private_m2') for p in ((request.get('plan') or {}).get('products') or [])
               if isinstance(p, dict) and p.get('type_id') == type_id]
    dec = _pos_dec(matches[0]) if len(matches) == 1 else None
    return format(dec.normalize(), 'f') if dec is not None else None


def extract_project_region(source: dict | None) -> str | None:
    """Extract canonical '시도 시군구' district string from an X1 source payload."""
    if not isinstance(source, dict):
        return None
    project = source.get('project_review') or {}
    candidates: list[str] = []
    if isinstance(project, dict):
        vic = project.get('vicinity')
        if isinstance(vic, dict) and isinstance(vic.get('address'), str):
            candidates.append(vic['address'])
        elif isinstance(vic, str):
            candidates.append(vic)
        basic = (project.get('basic_information') or {}).get('fields') or {}
        reg = (project.get('regional_evidence') or {}).get('address') or {}
        for parts in ((basic.get('시도'), basic.get('시군구')), (reg.get('sido'), reg.get('sigungu'))):
            joined = ' '.join(s.strip() for s in parts if isinstance(s, str) and s.strip())
            if joined:
                candidates.append(joined)
        for val in (basic.get('소재지'), basic.get('시군구'), reg.get('address')):
            if isinstance(val, str) and val.strip():
                candidates.append(val.strip())
    records = source.get('records') or []
    if records and isinstance(records[0], dict):
        dist = ((records[0].get('fields') or {}).get('district') or {}).get('value')
        if isinstance(dist, str) and dist.strip():
            candidates.append(dist.strip())
    for raw in candidates:
        try:
            canonical = region_name(address_region(raw) or raw)
            if ' ' in canonical:
                return canonical
        except ValueError:
            continue
    return None


def _default_market_loader(region: str, *, allow_province=False) -> dict | None:
    try:
        canonical = region_name(region)
        if ' ' not in canonical and not allow_province:
            return None
        return query_geographic_market(
            *parse_market_query(urlencode(dict(region=canonical, area_min=1, area_max=1000))),
            include_regional=False, include_area_breakdown=True,
        )
    except (InventoryUnavailable, ValueError):
        return None


def _default_supply_loader(region: str, reference_date: str, target_units: int | None) -> dict | None:
    try:
        from services.ax.comparables import supply_references
        return supply_references(region, reference_date, target_units)
    except Exception:
        return None


def _normalize_market(packet: dict | None, comparison: dict | None) -> dict | None:
    if isinstance(comparison, dict) and comparison.get('rows') is not None:
        edition = ((comparison.get('market_sources') or {}).get('transactions') or {}).get('edition_id') or comparison.get('sample_version')
        return dict(rows=comparison.get('rows') or [], progressive_cohorts=comparison.get('progressive_cohorts') or {},
                    period=comparison.get('period'), districts=comparison.get('districts') or [], edition=edition)
    if isinstance(packet, dict):
        analysis = packet.get('analysis') or {}
        edition = ((packet.get('sources') or {}).get('transactions') or {}).get('edition_id') or analysis.get('sample_version')
        return dict(rows=analysis.get('area_price_breakdown') or [],
                    progressive_cohorts=analysis.get('progressive_cohorts') or {},
                    period=analysis.get('period'), districts=packet.get('districts') or [], edition=edition)
    return None


def load_evidence_bundle(
    source: dict,
    plan: dict,
    *,
    sites=None,
    market_comparison_data: dict | None = None,
    reviewed_supply: dict | None = None,
    market_loader=None,
    sites_loader=None,
    supply_loader=None,
    need_supply: bool = True,
) -> dict:
    """Fetch project sites, district market breakdown, and reviewed supply once (safe outside session lock)."""
    project = (source or {}).get('project_review') or {}
    if isinstance(project, dict) and project.get('identity_conflict'):
        return dict(region=None, sites=None, market=None, supply=None, unavailable=False)
    region = extract_project_region(source)
    unavailable = False
    if sites is None:
        try:
            sites = (sites_loader or get_sites)()
        except Exception:
            sites, unavailable = None, True
    if market_comparison_data is not None:
        market = _normalize_market(None, market_comparison_data)
    elif region:
        try:
            market = _normalize_market((market_loader or _default_market_loader)(region), None)
        except Exception:
            market, unavailable = None, True
    else:
        market = None
    supply = reviewed_supply
    if supply is None and need_supply and region and plan.get('reference_date'):
        try:
            supply = (supply_loader or _default_supply_loader)(
                region, plan['reference_date'], (plan.get('allocations') or {}).get('general_sale'),
            )
        except Exception:
            supply = None
    return dict(region=region, sites=sites, market=market, supply=supply, unavailable=unavailable)


def _expected_market_bundle(bundle, *, finance=False):
    """Same market fallback as AX, without mutating the historical bundle."""
    if 'finance_expected_bundle' in bundle:
        return bundle['finance_expected_bundle']
    result = dict(bundle, expected_report=True)
    local = result.get('market') or {}
    region = result.get('region')
    if region and (finance or (not local.get('districts') and not local.get('progressive_cohorts'))):
        province = region.split()[0]
        try:
            broader = _normalize_market(_default_market_loader(province, allow_province=True), None)
        except (InventoryUnavailable, OSError, ValueError, TypeError):
            broader = None
        if broader and (broader.get('rows') or broader.get('progressive_cohorts')):
            if finance:
                result['province_market'] = dict(broader, scope='province', region=province)
            elif broader.get('progressive_cohorts'):
                result['market'] = dict(broader, scope='province', region=province)
    return result


def load_finance_evidence_bundle(source, plan):
    bundle = load_evidence_bundle(source, plan)
    project = source.get('project_review') or {}
    if project.get('catalog_id') and not project.get('identity_conflict'):
        bundle = dict(bundle, finance_expected_bundle=_expected_market_bundle(bundle, finance=True))
    return bundle


def needs_finance_sale_prices(source, request):
    project = source.get('project_review') or {}
    if not project.get('catalog_id') or project.get('identity_conflict'):
        return False
    scenario, plan = request.get('scenario') or {}, request.get('plan') or {}
    rows = scenario.get('price_rows')
    if rows is None or rows == []:
        return bool(default_price_rows(plan))
    return isinstance(rows, list) and any(
        isinstance(row, dict) and row.get('price_krw') is None for row in rows)


def _matched_site(source: dict, sites: dict | None) -> tuple[str | None, dict | None]:
    project = (source or {}).get('project_review') or {}
    if not isinstance(sites, dict) or not isinstance(project, dict) or project.get('identity_conflict'):
        return None, None
    official_id = project.get('official_project_id')
    if not official_id:
        return None, None
    key = project.get('key')
    if isinstance(key, str) and isinstance(sites.get(key), dict) and (
        (sites[key].get('site', {}).get('official_ref') or [None])[-1] == official_id
    ):
        return key, sites[key]
    matches = [(k, v) for k, v in sites.items()
               if isinstance(v, dict) and (v.get('site', {}).get('official_ref') or [None])[-1] == official_id]
    return matches[0] if len(matches) == 1 else (None, None)


def _entry(row_id, type_id, area_str, *, uniform_across_floors=False, **fields) -> dict:
    base = dict(
        row_id=row_id, type_id=type_id, private_m2=area_str, resolved_price_krw=None,
        benchmark_level='L5',
        resolution_method=None, source_classification='unavailable', value_kind='unavailable',
        source_date=None, source_edition=None, geographic_scope=None, temporal_scope=None,
        transaction_count=None, complex_count=None, supporting_distribution_krw=None,
        supporting_unit_distribution_krw_m2=None, eligibility_status='unavailable',
        unavailability_reason=None, stale=False, uniform_across_floors=uniform_across_floors,
        confirmation='auto_benchmark',
    )
    base.update(fields)
    return base


def _resolve_official(site_key: str, entry: dict, type_id: str, area: Decimal | None, ref_date: str | None) -> dict | None:
    supply = (entry.get('indicators') or {}).get('supply') or {}
    if supply.get('state') != 'observed' or supply.get('spatial_scope') != 'reviewed_site_binding':
        return None
    notices = sorted(
        (n for n in (supply.get('announcements') or [])
         if isinstance(n, dict) and n.get('state') == 'observed' and n.get('kind') == 'initial'
         and (not ref_date or not n.get('published_date') or n['published_date'] <= ref_date)),
        key=lambda n: (n.get('published_date') or '', str(n.get('key') or '')), reverse=True,
    )
    edition = evidence_version(entry)
    for notice in notices:
        models = [m for m in (notice.get('models') or [])
                  if isinstance(m, dict) and m.get('state') == 'observed'
                  and _pos_int(m.get('general_units')) and _pos_int(m.get('max_advertised_price_krw'))]
        exact = [m for m in models if str(m.get('house_type') or '').strip() == type_id
                 and (area is None or _pos_dec(m.get('exclusive_m2')) == area)]
        chosen = exact[0] if len(exact) == 1 else None
        if chosen is None and area is not None:
            by_area = [m for m in models if _pos_dec(m.get('exclusive_m2')) == area]
            if by_area and len({m['max_advertised_price_krw'] for m in by_area}) == 1:
                chosen = by_area[0]
        if chosen is not None:
            return dict(
                resolved_price_krw=int(chosen['max_advertised_price_krw']),
                benchmark_level='L0',
                resolution_method='official_project_initial_sale_notice',
                source_classification='official_project_sale_notice',
                value_kind='observed', source_date=notice.get('published_date'), source_edition=edition,
                geographic_scope=dict(scope='selected_project', site=site_key, notice_key=notice.get('key')),
                temporal_scope=dict(published_date=notice.get('published_date'), supply_kind='initial'),
                complex_count=1, eligibility_status='eligible',
            )
    return None


def _evaluate_transaction_cohort(
    cohort: dict | None,
    market: dict,
    region: str,
    area: Decimal,
    *,
    band: int,
    width: int,
    age_max: int,
    level: str,
    source_classification: str,
    resolution_method: str,
    eligibility_status: str,
    confirmation: str,
) -> tuple[dict | None, str | None, dict]:
    period = market.get('period')
    diag = {'area_band_m2': [band, band + width]}
    if not isinstance(cohort, dict):
        return None, 'no_comparable_new_apartment_transactions', diag
    tx_n, cx_n = int(cohort.get('transaction_count') or 0), int(cohort.get('complex_count') or 0)
    diag.update(transaction_count=tx_n, complex_count=cx_n)
    if tx_n < MIN_TRANSACTIONS:
        return None, 'insufficient_comparable_transactions', diag
    if cx_n < MIN_COMPLEXES or cohort.get('sparse_complexes') is True:
        return None, 'insufficient_independent_complexes', diag
    unit_dist = cohort.get('krw_per_exclusive_m2')
    if not isinstance(unit_dist, dict) or _pos_dec(unit_dist.get('median')) is None:
        return None, 'comparable_unit_price_unavailable', diag
    scaled = {k: int(round(Decimal(str(unit_dist[k])) * area))
              for k in ('q1', 'median', 'q3') if _pos_dec(unit_dist.get(k)) is not None}
    if not _pos_int(scaled.get('median')):
        return None, 'comparable_unit_price_unavailable', diag
    return dict(
        resolved_price_krw=scaled['median'],
        benchmark_level=level,
        resolution_method=resolution_method,
        source_classification=source_classification,
        value_kind='market_assumed',
        source_date=period[1] if isinstance(period, list) and len(period) >= 2 else None,
        source_edition=market.get('edition'),
        geographic_scope=dict(scope=market.get('scope', 'district'), region=region,
                              districts=list(market.get('districts') or []),
                              area_band_m2=[band, band + width], area_band_width_m2=width),
        temporal_scope=dict(period=period, building_age_years=[0, age_max], age_basis='contract_year_minus_build_year'),
        transaction_count=tx_n, complex_count=cx_n,
        supporting_distribution_krw=scaled,
        supporting_unit_distribution_krw_m2={k: int(unit_dist[k]) for k in ('q1', 'median', 'q3') if unit_dist.get(k) is not None},
        eligibility_status=eligibility_status,
        confirmation=confirmation,
    ), None, diag


def _resolve_transactions(market: dict | None, region: str, area: Decimal, ref_date: str | None) -> tuple[dict | None, str | None, dict]:
    if not market or (not market.get('rows') and not market.get('progressive_cohorts')):
        return None, 'market_transactions_unavailable', {}
    period = market.get('period')
    if ref_date and isinstance(period, list) and len(period) >= 2 and period[1] and str(period[1]) > str(ref_date):
        return None, 'market_period_after_reference_date', {'temporal_scope': {'period': period}}
    band = area_band(area, 5)
    band_row = next((r for r in (market.get('rows') or []) if r.get('area_min_m2') == band), None)
    cohort = band_row.get('new') if isinstance(band_row, dict) else None
    return _evaluate_transaction_cohort(
        cohort, market, region, area, band=band, width=5, age_max=5, level='L1',
        source_classification='comparable_new_apartment_transactions',
        resolution_method='area_normalized_district_new_transaction_median',
        eligibility_status='eligible', confirmation='auto_benchmark',
    )


def _resolve_expanded_transactions(market: dict | None, region: str, area: Decimal, ref_date: str | None) -> dict | None:
    """Evaluate L2 -> L3 -> L4 sequentially from the single evidence bundle; stop at first eligible."""
    if not market:
        return None
    period = market.get('period')
    if ref_date and isinstance(period, list) and len(period) >= 2 and period[1] and str(period[1]) > str(ref_date):
        return None
    cohorts = market.get('progressive_cohorts')
    if not isinstance(cohorts, dict) or not cohorts:
        return None
    for level, age_max, width, src_cls, method in EXPANDED_LEVELS:
        level_bands = cohorts.get(f'{age_max}:{width}')
        if not isinstance(level_bands, dict):
            continue
        band = area_band(area, width)
        cohort = level_bands.get(str(band)) if str(band) in level_bands else level_bands.get(band)
        resolved, _, _ = _evaluate_transaction_cohort(
            cohort, market, region, area, band=band, width=width, age_max=age_max, level=level,
            source_classification=src_cls, resolution_method=method,
            eligibility_status='reference_only', confirmation='reference_only',
        )
        if resolved is not None:
            return resolved
    return None


def _resolve_notices(supply: dict | None, region: str, area: Decimal, selected_site: str | None, ref_date: str | None) -> tuple[dict | None, list[dict], str | None]:
    if not isinstance(supply, dict):
        return None, [], None
    band = area_band(area)
    obs, by_site, editions, dates = [], {}, set(), []
    for proto in supply.get('prototypes') or []:
        src = proto.get('source') or {}
        site, day = src.get('site'), src.get('reference_date')
        if not site or (selected_site and site == selected_site) or (ref_date and day and day > ref_date):
            continue
        for m in proto.get('models') or []:
            m_area, price = _pos_dec(m.get('exclusive_m2')), _pos_int(m.get('max_advertised_price_krw'))
            if not _pos_int(m.get('general_units')) or m_area is None or price is None or area_band(m_area) != band:
                continue
            by_site.setdefault(site, []).append(Decimal(price) / m_area)
            if src.get('edition'):
                editions.add(str(src['edition']))
            if day:
                dates.append(str(day))
            obs.append(dict(site=site, notice_key=src.get('notice_key'), reference_date=day, edition=src.get('edition'),
                            house_type=m.get('house_type'), exclusive_m2=str(m_area), general_units=m['general_units'],
                            max_advertised_price_krw=price, supply_kind='initial', price_definition='maximum_advertised_supply_price'))
    edition_key = ','.join(sorted(editions)) if editions else None
    if len(by_site) < MIN_COMPLEXES:
        return None, obs, edition_key
    unit_dist = distribution([Decimal(distribution(vals)['median']) for vals in by_site.values()])
    if not unit_dist or _pos_dec(unit_dist.get('median')) is None:
        return None, obs, edition_key
    scaled = {k: int(round(Decimal(str(unit_dist[k])) * area)) for k in ('q1', 'median', 'q3')}
    return dict(
        resolved_price_krw=scaled['median'],
        resolution_method='area_normalized_comparable_initial_notice_median',
        source_classification='comparable_initial_sale_notices',
        value_kind='market_assumed', source_date=max(dates) if dates else ref_date, source_edition=edition_key,
        geographic_scope=dict(scope='district', region=region, area_band_m2=[band, band + 5]),
        temporal_scope=dict(reference_date=ref_date, supply_kind='initial', price_definition='maximum_advertised_supply_price'),
        transaction_count=len(obs), complex_count=len(by_site),
        supporting_distribution_krw=scaled,
        supporting_unit_distribution_krw_m2={k: int(unit_dist[k]) for k in ('q1', 'median', 'q3')},
        eligibility_status='eligible', reference_observations=obs[:5],
    ), obs, edition_key


def _resolve_candidate(source: dict, bundle: dict, row_id: str, type_id: str | None,
                       area: Decimal | None, ref_date: str | None, uniform: bool) -> dict:
    area_str = format(area.normalize(), 'f') if area is not None else None
    project = (source or {}).get('project_review') or {}
    if isinstance(project, dict) and project.get('identity_conflict'):
        return _entry(row_id, type_id, area_str, uniform_across_floors=uniform, unavailability_reason='project_identity_conflict')
    site_key, site_entry = _matched_site(source, bundle.get('sites'))
    if site_entry is not None and isinstance(type_id, str):
        official = _resolve_official(site_key, site_entry, type_id, area, ref_date)
        if official is not None:
            return _entry(row_id, type_id, area_str, uniform_across_floors=uniform, **official)
    region = bundle.get('region')
    if area is None:
        return _entry(row_id, type_id, area_str, uniform_across_floors=uniform, unavailability_reason='private_area_missing')
    if not region:
        return _entry(row_id, type_id, area_str, uniform_across_floors=uniform, unavailability_reason='region_missing')
    benchmark_date = date.today().isoformat() if bundle.get('expected_report') else ref_date
    market = bundle.get('market')
    comparison_region = (market or {}).get('region') or region
    tx, tx_reason, tx_diag = _resolve_transactions(market, comparison_region, area, benchmark_date)
    if tx is not None and comparison_region == region:
        return _entry(row_id, type_id, area_str, uniform_across_floors=uniform, **tx)
    notice, notice_refs, _ = _resolve_notices(bundle.get('supply'), region, area, site_key, benchmark_date)
    if notice is not None:
        return _entry(row_id, type_id, area_str, uniform_across_floors=uniform, benchmark_level='L1', **notice)
    selected = tx or _resolve_expanded_transactions(market, comparison_region, area, benchmark_date)
    if selected is None and bundle.get('expected_report') and bundle.get('province_market'):
        broader = bundle['province_market']
        comparison_region = broader['region']
        selected, _, _ = _resolve_transactions(broader, comparison_region, area, benchmark_date)
        selected = selected or _resolve_expanded_transactions(broader, comparison_region, area, benchmark_date)
    if selected is not None:
        if comparison_region != region:
            selected.update(eligibility_status='reference_only', confirmation='reference_only',
                            resolution_method='area_normalized_province_transaction_median')
        extra = {'reference_observations': notice_refs[:5]} if notice_refs else {}
        return _entry(row_id, type_id, area_str, uniform_across_floors=uniform, **selected, **extra)
    geo = dict(scope='district', region=region, **({'area_band_m2': tx_diag['area_band_m2']} if 'area_band_m2' in tx_diag else {}))
    status = ('reference_only' if notice_refs else
              'ineligible' if tx_reason in ('insufficient_comparable_transactions', 'insufficient_independent_complexes', 'market_period_after_reference_date')
              else 'unavailable')
    extra = {'reference_observations': notice_refs[:5]} if notice_refs else {}
    return _entry(
        row_id, type_id, area_str, uniform_across_floors=uniform,
        source_edition=(bundle.get('market') or {}).get('edition'), geographic_scope=geo,
        transaction_count=tx_diag.get('transaction_count'), complex_count=tx_diag.get('complex_count'),
        eligibility_status=status, unavailability_reason=tx_reason or 'no_comparable_evidence', **extra,
    )


def _is_benchmark_stale(record: dict, source: dict, bundle: dict, area: Decimal | None, ref_date: str | None) -> bool:
    if record.get('eligibility_status') in ('stale_assumption', 'unverified_restored') or record.get('stale'):
        return True
    src_cls, saved_ed = record.get('source_classification'), record.get('source_edition')
    if src_cls in TRANSACTION_SOURCE_CLASSIFICATIONS:
        market = (bundle.get('province_market') if (record.get('geographic_scope') or {}).get('scope') == 'province' else None) or bundle.get('market')
        cur = (market or {}).get('edition')
        return bool(cur and saved_ed and cur != saved_ed)
    if src_cls == 'comparable_initial_sale_notices' and area is not None:
        site_key, _ = _matched_site(source, bundle.get('sites'))
        _, _, cur_ed = _resolve_notices(bundle.get('supply'), bundle.get('region') or '', area, site_key, ref_date)
        return bool(cur_ed and saved_ed and cur_ed != saved_ed)
    if src_cls == 'official_project_sale_notice':
        _, site_entry = _matched_site(source, bundle.get('sites'))
        cur = evidence_version(site_entry) if site_entry else None
        return bool(cur and saved_ed and cur != saved_ed)
    return False


def sync_general_sale_evidence(request: dict, *, had_previous_benchmarks: bool = False) -> None:
    """Single authoritative updater for aggregate budget.base_evidence.general_sale (C1)."""
    gs = ((request.get('budget') or {}).get('base_evidence') or {}).get('general_sale')
    if not isinstance(gs, dict):
        return
    rows = [r for r in ((request.get('scenario') or {}).get('price_rows') or []) if isinstance(r, dict) and r.get('price_krw') is not None]
    bench_rows = ((request.get('sale_price_benchmarks') or {}).get('rows') or {})
    adoptions = request.get('p32_price_adoptions') if isinstance(request.get('p32_price_adoptions'), dict) else {}

    has_market_assumed = False
    has_official = False
    has_user = False
    latest_date, latest_ed = None, None
    for row in rows:
        rid = row.get('row_id')
        bench = bench_rows.get(rid) if isinstance(rid, str) else None
        adopt = adoptions.get(rid) if isinstance(rid, str) else None
        if isinstance(adopt, dict) and adopt.get('price_krw') == row.get('price_krw'):
            if adopt.get('method') == 'user_assumption_with_market_observation':
                has_market_assumed = True
            else:
                has_user = True
        elif isinstance(bench, dict) and bench.get('resolved_price_krw') == row.get('price_krw'):
            if bench.get('value_kind') == 'observed' and bench.get('eligibility_status') == 'eligible':
                has_official = True
            else:
                has_market_assumed = True
            if bench.get('source_date') and (latest_date is None or bench['source_date'] > latest_date):
                latest_date = bench['source_date']
            if bench.get('source_edition'):
                latest_ed = bench['source_edition']
        elif gs.get('status') == 'observed':
            has_official = True
        else:
            has_user = True

    ref = str(gs.get('source_ref') or '')
    if not rows:
        if ref.startswith(('sale-price-benchmark:', 'official-sale-notice:')):
            gs.update(status='unknown', source_ref='catalog-only', note='No model input supplied.')
        return
    if has_market_assumed:
        gs['status'] = 'assumed'
        if ref != 'user-market-assumption':
            gs['source_ref'] = f'sale-price-benchmark:{latest_ed or BENCHMARK_VERSION}'
            if latest_date:
                gs['as_of'] = latest_date
            gs['note'] = ('공식 분양가와 시장 기반 참고 분양가 가정이 혼합되어 총 분양수입은 가정으로 분류됩니다.'
                          if has_official else '시장 기반 참고 분양가 가정(공유 기준가 자동 적용 · 공식 분양가 아님).')
    elif has_official and not has_user and (gs.get('status') in (None, 'unknown') or ref.startswith(('sale-price-benchmark:', 'official-sale-notice:'))):
        gs['status'] = 'observed'
        gs['source_ref'] = f'official-sale-notice:{latest_ed or BENCHMARK_VERSION}'
        if latest_date:
            gs['as_of'] = latest_date
        gs['note'] = '해당 사업지 공식 분양공고 기준가가 적용되었습니다.'
    elif had_previous_benchmarks and not bench_rows and ref.startswith('sale-price-benchmark:'):
        gs.update(status='assumed', source_ref='user-input-general-sale', note='사용자가 일반분양 가정을 수정했습니다.')


def surviving_sale_price_benchmarks(before: dict, after: dict) -> tuple[dict, set[str], set[str]]:
    """Compute (kept_rows, invalidated_area_row_ids, auto_target_row_ids) between two requests."""
    prev_meta = before.get('sale_price_benchmarks')
    prev_rows = prev_meta.get('rows') if isinstance(prev_meta, dict) and isinstance(prev_meta.get('rows'), dict) else {}
    same_ctx = (after['plan'].get('site_id') == before['plan'].get('site_id')
                and after['scenario'].get('scenario_id') == before['scenario'].get('scenario_id'))
    old_price_rows = {r['row_id']: r for r in (before['scenario'].get('price_rows') or []) if isinstance(r, dict) and 'row_id' in r}
    new_price_rows = {r['row_id']: r for r in (after['scenario'].get('price_rows') or []) if isinstance(r, dict) and 'row_id' in r}

    kept, invalidated_area, auto_targets = {}, set(), set()
    if same_ctx:
        for rid, rec in prev_rows.items():
            if not isinstance(rec, dict) or rid not in new_price_rows:
                continue
            row = new_price_rows[rid]
            if row.get('type_id') != rec.get('type_id'):
                continue
            old_area, new_area = product_private_m2(before, row['type_id']), product_private_m2(after, row['type_id'])
            price_matches = row.get('price_krw') == rec.get('resolved_price_krw')
            if old_area != new_area:
                if price_matches or row.get('price_krw') is None:
                    invalidated_area.add(rid)
                continue
            if price_matches:
                kept[rid] = deepcopy(rec)

    for rid, row in new_price_rows.items():
        if rid in invalidated_area:
            auto_targets.add(rid)
        elif row.get('price_krw') is None:
            if rid not in old_price_rows:
                auto_targets.add(rid)
            else:
                old_area = product_private_m2(before, old_price_rows[rid].get('type_id'))
                new_area = product_private_m2(after, row.get('type_id'))
                if old_area != new_area and new_area is not None:
                    auto_targets.add(rid)
    return kept, invalidated_area, auto_targets


def surviving_sale_price_references(before: dict, after: dict) -> dict:
    """Keep unapplied L2-L4 reference metadata only while the row stays unpriced with unchanged type/area."""
    prev_meta = before.get('sale_price_benchmarks')
    prev_refs = prev_meta.get('references') if isinstance(prev_meta, dict) and isinstance(prev_meta.get('references'), dict) else {}
    if not prev_refs:
        return {}
    if (after['plan'].get('site_id') != before['plan'].get('site_id')
            or after['scenario'].get('scenario_id') != before['scenario'].get('scenario_id')):
        return {}
    new_price_rows = {r['row_id']: r for r in (after['scenario'].get('price_rows') or []) if isinstance(r, dict) and 'row_id' in r}
    products = {p['type_id']: p for p in (after['plan'].get('products') or []) if isinstance(p, dict) and isinstance(p.get('type_id'), str)}
    kept = {}
    for rid, rec in prev_refs.items():
        if not isinstance(rec, dict) or rec.get('benchmark_level') not in EXPANDED_BENCHMARK_LEVELS:
            continue
        row = new_price_rows.get(rid)
        if row is not None:
            if row.get('price_krw') is not None or row.get('type_id') != rec.get('type_id'):
                continue
        elif rec.get('type_id') not in products:
            continue
        if product_private_m2(after, rec.get('type_id')) != rec.get('private_m2'):
            continue
        kept[rid] = deepcopy(rec)
    return kept


def _verify_benchmark_common(source: dict, request: dict, row_id: str, record: dict, *, expect_unpriced: bool = False) -> tuple[dict | None, str | None, str | None]:
    """Validate shared row/area/context invariants for applied benchmarks and stored references."""
    if not isinstance(record, dict) or record.get('row_id') != row_id:
        return None, None, 'market_adoption_row_mismatch'
    rows = [r for r in ((request.get('scenario') or {}).get('price_rows') or []) if isinstance(r, dict) and r.get('row_id') == row_id]
    if len(rows) != 1:
        return None, None, 'finance_target_row_unverified'
    row = rows[0]
    if row.get('type_id') != record.get('type_id'):
        return None, None, 'finance_target_row_unverified'
    if expect_unpriced:
        if row.get('price_krw') is not None or not _pos_int(record.get('resolved_price_krw')):
            return None, None, 'finance_target_row_unverified'
    elif row.get('price_krw') != record.get('resolved_price_krw'):
        return None, None, 'finance_target_row_unverified'
    area_str = product_private_m2(request, row.get('type_id'))
    if record.get('private_m2') != area_str:
        return None, None, 'finance_target_row_unverified'
    plan = request.get('plan') or {}
    meta = request.get('sale_price_benchmarks') or {}
    if (meta.get('benchmark_version') != BENCHMARK_VERSION
            or meta.get('site_id') != plan.get('site_id')
            or meta.get('scenario_id') != (request.get('scenario') or {}).get('scenario_id')
            or meta.get('region') != extract_project_region(source)):
        return None, None, 'market_evidence_changed'
    return row, area_str, None


def verify_expanded_reference(source: dict, request: dict, row_id: str, record: dict, *, bundle: dict | None = None) -> str | None:
    """Revalidate a stored L2-L4 expanded reference against current project context and server evidence."""
    if (not isinstance(record, dict)
            or record.get('eligibility_status') != 'reference_only'
            or record.get('benchmark_level') not in EXPANDED_BENCHMARK_LEVELS
            or record.get('source_classification') not in EXPANDED_SOURCE_CLASSIFICATIONS):
        return 'expanded_benchmark_reference_changed'
    row, area_str, err = _verify_benchmark_common(source, request, row_id, record, expect_unpriced=True)
    if err is not None:
        return err
    plan = request.get('plan') or {}
    ref_date = plan.get('reference_date')
    period = (record.get('temporal_scope') or {}).get('period')
    if ref_date and isinstance(period, list) and len(period) >= 2 and period[1] and str(period[1]) > str(ref_date):
        return 'market_period_after_reference_date'
    if bundle is None:
        bundle = load_evidence_bundle(source, plan)
    if bundle.get('unavailable') or bundle.get('market') is None:
        return 'market_snapshot_unavailable'
    area = _pos_dec(area_str)
    if _is_benchmark_stale(record, source, bundle, area, ref_date):
        return 'expanded_benchmark_reference_changed'
    uniform = sum(isinstance(r, dict) and r.get('type_id') == row.get('type_id')
                  for r in (request['scenario'].get('price_rows') or [])) > 1
    recomputed = _resolve_candidate(source, bundle, row_id, row.get('type_id'), area, ref_date, uniform)
    canonical = {k: v for k, v in recomputed.items() if k != 'reference_observations'}
    if (recomputed.get('eligibility_status') != 'reference_only'
            or recomputed.get('benchmark_level') not in EXPANDED_BENCHMARK_LEVELS
            or canonical != record):
        return 'expanded_benchmark_reference_changed'
    return None


def verify_applied_benchmark(source: dict, request: dict, row_id: str, record: dict, *, bundle: dict | None = None) -> str | None:
    """Revalidate a saved automatic or explicitly adopted benchmark record on restore (#317 / C3)."""
    row, area_str, err = _verify_benchmark_common(source, request, row_id, record, expect_unpriced=False)
    if err is not None:
        return err
    plan = request.get('plan') or {}
    if bundle is None:
        bundle = load_evidence_bundle(source, plan)
    src_cls = record.get('source_classification')
    expected_finance = (record.get('confirmation') == 'finance_expected_report'
                        and record.get('eligibility_status') == 'expected_reference')
    if expected_finance:
        bundle = _expected_market_bundle(bundle, finance=True)
    if (bundle.get('unavailable')
            or (src_cls in TRANSACTION_SOURCE_CLASSIFICATIONS and bundle.get('market') is None
                and not (expected_finance and bundle.get('province_market')))
            or (src_cls == 'official_project_sale_notice' and bundle.get('sites') is None)
            or (src_cls == 'comparable_initial_sale_notices'
                and (not isinstance(bundle.get('supply'), dict) or bundle['supply'].get('state') == 'unavailable'))):
        return 'market_snapshot_unavailable'
    area = _pos_dec(area_str)
    if _is_benchmark_stale(record, source, bundle, area, plan.get('reference_date')):
        return 'market_evidence_changed'
    uniform = sum(isinstance(r, dict) and r.get('type_id') == row.get('type_id')
                  for r in (request['scenario'].get('price_rows') or [])) > 1
    recomputed = _resolve_candidate(source, bundle, row_id, row.get('type_id'), area, plan.get('reference_date'), uniform)
    canonical = {k: v for k, v in recomputed.items() if k != 'reference_observations'}
    if expected_finance:
        expected = dict(canonical, eligibility_status='expected_reference',
                        confirmation='finance_expected_report')
        eligible = recomputed.get('value_kind') == 'market_assumed' and (
            recomputed.get('eligibility_status') == 'eligible'
            or (recomputed.get('eligibility_status') == 'reference_only'
                and (recomputed.get('benchmark_level') in EXPANDED_BENCHMARK_LEVELS
                     or (recomputed.get('geographic_scope') or {}).get('scope') == 'province')))
        return None if eligible and expected == record else 'market_sample_changed'
    is_adopted_expanded = (
        record.get('confirmation') == 'explicit_user_adoption'
        and record.get('eligibility_status') == 'adopted_reference'
        and record.get('benchmark_level') in EXPANDED_BENCHMARK_LEVELS
    )
    if is_adopted_expanded:
        expected = dict(canonical, eligibility_status='adopted_reference', confirmation='explicit_user_adoption')
        if recomputed['eligibility_status'] != 'reference_only' or recomputed.get('benchmark_level') not in EXPANDED_BENCHMARK_LEVELS or expected != record:
            return 'market_sample_changed'
        return None
    # Preserve compatibility with valid pre-PR #478 (PR #474) saved records lacking the two new fields.
    comparable = record
    if 'benchmark_level' not in record and src_cls in LEGACY_SOURCE_CLASSIFICATIONS and recomputed.get('source_classification') == src_cls:
        comparable = deepcopy(record)
        comparable['benchmark_level'] = canonical['benchmark_level']
        geo = comparable.get('geographic_scope')
        if (src_cls == 'comparable_new_apartment_transactions'
                and isinstance(geo, dict) and 'area_band_width_m2' not in geo
                and geo.get('area_band_m2') == (canonical.get('geographic_scope') or {}).get('area_band_m2')):
            geo['area_band_width_m2'] = 5
    # Only restore an exact server-recomputed record, not merely an equal price.
    if recomputed['eligibility_status'] != 'eligible' or canonical != comparable:
        return 'market_sample_changed'
    return None


def resolve_project_sale_price_benchmarks(
    source: dict,
    request: dict,
    *,
    bundle: dict | None = None,
    sites=None,
    market_comparison_data: dict | None = None,
    reviewed_supply: dict | None = None,
    market_loader=None,
    sites_loader=None,
    supply_loader=None,
    target_row_ids: set[str] | None = None,
    check_staleness: bool = False,
) -> dict:
    """Read-only benchmark resolution for all applicable general-sale rows/housing types."""
    plan, scenario = (request or {}).get('plan') or {}, (request or {}).get('scenario') or {}
    products = {p['type_id']: p for p in (plan.get('products') or [])
                if isinstance(p, dict) and p.get('allocation') == 'general_sale' and isinstance(p.get('type_id'), str)}
    raw_rows = scenario.get('price_rows')
    rows = list(raw_rows) if isinstance(raw_rows, list) else [
        dict(row_id=f'type:{tid}', type_id=tid, units=p.get('units'), price_krw=None, floor='미지정')
        for tid, p in products.items() if _pos_int(p.get('units'))
    ]
    counts: dict[str, int] = {}
    for r in rows:
        if isinstance(r, dict) and isinstance(r.get('type_id'), str):
            counts[r['type_id']] = counts.get(r['type_id'], 0) + 1
    existing_bench = ((request.get('sale_price_benchmarks') or {}).get('rows') or {})
    needs_ev = any(
        isinstance(r, dict) and (target_row_ids is None or r.get('row_id') in target_row_ids)
        and (r.get('price_krw') is None or (check_staleness and r.get('row_id') in existing_bench))
        for r in rows
    )
    if bundle is None:
        bundle = (load_evidence_bundle(
            source, plan, sites=sites, market_comparison_data=market_comparison_data,
            reviewed_supply=reviewed_supply, market_loader=market_loader,
            sites_loader=sites_loader, supply_loader=supply_loader,
        ) if needs_ev else dict(region=extract_project_region(source), sites=None, market=None, supply=None, unavailable=False))

    items, ref_date = [], plan.get('reference_date')
    for row in rows:
        if not isinstance(row, dict):
            continue
        rid, tid = row.get('row_id'), row.get('type_id')
        area = _pos_dec((products.get(tid) or {}).get('private_m2')) if isinstance(tid, str) else None
        area_str = format(area.normalize(), 'f') if area is not None else None
        uniform = counts.get(tid, 0) > 1
        price = row.get('price_krw')
        existing_auto = existing_bench.get(rid) if isinstance(rid, str) else None

        if _pos_int(price) is not None or price == 0:
            is_auto = isinstance(existing_auto, dict) and existing_auto.get('resolved_price_krw') == price
            stale = bool(is_auto and check_staleness and _is_benchmark_stale(existing_auto, source, bundle, area, ref_date))
            base = deepcopy(existing_auto) if is_auto else {}
            gs_obs = (((request.get('budget') or {}).get('base_evidence') or {}).get('general_sale') or {}).get('status') == 'observed'
            merged = {
                **{k: v for k, v in base.items() if k not in ('row_id', 'type_id', 'private_m2', 'uniform_across_floors')},
                'resolved_price_krw': price,
                'benchmark_level': base.get('benchmark_level', 'L0'),
                'source_classification': base.get('source_classification', 'official_project_sale_notice' if gs_obs else 'user_entered'),
                'value_kind': base.get('value_kind', 'observed' if gs_obs else 'user_entered'),
                'resolution_method': base.get('resolution_method', 'existing_official_price' if gs_obs else 'existing_user_price'),
                'eligibility_status': 'preserved',
                'stale': stale,
            }
            items.append(_entry(rid, tid, area_str, uniform_across_floors=bool(base.get('uniform_across_floors', uniform)), **merged))
            continue
        if target_row_ids is not None and rid not in target_row_ids:
            continue
        items.append(_resolve_candidate(source, bundle, rid, tid, area, ref_date, uniform))

    return dict(
        benchmark_version=BENCHMARK_VERSION, site_id=plan.get('site_id'), scenario_id=scenario.get('scenario_id'),
        region=bundle.get('region'), source_edition=(bundle.get('market') or {}).get('edition'),
        rows=items, stale_row_ids=[i['row_id'] for i in items if i.get('stale')],
    )


def populate_sale_price_benchmarks(
    source: dict,
    request: dict,
    *,
    target_row_ids: set[str] | None = None,
    refresh_stale: bool = False,
    create_missing_rows: bool = False,
    expected_report: bool = False,
    finance_expected: bool = False,
    bundle: dict | None = None,
    sites=None,
    market_comparison_data: dict | None = None,
    reviewed_supply: dict | None = None,
    market_loader=None,
    sites_loader=None,
    supply_loader=None,
) -> tuple[dict, dict]:
    """Single-pass population/refresh of eligible missing or stale automatic sale price benchmarks."""
    next_req = deepcopy(request)
    plan, scenario = next_req.get('plan') or {}, next_req.get('scenario') or {}
    created_rows = False
    if create_missing_rows and scenario.get('price_rows') is None:
        generated = default_price_rows(plan)
        if generated:
            scenario['price_rows'], created_rows = generated, True

    rows = [r for r in (scenario.get('price_rows') or []) if isinstance(r, dict)]
    existing_meta = deepcopy(next_req.get('sale_price_benchmarks') or {})
    stored_rows = deepcopy(existing_meta.get('rows') or {})
    stored_refs = deepcopy(existing_meta.get('references') or {})
    needs_ev = any(
        (target_row_ids is None or r.get('row_id') in target_row_ids)
        and (r.get('price_krw') is None or (refresh_stale and r.get('row_id') in stored_rows))
        for r in rows
    )
    if bundle is None and needs_ev:
        bundle = load_evidence_bundle(
            source, plan, sites=sites, market_comparison_data=market_comparison_data,
            reviewed_supply=reviewed_supply, market_loader=market_loader,
            sites_loader=sites_loader, supply_loader=supply_loader,
        )
    elif bundle is None:
        bundle = dict(region=extract_project_region(source), sites=None, market=None, supply=None, unavailable=False)

    if expected_report and needs_ev:
        bundle = _expected_market_bundle(bundle, finance=finance_expected)
    resolution = resolve_project_sale_price_benchmarks(
        source, next_req, bundle=bundle, target_row_ids=target_row_ids, check_staleness=refresh_stale,
    )
    products = {p['type_id']: p for p in (plan.get('products') or [])
                if isinstance(p, dict) and isinstance(p.get('type_id'), str)}
    counts: dict[str, int] = {}
    for r in rows:
        if isinstance(r.get('type_id'), str):
            counts[r['type_id']] = counts.get(r['type_id'], 0) + 1

    by_id = {item['row_id']: item for item in resolution['rows']}
    changed, ref_date = False, plan.get('reference_date')
    for row in rows:
        rid = row.get('row_id')
        if not isinstance(rid, str) or (target_row_ids is not None and rid not in target_row_ids):
            continue
        item = by_id.get(rid)
        if row.get('price_krw') is None:
            expanded = bool(expected_report and item and item.get('eligibility_status') == 'reference_only'
                            and (item.get('benchmark_level') in EXPANDED_BENCHMARK_LEVELS
                                 or (item.get('geographic_scope') or {}).get('scope') == 'province'))
            if item and (item['eligibility_status'] == 'eligible' or expanded) and _pos_int(item.get('resolved_price_krw')):
                row['price_krw'] = item['resolved_price_krw']
                stored_rows[rid] = {k: v for k, v in item.items() if k != 'reference_observations'}
                if finance_expected and item.get('value_kind') == 'market_assumed':
                    stored_rows[rid].update(eligibility_status='expected_reference', confirmation='finance_expected_report')
                    item['eligibility_status'] = 'expected_reference'
                elif expanded:
                    stored_rows[rid].update(eligibility_status='expected_reference', confirmation='ax_expected_report')
                    item['eligibility_status'] = 'expected_reference'
                stored_refs.pop(rid, None)
                changed = True
            else:
                if rid in stored_rows:
                    # Never retain active benchmark metadata for a missing price (C2).
                    stored_rows.pop(rid, None)
                    changed = True
                if (item and item.get('eligibility_status') == 'reference_only'
                        and item.get('benchmark_level') in EXPANDED_BENCHMARK_LEVELS
                        and _pos_int(item.get('resolved_price_krw'))):
                    ref_rec = {k: v for k, v in item.items() if k != 'reference_observations'}
                    if stored_refs.get(rid) != ref_rec:
                        stored_refs[rid] = ref_rec
                        changed = True
                elif rid in stored_refs:
                    stored_refs.pop(rid, None)
                    changed = True
        else:
            if rid in stored_refs:
                stored_refs.pop(rid, None)
                changed = True
            if refresh_stale and rid in stored_rows and item and (item.get('stale')
                    or (finance_expected and stored_rows[rid].get('confirmation') == 'finance_expected_report')):
                protected_official = stored_rows[rid].get('source_classification') == 'official_project_sale_notice'
                protected_explicit_expanded = (
                    stored_rows[rid].get('confirmation') == 'explicit_user_adoption'
                    and stored_rows[rid].get('benchmark_level') in EXPANDED_BENCHMARK_LEVELS
                )
                if protected_explicit_expanded:
                    # Explicitly adopted L2-L4 prices are user-approved assumptions: never overwrite automatically.
                    rec = dict(stored_rows[rid], stale=True, eligibility_status='stale_assumption',
                               unavailability_reason='expanded_reference_reverification_required')
                    if rec != stored_rows[rid]:
                        stored_rows[rid] = rec
                        changed = True
                else:
                    area = _pos_dec((products.get(row.get('type_id')) or {}).get('private_m2'))
                    replacement = _resolve_candidate(source, bundle, rid, row.get('type_id'), area, ref_date, counts.get(row.get('type_id'), 0) > 1)
                    expanded = (finance_expected and replacement.get('eligibility_status') == 'reference_only'
                                and (replacement.get('benchmark_level') in EXPANDED_BENCHMARK_LEVELS
                                     or (replacement.get('geographic_scope') or {}).get('scope') == 'province'))
                    if ((replacement['eligibility_status'] == 'eligible' or expanded)
                            and _pos_int(replacement.get('resolved_price_krw'))
                            and (not protected_official or replacement.get('value_kind') == 'observed')):
                        rec = {k: v for k, v in replacement.items() if k != 'reference_observations'}
                        if finance_expected and rec.get('value_kind') == 'market_assumed':
                            rec.update(eligibility_status='expected_reference', confirmation='finance_expected_report')
                        if row['price_krw'] != replacement['resolved_price_krw'] or stored_rows[rid] != rec:
                            row['price_krw'] = replacement['resolved_price_krw']
                            stored_rows[rid] = rec
                            changed = True
                    else:
                        # Replacement unavailable: retain previous value explicitly marked stale (C2).
                        rec = dict(stored_rows[rid], stale=True, eligibility_status='stale_assumption',
                                   unavailability_reason=('official_price_reverification_required'
                                                          if protected_official else replacement.get('unavailability_reason')))
                        if rec != stored_rows[rid]:
                            stored_rows[rid] = rec
                            changed = True

    if created_rows and not any(r.get('price_krw') is not None for r in rows):
        next_req['scenario']['price_rows'] = None
    if not changed:
        return next_req, resolution

    if stored_rows or stored_refs:
        meta = dict(
            benchmark_version=BENCHMARK_VERSION, site_id=plan.get('site_id'),
            scenario_id=scenario.get('scenario_id'), region=resolution.get('region'),
            source_edition=resolution.get('source_edition') or existing_meta.get('source_edition'),
            rows=stored_rows,
        )
        if stored_refs:
            meta['references'] = stored_refs
        next_req['sale_price_benchmarks'] = meta
    else:
        next_req.pop('sale_price_benchmarks', None)
    sync_general_sale_evidence(next_req, had_previous_benchmarks=bool(existing_meta.get('rows')))
    return next_req, resolution


def finance_expected_row_ids(request):
    return {rid for rid, rec in ((request.get('sale_price_benchmarks') or {}).get('rows') or {}).items()
            if isinstance(rec, dict) and rec.get('confirmation') == 'finance_expected_report'}


def populate_finance_sale_prices(source, request, *, target_row_ids=None, bundle=None,
                                 create_missing_rows=False, refresh_stale=False):
    """Preserve ordinary/official prices first, then reuse AX estimates for unresolved catalog rows."""
    project = source.get('project_review') or {}
    catalog = bool(project.get('catalog_id') and not project.get('identity_conflict'))
    if catalog and create_missing_rows and request['scenario'].get('price_rows') in (None, []):
        rows = default_price_rows(request['plan'])
        if rows:
            request = deepcopy(request)
            request['scenario']['price_rows'] = rows
    expected_ids = finance_expected_row_ids(request) if catalog and refresh_stale else set()
    if target_row_ids is not None:
        expected_ids &= target_row_ids
    if catalog and (needs_finance_sale_prices(source, request) or expected_ids) and bundle is None:
        bundle = load_finance_evidence_bundle(source, request['plan'])
    ordinary_targets = target_row_ids
    if expected_ids:
        ordinary_targets = ({r['row_id'] for r in request['scenario'].get('price_rows') or []
                             if isinstance(r, dict) and isinstance(r.get('row_id'), str)}
                            if target_row_ids is None else target_row_ids) - expected_ids
    updated, resolution = populate_sale_price_benchmarks(
        source, request, target_row_ids=ordinary_targets, bundle=bundle,
        create_missing_rows=create_missing_rows, refresh_stale=refresh_stale,
    )
    if not catalog:
        return updated, resolution
    missing = {row['row_id'] for row in updated['scenario'].get('price_rows') or []
               if isinstance(row, dict) and row.get('price_krw') is None
               and (target_row_ids is None or row['row_id'] in target_row_ids)}
    targets = missing | expected_ids
    if not targets:
        return updated, resolution
    return populate_sale_price_benchmarks(
        source, updated, target_row_ids=targets, bundle=bundle,
        expected_report=True, finance_expected=True, refresh_stale=refresh_stale,
    )


def adopt_expanded_sale_price_benchmark(
    source: dict,
    request: dict,
    row_id: str,
    *,
    expected_price_krw: int,
    expected_benchmark_level: str,
    expected_source_edition: str | None = None,
    bundle: dict | None = None,
) -> dict:
    """Explicitly adopt a displayed L2-L4 expanded reference price after exact server revalidation."""
    if (not _pos_int(expected_price_krw)
            or expected_benchmark_level not in EXPANDED_BENCHMARK_LEVELS
            or (expected_source_edition is not None and not isinstance(expected_source_edition, str))):
        raise SessionError('invalid_benchmark_request')
    next_req = deepcopy(request)
    plan, scenario = next_req.get('plan') or {}, next_req.get('scenario') or {}
    if scenario.get('price_rows') is None:
        generated = default_price_rows(plan)
        if generated:
            scenario['price_rows'] = generated
    rows = [r for r in (scenario.get('price_rows') or []) if isinstance(r, dict)]
    matches = [r for r in rows if r.get('row_id') == row_id]
    if len(matches) != 1:
        raise SessionError('finance_target_row_unverified', 409)
    row = matches[0]
    if row.get('price_krw') is not None:
        raise SessionError('sale_price_row_already_priced', 409)
    existing_meta = deepcopy(next_req.get('sale_price_benchmarks') or {})
    stored_rows = deepcopy(existing_meta.get('rows') or {})
    stored_refs = deepcopy(existing_meta.get('references') or {})
    displayed = stored_refs.get(row_id)
    if isinstance(displayed, dict) and (
        displayed.get('resolved_price_krw') != expected_price_krw
        or displayed.get('benchmark_level') != expected_benchmark_level
        or displayed.get('source_edition') != expected_source_edition
    ):
        raise SessionError('expanded_benchmark_reference_changed', 409)
    resolution = resolve_project_sale_price_benchmarks(
        source, next_req, bundle=bundle, target_row_ids={row_id},
    )
    item = next((i for i in resolution['rows'] if i.get('row_id') == row_id), None)
    if (not item or item.get('eligibility_status') != 'reference_only'
            or item.get('benchmark_level') not in EXPANDED_BENCHMARK_LEVELS
            or not _pos_int(item.get('resolved_price_krw'))):
        raise SessionError('expanded_benchmark_reference_unavailable', 409)
    if (item['resolved_price_krw'] != expected_price_krw
            or item['benchmark_level'] != expected_benchmark_level
            or item.get('source_edition') != expected_source_edition):
        raise SessionError('expanded_benchmark_reference_changed', 409)
    row['price_krw'] = item['resolved_price_krw']
    stored_rows[row_id] = {
        **{k: v for k, v in item.items() if k != 'reference_observations'},
        'eligibility_status': 'adopted_reference',
        'confirmation': 'explicit_user_adoption',
    }
    stored_refs.pop(row_id, None)
    meta = dict(
        benchmark_version=BENCHMARK_VERSION, site_id=plan.get('site_id'),
        scenario_id=scenario.get('scenario_id'), region=resolution.get('region'),
        source_edition=resolution.get('source_edition') or existing_meta.get('source_edition'),
        rows=stored_rows,
    )
    if stored_refs:
        meta['references'] = stored_refs
    next_req['sale_price_benchmarks'] = meta
    sync_general_sale_evidence(next_req, had_previous_benchmarks=bool(existing_meta.get('rows')))
    return next_req


def dispatch(handler, session_id: str, action: str):
    """HTTP dispatch for POST /api/x1/sessions/{id}/sale-price-benchmarks/(refresh|adopt)."""
    try:
        handler.check_origin()
        if urlsplit(handler.path).query or action not in ('refresh', 'adopt'):
            raise SessionError('invalid_benchmark_request', 404 if action not in ('refresh', 'adopt') else 400)
        body = handler.read_body()
        if not isinstance(body, dict):
            raise SessionError('invalid_benchmark_request')
        revision, operation_id = body.get('revision'), body.get('operation_id')
        if type(revision) is not int or not isinstance(operation_id, str) or not operation_id.strip():
            raise SessionError('invalid_benchmark_request')
        row_id = body.get('row_id') if action == 'adopt' else None
        expected_price_krw = body.get('expected_price_krw') if action == 'adopt' else None
        expected_benchmark_level = body.get('expected_benchmark_level') if action == 'adopt' else None
        expected_source_edition = body.get('expected_source_edition') if action == 'adopt' else None
        if action == 'adopt' and (
            not isinstance(row_id, str) or not row_id.strip() or len(row_id) > 128
            or not _pos_int(expected_price_krw)
            or expected_benchmark_level not in EXPANDED_BENCHMARK_LEVELS
            or (expected_source_edition is not None and not isinstance(expected_source_edition, str))
        ):
            raise SessionError('invalid_benchmark_request')
        store = handler.store()
        envelope = store.get(session_id)
        view = envelope['view']
        if view['revision'] != revision:
            raise SessionError('revision_conflict', 409)

        # Fetch all market/supply evidence ONCE outside the session store lock (C2, C6).
        bundle = (load_finance_evidence_bundle if action != 'adopt' else load_evidence_bundle)(
            view['source'], view['request']['plan'])

        def _resolve_action(current_envelope, _cmd_body):
            cmd_view = current_envelope['view']
            if action == 'adopt':
                return adopt_expanded_sale_price_benchmark(
                    cmd_view['source'], cmd_view['request'], row_id,
                    expected_price_krw=expected_price_krw,
                    expected_benchmark_level=expected_benchmark_level,
                    expected_source_edition=expected_source_edition,
                    bundle=bundle,
                )
            updated, _ = populate_finance_sale_prices(
                cmd_view['source'], cmd_view['request'],
                refresh_stale=True, create_missing_rows=True, bundle=bundle,
            )
            return updated

        cmd_body = (
            dict(
                operation='adopt_sale_price_benchmark', operation_id=operation_id, revision=revision,
                row_id=row_id, expected_price_krw=expected_price_krw,
                expected_benchmark_level=expected_benchmark_level,
                expected_source_edition=expected_source_edition,
            )
            if action == 'adopt'
            else dict(operation='refresh_sale_price_benchmarks', operation_id=operation_id, revision=revision)
        )
        return handler.respond(200, store.command(
            session_id,
            cmd_body,
            sale_price_benchmark_resolver=_resolve_action,
            wait_for=handler.wait_for_operation,
        ))
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except (KeyError, TypeError, ValueError) as error:
        return handler.respond(422, {'error': str(error) or 'invalid_benchmark_request'})
