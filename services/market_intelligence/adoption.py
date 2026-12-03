"""Explicit, versioned adoption of a server-approved P32 Scenario price."""
from decimal import Decimal
import re

from services.data_adapter.service import digest
from services.x1_consumer.sessions import SessionError

from .analysis import FILTER_KEYS, evidence_version, market_analysis, parse_filters
from .housing_price import MIN_COMPLEXES
from .http import resolve_product_site
from .repository import database_selection, get_snapshot

SELECTION_FIELDS = {'site', 'scenario_id', 'revision', 'event_version', 'evidence_version',
                    'house_type', 'exclusive_m2', 'sample_version', 'filters'}
CONFIRM_FIELDS = {'confirmed', 'confirmation_token', 'operation_id'}
VERSION = re.compile(r'[a-f0-9]{64}')
AREA = re.compile(r'[0-9]{1,4}(?:\.[0-9]{1,4})?')


def selection(body, *, applying=False):
    if set(body) != SELECTION_FIELDS | (CONFIRM_FIELDS if applying else set()):
        raise SessionError('market_price_invalid_request')
    values = {key: body[key] for key in SELECTION_FIELDS}
    if (any(type(values[k]) is not int or values[k] < 0 for k in ('revision', 'event_version'))
            or not isinstance(values['scenario_id'], str) or not 1 <= len(values['scenario_id']) <= 128
            or any(values[k] is not None and
                   (not isinstance(values[k], str) or not VERSION.fullmatch(values[k]))
                   for k in ('evidence_version', 'sample_version'))
            or values['site'] is not None and (not isinstance(values['site'], str)
                or not re.fullmatch(r'[a-z0-9_]{1,64}', values['site']))
            or values['house_type'] is not None and (not isinstance(values['house_type'], str)
                or not 1 <= len(values['house_type']) <= 64)
            or values['exclusive_m2'] is not None and (not isinstance(values['exclusive_m2'], str)
                or not AREA.fullmatch(values['exclusive_m2']) or Decimal(values['exclusive_m2']) <= 0)
            or not isinstance(values['filters'], dict) or set(values['filters']) - FILTER_KEYS
            or any(not isinstance(value, str) for value in values['filters'].values())):
        raise SessionError('market_price_invalid_request')
    try:
        parse_filters(values['filters'])
    except ValueError:
        raise SessionError('market_price_invalid_request') from None
    if applying and (body['confirmed'] is not True or not isinstance(body['confirmation_token'], str)
                     or not VERSION.fullmatch(body['confirmation_token'])):
        raise SessionError('market_price_confirmation_required', 409)
    return values


def blocked(*reasons):
    return {'state': 'ineligible', 'reasons': list(reasons), 'candidate': None, 'confirmation_token': None}


def target_row(view, approval, area):
    request = view['request']
    target = approval.get('finance_type_id')
    products = [p for p in request['plan']['products'] or [] if p['type_id'] == target]
    rows = [r for r in request['scenario']['price_rows'] or [] if r['type_id'] == target]
    if (len(products) != 1 or len(rows) != 1 or products[0].get('allocation') != 'general_sale'
            or products[0].get('private_m2') is None or Decimal(products[0]['private_m2']) != area
            or not isinstance(rows[0]['row_id'], str) or type(rows[0].get('units')) is not int
            or rows[0]['units'] <= 0 or rows[0]['units'] != products[0].get('units')
            or rows[0]['row_id'] != approval.get('finance_row_id')):
        return None
    return rows[0]


