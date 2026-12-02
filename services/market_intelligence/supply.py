"""Supply normalization, candidate matching and reviewed event arithmetic."""
from collections import Counter
from datetime import date
from decimal import Decimal
import re

from domain.korean_identifiers import legacy_lot_address as lot_address, legacy_address_normalize as normalize


def provider_key(row, *, model=False):
    names = ('HOUSE_MANAGE_NO', 'PBLANC_NO', 'MODEL_NO') if model else ('HOUSE_MANAGE_NO', 'PBLANC_NO')
    key = tuple(row.get(name) for name in names)
    if all(isinstance(value, str) and re.fullmatch(r'[0-9]+', value) for value in key):
        return key
    return None


def units(value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r'[0-9]+', value):
        return int(value)
    return None


def month(value):
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r'([0-9]{4})-?(0[1-9]|1[0-2])', value)
    return '-'.join(match.groups()) if match else None


def iso_date(value):
    if isinstance(value, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            return None
    return None


def normalize_notice(row, *, follow_up):
    subscription_prefix = 'SUBSCRPT_RCEPT' if follow_up else 'RCEPT'
    return {
        'key': provider_key(row),
        'notice_supply_units': units(row.get('TOT_SUPLY_HSHLDCO')),
        'published_date': iso_date(row.get('RCRIT_PBLANC_DE')),
        'subscription_start': iso_date(row.get(subscription_prefix + '_BGNDE')),
        'subscription_end': iso_date(row.get(subscription_prefix + '_ENDDE')),
        'contract_start': iso_date(row.get('CNTRCT_CNCLS_BGNDE')),
        'contract_end': iso_date(row.get('CNTRCT_CNCLS_ENDDE')),
        'expected_move_month': month(row.get('MVN_PREARNGE_YM')),
        'provider_event_label': row.get('HOUSE_SECD_NM'),
    }


def decimal_field(value):
    if isinstance(value, str) and re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', value.strip()):
        return Decimal(value.strip())
    return None


def normalize_model(row):
    housing_type = row.get('HOUSE_TY')
    exclusive = re.fullmatch(r'([0-9]+\.[0-9]+)[A-Za-z]*', housing_type.strip()) if isinstance(housing_type, str) else None
    maximum = units(row.get('LTTOT_TOP_AMOUNT'))
    return {
        'key': provider_key(row, model=True),
        'general_units': units(row.get('SUPLY_HSHLDCO')),
        'special_units': units(row.get('SPSPLY_HSHLDCO')),
        'exclusive_m2': Decimal(exclusive[1]) if exclusive else None,
        'supply_m2': decimal_field(row.get('SUPLY_AR')),
        'max_advertised_price_krw': maximum * 10_000 if maximum is not None else None,
    }


def canonical_name(value):
    return re.sub(r'\s+', '', normalize(value)).casefold()


def anchor_lot(value):
    # Preserve the municipality, locality, main number and sub-number. Strip only the extent suffix.
    return lot_address(re.sub(r'\s+일원$', '', normalize(value)))


def candidate_rows(rows, *, names, addresses, name_field, address_field):
    names = {canonical_name(name) for name in names} - {'', '미정'}
    lots = {anchor_lot(address) for address in addresses} - {None}
    strong, partial = [], []
    for row in rows:
        same_name = canonical_name(row.get(name_field)) in names
        same_lot = anchor_lot(row.get(address_field)) in lots
        if same_name and same_lot:
            strong.append(row)
        elif same_name or same_lot:
            partial.append(row)
    return strong, partial


def occupancy_match(rows, *, names, addresses, expected_month, coverage):
    if rows is None:
        return 'unavailable', []
    strong, partial = candidate_rows(rows, names=names, addresses=addresses,
                                     name_field='아파트명', address_field='주소')
    if len(strong) == 1 and not partial:
        return 'candidate', strong
    if strong or partial:
        return 'ambiguous', strong + partial
    if expected_month and not coverage[0] <= expected_month <= coverage[1]:
        return 'out_of_coverage', []
    return 'unmatched', []


def row_diagnostics(rows, *, models=False):
    keys = Counter(provider_key(row, model=models) for row in rows)
    missing = keys.pop(None, 0)
    return {'rows': len(rows), 'missing_keys': missing,
            'duplicate_key_groups': sum(count > 1 for count in keys.values())}


def active_supply_events(events):
    """Evaluate one reviewed supply lineage in publisher-defined edition order.

    Each event has a unique edition ID, a kind and (except cancellation) units.
    Corrections/cancellations must refer to the current edition of their event.
    Preserve the original event kind when a replacement edition is observed.
    """
    current = {}
    seen = {}
    for event in events:
        edition, kind = event['id'], event['kind']
        if not isinstance(edition, str) or not edition:
            return None
        parent = event.get('replaces')
        quantity = units(event.get('units'))
        if edition in seen:
            if seen[edition] != event:
                return None
            continue
        if kind in {'corrected', 'cancelled'}:
            if parent not in current or (kind == 'corrected' and quantity is None):
                return None
            origin, _ = current.pop(parent)
            quantity = 0 if kind == 'cancelled' else quantity
        elif kind in {'initial', 'remaining', 'resupply'} and parent is None and quantity is not None:
            origin = kind
        else:
            return None
        seen[edition] = event
        current[edition] = (origin, quantity)
    return current


def supply_balance(events):
    current = active_supply_events(events)
    if current is None:
        return None
    initial = [quantity for origin, quantity in current.values() if origin == 'initial']
    return initial[0] if len(initial) == 1 else None
