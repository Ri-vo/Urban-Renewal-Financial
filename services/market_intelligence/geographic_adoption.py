"""Explicit user price assumption supported by a selected market observation."""
import re

from services.data_adapter.service import digest
from services.x1_consumer.sessions import SessionError

from .geographic import parse, query

FIELDS = frozenset(('market_query', 'observation_id', 'sample_version', 'row_id', 'price_krw',
                    'scenario_id', 'event_version', 'revision'))


def selection(raw):
    if (not isinstance(raw, dict) or set(raw) != FIELDS or
            any(type(raw[key]) is not int or raw[key] < 0 for key in ('revision', 'event_version')) or
            type(raw['price_krw']) is not int or not 1 <= raw['price_krw'] <= 2**53 - 1 or
            any(not isinstance(raw[key], str) or not 1 <= len(raw[key]) <= limit for key, limit in
                (('market_query', 2500), ('row_id', 128), ('scenario_id', 128),
                 ('observation_id', 64), ('sample_version', 64))) or
            not re.fullmatch(r'[a-f0-9]{64}', raw['sample_version'])):
        raise SessionError('market_price_invalid_request')
    return raw


def check_session(envelope, values):
    view = envelope['view']
    if (view['revision'] != values['revision'] or envelope['event_version'] != values['event_version'] or
            view['request']['scenario']['scenario_id'] != values['scenario_id']):
        raise SessionError('market_scenario_changed', 409)


def evaluate(envelope, values, packet):
    check_session(envelope, values)
    analysis = packet['analysis']
    if analysis['sample_version'] != values['sample_version']:
        raise SessionError('market_sample_changed', 409)
    observation = next((row for row in analysis['observations'] if row['id'] == values['observation_id']), None)
    if observation is None:
        raise SessionError('market_observation_changed', 409)
    request = envelope['view']['request']
    targets = [r for r in request['scenario']['price_rows'] or [] if r['row_id'] == values['row_id']]
    if len(targets) != 1:
        raise SessionError('finance_target_row_unverified', 409)
    row, = targets
    products = [p for p in request['plan']['products'] or [] if p['type_id'] == row['type_id']]
    # 다층 유형(#299): 같은 type_id의 가격 행 세대수가 모두 양의 정수이고 합이 product 세대수와
    # 같을 때만 지정한 한 행을 채택한다. 다른 type_id 행은 합에 넣지 않고, 다른 층 행은 바꾸지 않는다.
    floor_units = [r.get('units') for r in request['scenario']['price_rows'] or [] if r.get('type_id') == row['type_id']]
    if (len(products) != 1 or products[0].get('allocation') != 'general_sale'
            or any(type(units) is not int or units <= 0 for units in floor_units)
            or type(products[0].get('units')) is not int or sum(floor_units) != products[0]['units']):
        raise SessionError('finance_target_row_unverified', 409)
    candidate = dict(method='user_assumption_with_market_observation', row_id=row['row_id'],
                     house_type=row['type_id'], target_exclusive_m2=products[0].get('private_m2'),
                     price_krw=values['price_krw'], previous_price_krw=row.get('price_krw'),
                     observation=observation, sample_version=analysis['sample_version'], contract_window=analysis['period'],
                     filters=packet['filters'], context=packet['context'], districts=packet['districts'],
                     sources=packet['sources'], parcel_editions=packet['parcel_editions'])
    token = digest([envelope['session_id'], values, candidate])
    return {'state': 'eligible', 'reasons': [], 'candidate': candidate, 'confirmation_token': token}


def dispatch(handler, session_id, action, body):
    from services.review_ui.atlas_parcels import InventoryUnavailable

    try:
        applying = action == 'apply'
        extra = {'confirmed', 'confirmation_token', 'operation_id'} if applying else set()
        if set(body) != FIELDS | extra or applying and (
                body['confirmed'] is not True or not isinstance(body['confirmation_token'], str) or
                not re.fullmatch(r'[a-f0-9]{64}', body['confirmation_token'])):
            raise SessionError('market_price_invalid_request')
        values = selection({key: body[key] for key in FIELDS})
        store = handler.store()
        envelope = store.get(session_id)
        if not applying:
            check_session(envelope, values)
        # Read the immutable market capture outside the session store's shared lock.
        packet = query(*parse(values['market_query']), include_regional=False)
        if not applying:
            return handler.respond(200, evaluate(store.get(session_id), values, packet))

        def resolve(current, command):
            preview = evaluate(current, values, packet)
            if preview['confirmation_token'] != command['confirmation_token']:
                raise SessionError('market_price_confirmation_changed', 409)
            return {**preview['candidate'], 'operation_id': command['operation_id']}

        return handler.respond(200, store.command(session_id, {
            'operation': 'adopt_market_price', 'operation_id': body['operation_id'],
            'revision': values['revision'], 'selection': values,
            'confirmed': True, 'confirmation_token': body['confirmation_token'],
        }, market_price_resolver=resolve))
    except SessionError as exc:
        return handler.respond(exc.status, {'error': exc.code})
    except InventoryUnavailable:
        return handler.respond(503, {'error': 'market_geographic_unavailable'})
    except ValueError:
        return handler.respond(400, {'error': 'invalid_market_query'})