def evaluate(envelope, values, *, snapshot=None):
    view = envelope['view']
    if (view['revision'] != values['revision'] or envelope['event_version'] != values['event_version']
            or view['request']['scenario']['scenario_id'] != values['scenario_id']):
        raise SessionError('market_scenario_changed', 409)

    sites, _ = get_snapshot() if snapshot is None else snapshot
    if sites is None:
        return blocked('market_snapshot_unavailable')

    # Identity attestation and administrative edition must come from the selected X1 record.
    try:
        site, binding = resolve_product_site(sites, envelope, values['scenario_id'], values['site'])
    except SessionError as error:
        if error.code == 'market_site_binding_unverified':
            return blocked('verified_site_binding_required', 'approved_market_price_unavailable')
        raise
    entry = sites[site]
    version = evidence_version(entry)
    if values['evidence_version'] is not None and values['evidence_version'] != version:
        raise SessionError('market_evidence_changed', 409)
    housing = entry.get('indicators', {}).get('resale_market', {}).get('exploratory_housing_prices', {})
    model = housing.get('models', {}).get(values['house_type'])
    approval = entry.get('_approved_adoption')
    if not isinstance(approval, dict) or approval.get('state') != 'approved':
        return blocked('approved_market_price_unavailable')
    if model is None or values['exclusive_m2'] is None:
        return blocked('housing_type_required')
    area = Decimal(values['exclusive_m2'])
    if (approval.get('house_type') != values['house_type'] or model.get('target_exclusive_m2') is None
            or Decimal(model['target_exclusive_m2']) != area or approval.get('exclusive_m2') is None
            or Decimal(approval['exclusive_m2']) != area):
        return blocked('approved_target_mismatch')
    approved = model.get('krw_per_target_unit')
    if (type(approved) is not int or not 1 <= approved <= 2**53 - 1
            or approved != approval.get('price_krw')
            or approval.get('method') != 'transaction_weighted_target_median'
            or not isinstance(approval.get('approval_ref'), str) or not approval['approval_ref'].strip()):
        return blocked('approved_market_price_unavailable')

    if not values['evidence_version'] or not values['sample_version']:
        return blocked('market_sample_required')
    if values['sample_version'] != approval.get('sample_version'):
        return blocked('market_sample_not_approved')
    filters = parse_filters(values['filters'])
    if filters['scope'] != 'primary' or filters['property_type'] != 'apartment':
        return blocked('market_sample_not_approved')
    current = market_analysis(entry, filters, version, target_area=area)
    if current['sample_version'] != values['sample_version']:
        raise SessionError('market_sample_changed', 409)
    if (current['state'] != 'observed' or current['summary']['complex_count'] < MIN_COMPLEXES
            or current['summary'].get('target_median_krw') != approved):
        return blocked('market_sample_not_eligible')
    if view['calculation_state'] != 'current' or (view.get('result') or {}).get('status') != 'calculated':
        return blocked('current_finance_run_required')
    row = target_row(view, approval, area)
    if row is None:
        return blocked('finance_target_row_unverified')
    if type(row.get('price_krw')) is not int or row['price_krw'] == approved:
        return blocked('finance_target_already_applied' if row.get('price_krw') == approved else 'finance_target_row_unverified')
    candidate = {
        'site': site, 'site_binding': binding, 'evidence_version': version,
        'sample_version': current['sample_version'], 'contract_window': current['contract_window'],
        'filters': current['filters'], 'complex_count': current['summary']['complex_count'],
        'transaction_count': current['summary']['transaction_count'],
        'house_type': values['house_type'], 'exclusive_m2': format(area.normalize(), 'f'),
        'row_id': row['row_id'], 'previous_price_krw': row['price_krw'], 'price_krw': approved,
        'approval_ref': approval['approval_ref'], 'method': approval['method'],
    }
    # Approval is intentionally excluded from evidence_version. Bind it separately
    # so approval changes invalidate confirmation without coupling unrelated sites.
    token = digest([envelope['session_id'], view['revision'], envelope['event_version'],
                    candidate, approval])
    return {'state': 'eligible', 'reasons': [], 'candidate': candidate, 'confirmation_token': token}


def apply_candidate(envelope, command, *, snapshot=None, selected=None):
    if selected is not None and database_selection() != selected:
        raise SessionError('market_evidence_changed', 409)
    preview = evaluate(envelope, command['selection'], snapshot=snapshot)
    if selected is not None and database_selection() != selected:
        raise SessionError('market_evidence_changed', 409)
    if preview['state'] != 'eligible':
        raise SessionError(preview['reasons'][0], 409)
    if preview['confirmation_token'] != command['confirmation_token']:
        raise SessionError('market_price_confirmation_changed', 409)
    return {**preview['candidate'], 'operation_id': command['operation_id']}


def dispatch(handler, session_id, action):
    from urllib.parse import urlsplit

    try:
        handler.check_origin()
        if urlsplit(handler.path).query:
            raise SessionError('market_price_invalid_request')
        body = handler.read_body()
        if isinstance(body, dict) and 'market_query' in body:
            from .geographic_adoption import dispatch as adopt_geographic
            return adopt_geographic(handler, session_id, action, body)
        applying = action == 'apply'
        values = selection(body, applying=applying)
        store = handler.store()
        if not applying:
            # No preview operation is stored. Cancel means discard the confirmation.
            return handler.respond(200, evaluate(store.get(session_id), values))
        # The potentially slow immutable packet read occurs outside the shared
        # session lock. The selected configuration is rechecked inside it.
        selected = database_selection()
        snapshot = get_snapshot() if selected is not None else None
        result = store.command(session_id, {
            'operation': 'adopt_market_price', 'operation_id': body['operation_id'],
            'revision': values['revision'], 'selection': values,
            'confirmed': body['confirmed'], 'confirmation_token': body['confirmation_token'],
        }, market_price_resolver=lambda envelope, command: apply_candidate(
            envelope, command, snapshot=snapshot, selected=selected))
        return handler.respond(200, result)
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except (TypeError, KeyError, ValueError, ArithmeticError):
        return handler.respond(503, {'error': 'market_snapshot_unavailable'})
    except ConnectionError:
        return None
