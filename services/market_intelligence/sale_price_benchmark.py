"""Shared market-based sale price benchmark resolver and automatic lifecycle helpers.

Reuses existing P32 market intelligence, Standard AX #409 market comparison,
reviewed supply references, and price-row contracts without duplicating
aggregation or introducing a separate price database.
"""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode, urlsplit

from services.market_intelligence.analysis import evidence_version
from services.market_intelligence.geographic import (
    address_region,
    area_band,
    parse as parse_market_query,
    query as query_geographic_market,
    region_name,
)
from services.market_intelligence.housing_review import MIN_COMPLEXES
from services.market_intelligence.market import distribution
from services.market_intelligence.repository import get_sites
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.x1_consumer.sessions import SessionError

BENCHMARK_VERSION = 'urf-sale-price-benchmark-v1'
MIN_TRANSACTIONS = 3


def _positive_decimal(value) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        dec = Decimal(str(value).strip())
        return dec if dec.is_finite() and dec > 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _positive_int(value) -> int | None:
    return value if type(value) is int and value > 0 else None


def extract_project_region(source: dict | None) -> str | None:
    """Extract canonical '시도 시군구' district string from an X1 source payload."""
    if not isinstance(source, dict):
        return None
    project = source.get('project_review') or {}
    candidates: list[str] = []
    if isinstance(project, dict):
        vicinity = project.get('vicinity')
        if isinstance(vicinity, dict) and isinstance(vicinity.get('address'), str):
            candidates.append(vicinity['address'])
        elif isinstance(vicinity, str):
            candidates.append(vicinity)
        basic = (project.get('basic_information') or {}).get('fields') or {}
        joined = ' '.join(
            str(basic[k]).strip()
            for k in ('시도', '시군구')
            if isinstance(basic.get(k), str) and basic[k].strip()
        )
        if joined:
            candidates.append(joined)
        for key in ('소재지', '시군구'):
            val = basic.get(key)
            if isinstance(val, str) and val.strip():
                candidates.append(val.strip())
        reg_addr = (project.get('regional_evidence') or {}).get('address') or {}
        reg_joined = ' '.join(
            str(reg_addr[k]).strip()
            for k in ('sido', 'sigungu')
            if isinstance(reg_addr.get(k), str) and reg_addr[k].strip()
        )
        if reg_joined:
            candidates.append(reg_joined)
        if isinstance(reg_addr.get('address'), str) and reg_addr['address'].strip():
            candidates.append(reg_addr['address'].strip())
    records = source.get('records') or []
    if records and isinstance(records[0], dict):
        district = ((records[0].get('fields') or {}).get('district') or {}).get('value')
        if isinstance(district, str) and district.strip():
            candidates.append(district.strip())

    for raw in candidates:
        extracted = address_region(raw) or raw
        try:
            canonical = region_name(extracted)
        except ValueError:
            continue
        if ' ' in canonical:
            return canonical
    return None


def _matched_project_site(source: dict, sites: dict | None) -> tuple[str | None, dict | None]:
    """Return (site_key, entry) only for a verified, non-conflicting selected project."""
    if not isinstance(sites, dict):
        return None, None
    project = (source or {}).get('project_review') or {}
    if not isinstance(project, dict) or project.get('identity_conflict'):
        return None, None
    official_id = project.get('official_project_id')
    if not official_id:
        return None, None
    key = project.get('key')
    if isinstance(key, str) and key in sites:
        entry = sites[key]
        if (isinstance(entry, dict)
                and (entry.get('site', {}).get('official_ref') or [None])[-1] == official_id):
            return key, entry
    matches = [
        (site_key, entry)
        for site_key, entry in sites.items()
        if isinstance(entry, dict)
        and (entry.get('site', {}).get('official_ref') or [None])[-1] == official_id
    ]
    return matches[0] if len(matches) == 1 else (None, None)


