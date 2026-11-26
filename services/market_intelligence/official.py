"""Source-scoped normalization for reviewed Site bindings and recorded editions."""
from collections import defaultdict
from decimal import Decimal

from . import applyhome
from .competition import capture_rows, distinct_rows, normalize_general, normalize_special
from .supply import (
    active_supply_events, iso_date, month, normalize_model, normalize_notice,
    occupancy_match, provider_key, supply_balance, units,
)


def exact_json(value):
    if isinstance(value, Decimal):
        return format(value, 'f')
    raise TypeError(type(value).__name__)


def provenance(capture):
    return {
        'source': 'applyhome',
        'endpoint': capture['endpoint'],
        'retrievals': [{key: page.get(key) for key in
                        ('retrieved_utc', 'sha256', 'http_status', 'requested_page', 'matchCount')}
                       for page in capture['pages']],
    }


def sum_observed(values):
    values = list(values)
    return sum(values) if values and None not in values else None


def editions(captures, endpoints, *, models=False):
    """Keep conflicting versions visible and collapse identical rows within an edition."""
    result = defaultdict(dict)
    for capture in captures.values():
        endpoint = capture['endpoint']
        if endpoint not in endpoints:
            continue
        state, rows = capture_rows(capture)
        if state != 'observed':
            continue
        keys = [provider_key(row, model=models) for row in rows]
        if None in keys or len(keys) != len(set(keys)):
            continue
        for key, row in zip(keys, rows):
            identity = (endpoint, tuple(sorted(row.items())))
            existing = result[key].setdefault(identity, {
                'raw': row, 'endpoint': endpoint, 'observations': [],
            })
            existing['observations'].append(provenance(capture))
    return {key: list(versions.values()) for key, versions in result.items()}


def demand(capture, models, key, *, special):
    if capture is None:
        return {'state': 'unavailable', 'rows': [], 'provenance': []}
    evidence = [provenance(capture)]
    state, rows = capture_rows(capture)
    if state != 'observed':
        return {'state': state, 'rows': [], 'provenance': evidence}
    try:
        normalized = distinct_rows(rows, normalize_special if special else normalize_general)
    except ValueError:
        return {'state': 'conflicting', 'rows': [], 'provenance': evidence}
    if any(row_key[:2] != key for row_key in normalized):
        return {'state': 'conflicting', 'rows': [], 'provenance': evidence}
    by_model = {tuple(model['key']): model for model in models if model.get('house_type')}
    types = defaultdict(list)
    for model in by_model.values():
        types[model['house_type']].append(model)
    groups = defaultdict(list)
    unresolved = []
    for row_key, row in normalized.items():
        matches = types[row_key[-1]] if special else [by_model.get(row_key[:3])]
        if (len(matches) != 1 or matches[0] is None
                or not special and matches[0]['house_type'] != row['house_type']):
            unresolved.append(row)
        else:
            groups[tuple(matches[0]['key'])].append(row)
    joined = []
    for model_key, group in groups.items():
        model = by_model[model_key]
        result = {'model_key': model_key, 'house_type': model['house_type'], 'rows': group}
        if not special:
            denominators = {row['competition_supply_units'] for row in group}
            result['competition_general_units'] = next(iter(denominators)) if len(denominators) == 1 else None
            result['competition_general_units_state'] = (
                'conflicting' if len(denominators) > 1 else
                'unavailable' if None in denominators else 'observed')
            result['announced_general_units'] = model['general_units']
            result['application_count_sum'] = sum_observed(row['applications'] for row in group)
        else:
            row, = group
            result['regional_application_count_sum'] = sum_observed(
                count for category in row['categories'].values()
                for count in category['applications_by_region'].values())
        joined.append(result)
    missing_models = sorted(by_model.keys() - groups.keys())
    partial = bool(unresolved or missing_models or any(model['state'] != 'observed' for model in models))
    totals = None
    if not partial:
        fields = ('regional_application_count_sum',) if special else (
            'announced_general_units', 'competition_general_units', 'application_count_sum')
        totals = {field: sum_observed(entry[field] for entry in joined) for field in fields}
    return {'state': 'partial' if partial else 'observed', 'models': joined,
            'unresolved_rows': unresolved, 'missing_model_keys': missing_models,
            'totals': totals, 'provenance': evidence}