def _official_project_notice_price(
    site_key: str,
    entry: dict,
    type_id: str,
    target_area: Decimal | None,
    reference_date: str | None,
) -> dict | None:
    """Priority 2: verified official initial general-sale notice price for this exact project."""
    supply = (entry.get('indicators') or {}).get('supply') or {}
    if supply.get('state') != 'observed' or supply.get('spatial_scope') != 'reviewed_site_binding':
        return None
    announcements = [
        notice for notice in (supply.get('announcements') or [])
        if isinstance(notice, dict)
        and notice.get('state') == 'observed'
        and notice.get('kind') == 'initial'
        and (not reference_date or not notice.get('published_date') or notice['published_date'] <= reference_date)
    ]
    if not announcements:
        return None
    announcements.sort(key=lambda n: (n.get('published_date') or '', str(n.get('key') or '')), reverse=True)
    edition = evidence_version(entry)
    for notice in announcements:
        models = [
            m for m in (notice.get('models') or [])
            if isinstance(m, dict)
            and m.get('state') == 'observed'
            and _positive_int(m.get('general_units')) is not None
            and _positive_int(m.get('max_advertised_price_krw')) is not None
        ]
        if not models:
            continue
        exact_type = [
            m for m in models
            if str(m.get('house_type') or '').strip() == type_id
            and (target_area is None or _positive_decimal(m.get('exclusive_m2')) == target_area)
        ]
        chosen = None
        if len(exact_type) == 1:
            chosen = exact_type[0]
        elif target_area is not None:
            exact_area = [m for m in models if _positive_decimal(m.get('exclusive_m2')) == target_area]
            distinct_prices = {m['max_advertised_price_krw'] for m in exact_area}
            if len(distinct_prices) == 1 and exact_area:
                chosen = exact_area[0]
        if chosen is not None:
            price_krw = int(chosen['max_advertised_price_krw'])
            return {
                'resolved_price_krw': price_krw,
                'resolution_method': 'official_project_initial_sale_notice',
                'source_classification': 'official_project_sale_notice',
                'value_kind': 'observed',
                'source_date': notice.get('published_date'),
                'source_edition': edition,
                'geographic_scope': {
                    'scope': 'selected_project',
                    'site': site_key,
                    'notice_key': notice.get('key'),
                },
                'temporal_scope': {
                    'published_date': notice.get('published_date'),
                    'supply_kind': 'initial',
                },
                'transaction_count': None,
                'complex_count': 1,
                'supporting_distribution_krw': None,
                'supporting_unit_distribution_krw_m2': None,
                'eligibility_status': 'eligible',
                'unavailability_reason': None,
                'notice_house_type': chosen.get('house_type'),
                'notice_exclusive_m2': str(chosen.get('exclusive_m2')) if chosen.get('exclusive_m2') is not None else None,
            }
    return None


def _default_market_loader(region: str) -> dict | None:
    """Reuse the exact P32 geographic + Standard AX #409 area breakdown query."""
    try:
        canonical = region_name(region)
        if ' ' not in canonical:
            return None
        return query_geographic_market(
            *parse_market_query(urlencode(dict(region=canonical, area_min=1, area_max=1000))),
            include_regional=False,
            include_area_breakdown=True,
        )
    except (InventoryUnavailable, ValueError):
        return None


def _default_supply_loader(region: str, reference_date: str, target_units: int | None) -> dict:
    from services.ax.comparables import supply_references
    return supply_references(region, reference_date, target_units)


def _normalize_market_packet(market_packet: dict | None, market_comparison_data: dict | None) -> dict | None:
    """Accept either a P32 geographic packet or an already-fetched AX #409 market_comparison dict."""
    if isinstance(market_comparison_data, dict) and market_comparison_data.get('rows') is not None:
        sources = market_comparison_data.get('market_sources') or {}
        edition = (sources.get('transactions') or {}).get('edition_id') or market_comparison_data.get('sample_version')
        return {
            'rows': market_comparison_data.get('rows') or [],
            'period': market_comparison_data.get('period'),
            'districts': market_comparison_data.get('districts') or [],
            'edition': edition,
            'sample_version': market_comparison_data.get('sample_version'),
            'market_state': market_comparison_data.get('market_state'),
        }
    if isinstance(market_packet, dict):
        analysis = market_packet.get('analysis') or {}
        sources = market_packet.get('sources') or {}
        edition = (sources.get('transactions') or {}).get('edition_id') or analysis.get('sample_version')
        return {
            'rows': analysis.get('area_price_breakdown') or [],
            'period': analysis.get('period'),
            'districts': market_packet.get('districts') or [],
            'edition': edition,
            'sample_version': analysis.get('sample_version'),
            'market_state': analysis.get('state'),
        }
    return None


def _resolve_from_transactions(
    market_info: dict | None,
    region: str,
    target_area: Decimal,
) -> tuple[dict | None, str | None, dict | None]:
    """Priority 3: area-normalized median of comparable 0-5y apartments in the same district & 5 m2 band.

    Requires BOTH >= 3 transactions AND >= MIN_COMPLEXES (3) independent complexes.
    Returns (resolved_payload, failure_reason, diagnostic_counts).
    """
    if not market_info or not market_info.get('rows'):
        return None, 'market_transactions_unavailable', None
    band = area_band(target_area)
    band_row = next((r for r in market_info['rows'] if r.get('area_min_m2') == band), None)
    if not isinstance(band_row, dict):
        return None, 'no_comparable_area_band_transactions', {'area_band_m2': [band, band + 5]}
    cohort = band_row.get('new')
    if not isinstance(cohort, dict):
        return None, 'no_comparable_new_apartment_transactions', {'area_band_m2': [band, band + 5]}
    tx_count = int(cohort.get('transaction_count') or 0)
    complex_count = int(cohort.get('complex_count') or 0)
    diag = {
        'area_band_m2': [band, band + 5],
        'transaction_count': tx_count,
        'complex_count': complex_count,
    }
    if tx_count < MIN_TRANSACTIONS:
        return None, 'insufficient_comparable_transactions', diag
    if complex_count < MIN_COMPLEXES or cohort.get('sparse_complexes') is True:
        return None, 'insufficient_independent_complexes', diag
    unit_dist = cohort.get('krw_per_exclusive_m2')
    if not isinstance(unit_dist, dict) or _positive_decimal(unit_dist.get('median')) is None:
        return None, 'comparable_unit_price_unavailable', diag

    scaled_dist = {
        key: int(round(Decimal(str(unit_dist[key])) * target_area))
        for key in ('q1', 'median', 'q3')
        if _positive_decimal(unit_dist.get(key)) is not None
    }
    resolved_price = scaled_dist.get('median')
    if _positive_int(resolved_price) is None:
        return None, 'comparable_unit_price_unavailable', diag
    period = market_info.get('period')
    source_date = period[1] if isinstance(period, list) and len(period) >= 2 else None
    return {
        'resolved_price_krw': resolved_price,
        'resolution_method': 'area_normalized_district_new_transaction_median',
        'source_classification': 'comparable_new_apartment_transactions',
        'value_kind': 'market_assumed',
        'source_date': source_date,
        'source_edition': market_info.get('edition'),
        'geographic_scope': {
            'scope': 'district',
            'region': region,
            'districts': list(market_info.get('districts') or []),
            'area_band_m2': [band, band + 5],
        },
        'temporal_scope': {
            'period': period,
            'building_age_years': [0, 5],
            'age_basis': 'contract_year_minus_build_year',
        },
        'transaction_count': tx_count,
        'complex_count': complex_count,
        'supporting_distribution_krw': scaled_dist,
        'supporting_unit_distribution_krw_m2': {
            k: int(unit_dist[k]) for k in ('q1', 'median', 'q3') if k in unit_dist and unit_dist[k] is not None
        },
        'eligibility_status': 'eligible',
        'unavailability_reason': None,
    }, None, diag