def demand_capture(captures, endpoint, key):
    filters = applyhome.eq('HOUSE_MANAGE_NO', key[0]) | applyhome.eq('PBLANC_NO', key[1])
    hits = [capture for capture in captures.values()
            if capture['endpoint'] == endpoint and capture['filters'] == filters]
    # Keep the complete observations ordered, even when an attempted refresh failed.
    hits.sort(key=lambda capture: (capture['pages'][-1].get('retrieved_utc') or '') if capture['pages'] else '')
    selected = next((capture for capture in reversed(hits) if capture['complete'] and capture['pages']), None)
    return selected, [provenance(capture) for capture in hits], bool(hits and hits[-1] is not selected)


def official_evidence(site, supply_captures, competition_captures, occupancy_rows, occupancy_source):
    notices = editions(supply_captures, {applyhome.NOTICE, applyhome.REMAINING})
    indexed_models = editions(supply_captures, {applyhome.MODEL, applyhome.REMAINING_MODEL}, models=True)
    supply = []
    events = []
    for pair in site.get('notice_keys', []):
        key = tuple(pair)
        versions = notices.get(key, [])
        models = []
        for model_key, model_versions in indexed_models.items():
            if model_key[:2] != key:
                continue
            if len(model_versions) != 1:
                models.append({'key': model_key, 'state': 'conflicting', 'editions': model_versions})
                continue
            observed, = model_versions
            raw = observed['raw']
            models.append({**normalize_model(raw), 'house_type': raw['HOUSE_TY'],
                           'state': 'observed', 'provenance': observed['observations']})
        if len(versions) != 1:
            supply.append({'key': key, 'state': 'conflicting' if versions else 'unavailable',
                           'editions': versions, 'models': models})
            continue
        observed, = versions
        follow_up = observed['endpoint'] == applyhome.REMAINING
        raw = observed['raw']
        notice = normalize_notice(raw, follow_up=follow_up)
        kind = site.get('event_kinds', {}).get(key[1], 'remaining' if follow_up else 'initial')
        events.append({'id': ':'.join(key), 'kind': kind, 'units': notice['notice_supply_units']})
        competition = {}
        for label, endpoint in [('general', applyhome.GENERAL_COMPETITION),
                                ('special', applyhome.SPECIAL_COMPETITION)]:
            selected, history, last_failed = demand_capture(competition_captures, endpoint, key)
            competition[label] = {**demand(selected, models, key, special=label == 'special'),
                                  'observations': history, 'latest_refresh_failed': last_failed}
        model_state = ('partial' if any(model['state'] != 'observed' for model in models)
                       else 'observed' if models else 'unavailable')
        supply.append({**notice, 'state': 'observed', 'name': raw.get('HOUSE_NM'),
                       'official_address': raw.get('HSSPLY_ADRES'), 'kind': kind,
                       'special_subscription_start': iso_date(raw.get('SPSPLY_RCEPT_BGNDE')),
                       'special_subscription_end': iso_date(raw.get('SPSPLY_RCEPT_ENDDE')),
                       'winner_announcement_date': iso_date(raw.get('PRZWNER_PRESNATN_DE')),
                       'models_state': model_state, 'models': models, 'competition': competition,
                       'provenance': observed['observations']})
    coverage = occupancy_source['coverage']
    state, rows = occupancy_match(occupancy_rows, names=site['names'], addresses=site['addresses'],
                                  expected_month=site.get('move_month'), coverage=coverage)
    if state == 'candidate' and site.get('occupancy_reviewed') and site.get('move_month') == month(rows[0]['입주예정월']):
        state = 'verified_match'
    active = active_supply_events(events) if len(events) == len(supply) else None
    searches = [supply_captures[name] for name in site.get('search_captures', [])
                if name in supply_captures]
    searched = (searches and len(searches) == len(site['search_captures'])
                and all(capture['complete'] for capture in searches))
    if not supply:
        supply_state = 'unmatched' if searched else 'unavailable'
    else:
        supply_state = 'partial' if active is None else 'observed'
    return {
        'supply': {'state': supply_state, 'search_observations': [provenance(row) for row in searches],
                   'spatial_scope': 'reviewed_site_binding', 'project_units': site.get('project_units'),
                   'new_supply_units': supply_balance(events) if active is not None else None,
                   'announcements': supply},
        'occupancy': {'state': state, 'spatial_scope': 'documented_name_and_lot',
                      'reference': occupancy_source,
                      'candidates': [{'name': row['아파트명'], 'address': row['주소'],
                                      'expected_month': month(row['입주예정월']),
                                      'estimated_units': units(row.get('세대수'))}
                                     for row in rows]},
    }