def _resolve_from_comparable_notices(
    reviewed_supply: dict | None,
    region: str,
    target_area: Decimal,
    selected_site_key: str | None,
    reference_date: str | None,
) -> tuple[dict | None, list[dict]]:
    """Priority 4: comparable initial general-sale notices in same district & 5 m2 band.

    Requires >= MIN_COMPLEXES (3) independent comparable projects to produce an eligible
    benchmark; fewer projects are returned strictly as reference-only observations.
    """
    if not isinstance(reviewed_supply, dict):
        return None, []
    band = area_band(target_area)
    observations: list[dict] = []
    project_unit_prices: dict[str, list[Decimal]] = {}
    editions: set[str] = set()
    dates: list[str] = []

    for proto in reviewed_supply.get('prototypes') or []:
        source = proto.get('source') or {}
        site = source.get('site')
        if not site or (selected_site_key and site == selected_site_key):
            continue
        for model in proto.get('models') or []:
            if _positive_int(model.get('general_units')) is None:
                continue
            model_area = _positive_decimal(model.get('exclusive_m2'))
            max_price = _positive_int(model.get('max_advertised_price_krw'))
            if model_area is None or max_price is None or area_band(model_area) != band:
                continue
            unit_price = Decimal(max_price) / model_area
            project_unit_prices.setdefault(site, []).append(unit_price)
            if source.get('edition'):
                editions.add(str(source['edition']))
            if source.get('reference_date'):
                dates.append(str(source['reference_date']))
            observations.append({
                'site': site,
                'notice_key': source.get('notice_key'),
                'reference_date': source.get('reference_date'),
                'edition': source.get('edition'),
                'house_type': model.get('house_type'),
                'exclusive_m2': str(model_area),
                'general_units': model['general_units'],
                'max_advertised_price_krw': max_price,
                'supply_kind': 'initial',
                'price_definition': 'maximum_advertised_supply_price',
            })

    if not observations:
        return None, []

    independent_projects = len(project_unit_prices)
    if independent_projects < MIN_COMPLEXES:
        return None, observations

    # One median unit price per independent comparable project, then distribution across projects.
    per_project_medians = [
        Decimal(distribution(values)['median'])
        for values in project_unit_prices.values()
        if values
    ]
    unit_dist = distribution(per_project_medians)
    if not unit_dist or _positive_decimal(unit_dist.get('median')) is None:
        return None, observations
    scaled_dist = {
        key: int(round(Decimal(str(unit_dist[key])) * target_area))
        for key in ('q1', 'median', 'q3')
        if key in unit_dist and unit_dist[key] is not None
    }
    resolved_price = scaled_dist.get('median')
    if _positive_int(resolved_price) is None:
        return None, observations
    return {
        'resolved_price_krw': resolved_price,
        'resolution_method': 'area_normalized_comparable_initial_notice_median',
        'source_classification': 'comparable_initial_sale_notices',
        'value_kind': 'market_assumed',
        'source_date': max(dates) if dates else reference_date,
        'source_edition': ','.join(sorted(editions)) if editions else None,
        'geographic_scope': {
            'scope': 'district',
            'region': region,
            'area_band_m2': [band, band + 5],
        },
        'temporal_scope': {
            'reference_date': reference_date,
            'supply_kind': 'initial',
            'price_definition': 'maximum_advertised_supply_price',
        },
        'transaction_count': len(observations),
        'complex_count': independent_projects,
        'supporting_distribution_krw': scaled_dist,
        'supporting_unit_distribution_krw_m2': {k: int(unit_dist[k]) for k in ('q1', 'median', 'q3')},
        'eligibility_status': 'eligible',
        'unavailability_reason': None,
        'reference_observations': observations[:5],
    }, observations


def _existing_row_classification(request: dict, row: dict) -> tuple[str, str, str]:
    """Classify an already-populated row price without fabricating provenance."""
    row_id = row.get('row_id')
    adoptions = request.get('p32_price_adoptions')
    if not isinstance(adoptions, dict):
        latest = request.get('p32_price_adoption')
        adoptions = {latest['row_id']: latest} if isinstance(latest, dict) and 'row_id' in latest else {}
    adoption = adoptions.get(row_id) if isinstance(row_id, str) else None
    if isinstance(adoption, dict) and adoption.get('price_krw') == row.get('price_krw'):
        if adoption.get('method') == 'user_assumption_with_market_observation':
            return 'explicit_adoption', 'user_entered', 'explicit_geographic_market_assumption'
        return 'explicit_adoption', 'user_entered', 'explicit_approved_market_adoption'

    benchmarks = ((request.get('sale_price_benchmarks') or {}).get('rows') or {})
    bench = benchmarks.get(row_id) if isinstance(row_id, str) else None
    if isinstance(bench, dict) and bench.get('resolved_price_krw') == row.get('price_krw'):
        return (
            bench.get('source_classification') or 'comparable_new_apartment_transactions',
            bench.get('value_kind') or 'market_assumed',
            bench.get('resolution_method') or 'shared_sale_price_benchmark',
        )

    general_sale = ((request.get('budget') or {}).get('base_evidence') or {}).get('general_sale') or {}
    if general_sale.get('status') == 'observed':
        return 'official_project_sale_notice', 'observed', 'existing_official_price'
    return 'user_entered', 'user_entered', 'existing_user_price'


def resolve_project_sale_price_benchmarks(
    source: dict,
    request: dict,
    *,
    sites: dict | None = None,
    market_comparison_data: dict | None = None,
    reviewed_supply: dict | None = None,
    market_loader=None,
    sites_loader=None,
    supply_loader=None,
    target_row_ids: set[str] | None = None,
    check_staleness: bool = False,
) -> dict:
    """Resolve sale price benchmarks for all applicable general-sale rows/housing types.

    Read-only: never mutates `source` or `request`.
    """
    plan = (request or {}).get('plan') or {}
    scenario = (request or {}).get('scenario') or {}
    project = (source or {}).get('project_review') or {}
    identity_conflict = bool(isinstance(project, dict) and project.get('identity_conflict'))
    region = extract_project_region(source)
    reference_date = plan.get('reference_date')
    general_sale_units = (plan.get('allocations') or {}).get('general_sale')

    products_by_type: dict[str, dict] = {}
    for product in plan.get('products') or []:
        if (isinstance(product, dict)
                and product.get('allocation') == 'general_sale'
                and isinstance(product.get('type_id'), str)):
            products_by_type[product['type_id']] = product

    raw_rows = scenario.get('price_rows')
    rows: list[dict] = list(raw_rows) if isinstance(raw_rows, list) else []
    if not rows and products_by_type:
        # Synthesize read-only target descriptors when price_rows is not yet materialized.
        rows = [
            {
                'row_id': f'type:{type_id}',
                'type_id': type_id,
                'units': product.get('units'),
                'price_krw': None,
                'floor': '미지정',
                '_virtual': True,
            }
            for type_id, product in products_by_type.items()
            if _positive_int(product.get('units')) is not None
        ]

    row_count_by_type: dict[str, int] = {}
    for row in rows:
        tid = row.get('type_id')
        if isinstance(tid, str):
            row_count_by_type[tid] = row_count_by_type.get(tid, 0) + 1

    existing_bench_rows = ((request.get('sale_price_benchmarks') or {}).get('rows') or {})
    needs_resolution = any(
        isinstance(row, dict)
        and (target_row_ids is None or row.get('row_id') in target_row_ids)
        and (
            row.get('price_krw') is None
            or (check_staleness and row.get('row_id') in existing_bench_rows)
        )
        for row in rows
    )

    loaded_sites = None
    matched_site_key, matched_site_entry = None, None
    market_info = None
    supply_data = reviewed_supply
    current_market_edition = None

    if not identity_conflict and needs_resolution:
        if sites is not None:
            loaded_sites = sites
        else:
            loader = sites_loader or get_sites
            try:
                loaded_sites = loader()
            except Exception:
                loaded_sites = None
        matched_site_key, matched_site_entry = _matched_project_site(source, loaded_sites)

        if market_comparison_data is not None:
            market_info = _normalize_market_packet(None, market_comparison_data)
        elif region:
            loader = market_loader or _default_market_loader
            try:
                packet = loader(region)
            except Exception:
                packet = None
            market_info = _normalize_market_packet(packet, None)
        if market_info:
            current_market_edition = market_info.get('edition')

    resolved_items: list[dict] = []
    supply_loaded = supply_data is not None

    for row in rows:
        if not isinstance(row, dict):
            continue
        row_id = row.get('row_id')
        type_id = row.get('type_id')
        product = products_by_type.get(type_id) if isinstance(type_id, str) else None
        target_area = _positive_decimal(product.get('private_m2')) if product else None
        area_str = format(target_area.normalize(), 'f') if target_area is not None else None
        uniform_across_floors = row_count_by_type.get(type_id, 0) > 1
        existing_price = row.get('price_krw')
        existing_auto = existing_bench_rows.get(row_id) if isinstance(row_id, str) else None

        # Priority 1: Preserve existing valid price (unless explicitly refreshing a stale auto-benchmark).
        if _positive_int(existing_price) is not None or existing_price == 0:
            src_cls, val_kind, method = _existing_row_classification(request, row)
            is_auto = isinstance(existing_auto, dict) and existing_auto.get('resolved_price_krw') == existing_price
            stale = bool(
                is_auto
                and current_market_edition
                and existing_auto.get('source_classification') == 'comparable_new_apartment_transactions'
                and existing_auto.get('source_edition')
                and existing_auto.get('source_edition') != current_market_edition
            )
            if not (check_staleness and stale and target_row_ids is not None and row_id in target_row_ids):
                base_item = deepcopy(existing_auto) if is_auto else {}
                item = {
                    'row_id': row_id,
                    'type_id': type_id,
                    'private_m2': area_str,
                    'resolved_price_krw': existing_price,
                    'resolution_method': base_item.get('resolution_method', method),
                    'source_classification': base_item.get('source_classification', src_cls),
                    'value_kind': base_item.get('value_kind', val_kind),
                    'source_date': base_item.get('source_date'),
                    'source_edition': base_item.get('source_edition'),
                    'geographic_scope': base_item.get('geographic_scope'),
                    'temporal_scope': base_item.get('temporal_scope'),
                    'transaction_count': base_item.get('transaction_count'),
                    'complex_count': base_item.get('complex_count'),
                    'supporting_distribution_krw': base_item.get('supporting_distribution_krw'),
                    'supporting_unit_distribution_krw_m2': base_item.get('supporting_unit_distribution_krw_m2'),
                    'eligibility_status': 'preserved',
                    'unavailability_reason': None,
                    'stale': stale,
                    'uniform_across_floors': bool(base_item.get('uniform_across_floors', uniform_across_floors)),
                    'is_automatic_benchmark': is_auto,
                }
                resolved_items.append(item)
                continue

        if target_row_ids is not None and row_id not in target_row_ids:
            continue

        base_unavailable = {
            'row_id': row_id,
            'type_id': type_id,
            'private_m2': area_str,
            'resolved_price_krw': None,
            'resolution_method': None,
            'source_classification': 'unavailable',
            'value_kind': 'unavailable',
            'source_date': None,
            'source_edition': current_market_edition,
            'geographic_scope': {'scope': 'district', 'region': region} if region else None,
            'temporal_scope': None,
            'transaction_count': None,
            'complex_count': None,
            'supporting_distribution_krw': None,
            'supporting_unit_distribution_krw_m2': None,
            'eligibility_status': 'unavailable',
            'unavailability_reason': None,
            'stale': False,
            'uniform_across_floors': uniform_across_floors,
            'is_automatic_benchmark': False,
        }

        if identity_conflict:
            resolved_items.append({**base_unavailable, 'unavailability_reason': 'project_identity_conflict'})
            continue

        # Priority 2: Verified official sale notice belonging to the selected project.
        if matched_site_entry is not None and isinstance(type_id, str):
            official = _official_project_notice_price(
                matched_site_key, matched_site_entry, type_id, target_area, reference_date,
            )
            if official is not None:
                resolved_items.append({
                    **base_unavailable,
                    **official,
                    'uniform_across_floors': uniform_across_floors,
                    'is_automatic_benchmark': True,
                })
                continue

        if target_area is None:
            resolved_items.append({**base_unavailable, 'unavailability_reason': 'private_area_missing'})
            continue
        if not region:
            resolved_items.append({**base_unavailable, 'unavailability_reason': 'region_missing'})
            continue

        # Priority 3: Eligible transaction median of comparable 0-5y apartments (area-normalized).
        tx_resolved, tx_reason, tx_diag = _resolve_from_transactions(market_info, region, target_area)
        if tx_resolved is not None:
            resolved_items.append({
                **base_unavailable,
                **tx_resolved,
                'uniform_across_floors': uniform_across_floors,
                'is_automatic_benchmark': True,
            })
            continue

        # Priority 4: Eligible comparable initial sale notice observations (>= MIN_COMPLEXES projects).
        if not supply_loaded and region and reference_date:
            s_loader = supply_loader or _default_supply_loader
            try:
                supply_data = s_loader(region, reference_date, general_sale_units)
            except Exception:
                supply_data = None
            supply_loaded = True
        notice_resolved, notice_refs = _resolve_from_comparable_notices(
            supply_data, region, target_area, matched_site_key, reference_date,
        )
        if notice_resolved is not None:
            resolved_items.append({
                **base_unavailable,
                **notice_resolved,
                'uniform_across_floors': uniform_across_floors,
                'is_automatic_benchmark': True,
            })
            continue

        # Priority 5: Unavailable (retain reference-only comparable notices if present).
        unavail = dict(base_unavailable)
        if tx_diag:
            unavail['transaction_count'] = tx_diag.get('transaction_count')
            unavail['complex_count'] = tx_diag.get('complex_count')
            if tx_diag.get('area_band_m2') and isinstance(unavail.get('geographic_scope'), dict):
                unavail['geographic_scope'] = {
                    **unavail['geographic_scope'],
                    'area_band_m2': tx_diag['area_band_m2'],
                }
        if notice_refs:
            unavail['eligibility_status'] = 'reference_only'
            unavail['unavailability_reason'] = tx_reason or 'insufficient_comparable_notice_projects'
            unavail['reference_observations'] = notice_refs[:5]
        else:
            unavail['eligibility_status'] = (
                'ineligible' if tx_reason in ('insufficient_comparable_transactions', 'insufficient_independent_complexes')
                else 'unavailable'
            )
            unavail['unavailability_reason'] = tx_reason or 'no_comparable_evidence'
        resolved_items.append(unavail)

    return {
        'benchmark_version': BENCHMARK_VERSION,
        'site_id': plan.get('site_id'),
        'scenario_id': scenario.get('scenario_id'),
        'region': region,
        'source_edition': current_market_edition,
        'rows': resolved_items,
        'stale_row_ids': [item['row_id'] for item in resolved_items if item.get('stale')],
    }


def _stored_benchmark_record(item: dict) -> dict:
    """Compact deterministic provenance record stored on ReviewRequest.sale_price_benchmarks.rows[row_id]."""
    return {
        'row_id': item['row_id'],
        'type_id': item['type_id'],
        'private_m2': item['private_m2'],
        'resolved_price_krw': item['resolved_price_krw'],
        'resolution_method': item['resolution_method'],
        'source_classification': item['source_classification'],
        'value_kind': item['value_kind'],
        'source_date': item['source_date'],
        'source_edition': item['source_edition'],
        'geographic_scope': item['geographic_scope'],
        'temporal_scope': item['temporal_scope'],
        'transaction_count': item['transaction_count'],
        'complex_count': item['complex_count'],
        'supporting_distribution_krw': item['supporting_distribution_krw'],
        'supporting_unit_distribution_krw_m2': item['supporting_unit_distribution_krw_m2'],
        'eligibility_status': item['eligibility_status'],
        'uniform_across_floors': bool(item.get('uniform_across_floors')),
        'confirmation': 'auto_benchmark',
    }


def populate_sale_price_benchmarks(
    source: dict,
    request: dict,
    *,
    target_row_ids: set[str] | None = None,
    refresh_stale: bool = False,
    create_missing_rows: bool = False,
    sites: dict | None = None,
    market_comparison_data: dict | None = None,
    reviewed_supply: dict | None = None,
    market_loader=None,
    sites_loader=None,
    supply_loader=None,
) -> tuple[dict, dict]:
    """Populate eligible missing (or stale auto-benchmark) general-sale prices into a copied request.

    Never overwrites valid official prices, user-entered prices, or explicit P32 adoptions.
    Never writes zero as a substitute for missing prices.
    """
    next_req = deepcopy(request)
    plan = next_req.get('plan') or {}
    scenario = next_req.get('scenario') or {}

    created_rows = False
    if create_missing_rows and scenario.get('price_rows') is None:
        products = plan.get('products') or []
        generated = [
            {
                'row_id': f'studio-{idx}',
                'type_id': p['type_id'],
                'units': p['units'],
                'price_krw': None,
                'floor': '미지정',
            }
            for idx, p in enumerate(products)
            if isinstance(p, dict)
            and p.get('allocation') == 'general_sale'
            and isinstance(p.get('type_id'), str)
            and _positive_int(p.get('units')) is not None
        ]
        if generated:
            scenario['price_rows'] = generated
            created_rows = True

    if refresh_stale:
        # First detect which existing auto-benchmark rows are stale against current edition.
        probe = resolve_project_sale_price_benchmarks(
            source, next_req,
            sites=sites, market_comparison_data=market_comparison_data, reviewed_supply=reviewed_supply,
            market_loader=market_loader, sites_loader=sites_loader, supply_loader=supply_loader,
            target_row_ids=target_row_ids, check_staleness=True,
        )
        stale_ids = set(probe.get('stale_row_ids') or [])
        if stale_ids:
            for row in scenario.get('price_rows') or []:
                if isinstance(row, dict) and row.get('row_id') in stale_ids:
                    row['price_krw'] = None

    resolution = resolve_project_sale_price_benchmarks(
        source, next_req,
        sites=sites, market_comparison_data=market_comparison_data, reviewed_supply=reviewed_supply,
        market_loader=market_loader, sites_loader=sites_loader, supply_loader=supply_loader,
        target_row_ids=target_row_ids, check_staleness=False,
    )

    by_row_id = {
        item['row_id']: item
        for item in resolution['rows']
        if item.get('eligibility_status') == 'eligible' and _positive_int(item.get('resolved_price_krw')) is not None
    }
    if not by_row_id:
        if created_rows:
            next_req['scenario']['price_rows'] = None
        return next_req, resolution

    existing_meta = deepcopy(next_req.get('sale_price_benchmarks') or {})
    stored_rows = deepcopy(existing_meta.get('rows') or {})
    applied_any = False
    applied_market_assumed = False
    applied_official = False
    latest_date = None
    latest_edition = None

    for row in scenario.get('price_rows') or []:
        if not isinstance(row, dict):
            continue
        rid = row.get('row_id')
        if rid not in by_row_id or row.get('price_krw') is not None:
            continue
        item = by_row_id[rid]
        row['price_krw'] = item['resolved_price_krw']
        stored_rows[rid] = _stored_benchmark_record(item)
        applied_any = True
        if item['value_kind'] == 'observed':
            applied_official = True
        else:
            applied_market_assumed = True
        if item.get('source_date') and (latest_date is None or item['source_date'] > latest_date):
            latest_date = item['source_date']
        if item.get('source_edition'):
            latest_edition = item['source_edition']

    if not applied_any:
        if created_rows:
            next_req['scenario']['price_rows'] = None
        return next_req, resolution

    next_req['sale_price_benchmarks'] = {
        'benchmark_version': BENCHMARK_VERSION,
        'site_id': plan.get('site_id'),
        'scenario_id': scenario.get('scenario_id'),
        'region': resolution.get('region'),
        'source_edition': resolution.get('source_edition') or latest_edition,
        'rows': stored_rows,
    }

    base_ev = (next_req.get('budget') or {}).get('base_evidence') or {}
    gs = base_ev.get('general_sale')
    if isinstance(gs, dict):
        current_status = gs.get('status')
        current_ref = str(gs.get('source_ref') or '')
        if applied_market_assumed:
            if current_status in (None, 'unknown') or current_ref in ('', 'catalog-only') or current_ref.startswith('sale-price-benchmark:'):
                gs['status'] = 'assumed'
                gs['source_ref'] = f'sale-price-benchmark:{latest_edition or BENCHMARK_VERSION}'
                if latest_date:
                    gs['as_of'] = latest_date
                gs['note'] = '시장 기반 참고 분양가 가정(공유 기준가 자동 적용 · 공식 분양가 아님).'
        elif applied_official and current_status in (None, 'unknown'):
            gs['status'] = 'observed'
            gs['source_ref'] = f'official-sale-notice:{latest_edition or BENCHMARK_VERSION}'
            if latest_date:
                gs['as_of'] = latest_date
            gs['note'] = '해당 사업지 공식 분양공고 기준가가 적용되었습니다.'

    return next_req, resolution


def dispatch(handler, session_id: str, action: str):
    """HTTP dispatch for /api/x1/sessions/{id}/sale-price-benchmarks/(recommend|refresh)."""
    try:
        handler.check_origin()
        if urlsplit(handler.path).query:
            raise SessionError('invalid_benchmark_request')
        body = handler.read_body()
        if not isinstance(body, dict):
            raise SessionError('invalid_benchmark_request')
        store = handler.store()
        envelope = store.get(session_id)
        view = envelope['view']
        if action == 'recommend':
            result = resolve_project_sale_price_benchmarks(
                view['source'], view['request'], check_staleness=True,
            )
            return handler.respond(200, result)
        if action != 'refresh':
            raise SessionError('invalid_benchmark_request', 404)

        revision = body.get('revision')
        operation_id = body.get('operation_id')
        if type(revision) is not int or not isinstance(operation_id, str) or not operation_id.strip():
            raise SessionError('invalid_benchmark_request')
        if view['revision'] != revision:
            raise SessionError('revision_conflict', 409)

        # Fetch market evidence outside the session store lock.
        region = extract_project_region(view['source'])
        market_packet = _default_market_loader(region) if region else None
        sites = get_sites()

        def _resolve_refresh(current_envelope, _cmd_body):
            cmd_view = current_envelope['view']
            updated, _ = populate_sale_price_benchmarks(
                cmd_view['source'],
                cmd_view['request'],
                refresh_stale=True,
                create_missing_rows=True,
                sites=sites,
                market_loader=(lambda _r: market_packet),
            )
            return updated

        updated = store.command(
            session_id,
            {
                'operation': 'refresh_sale_price_benchmarks',
                'operation_id': operation_id,
                'revision': revision,
            },
            sale_price_benchmark_resolver=_resolve_refresh,
            wait_for=handler.wait_for_operation,
        )
        return handler.respond(200, updated)
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except (KeyError, TypeError, ValueError) as error:
        return handler.respond(422, {'error': str(error) or 'invalid_benchmark_request'})
