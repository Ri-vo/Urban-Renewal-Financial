"""Explicit server-side selection of one D PF observation for an X1 input."""
import re
from datetime import date, timedelta
from urllib.parse import urlsplit

from services.data_adapter.service import digest
from services.x1_consumer.sessions import SessionError
from .atlas_parcels import InventoryUnavailable
from .pf_evidence import OBSERVATIONS
from .pf_validation import assess
from .source_geo_postgres import connection

TARGETS = {'opening_debt', 'loan_limit'}


def lookup(observation_id, *, connect=connection):
    with connect() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        row = db.execute(OBSERVATIONS + ' WHERE o.observation_id=%s', (observation_id,)).fetchone()
        item = row[0] if row else None
        if item is None:
            links = []
        else:
            links = db.execute("""SELECT DISTINCT l.site_key, l.attributes->>'official_project_id'
            FROM catalog.site_identity_links l JOIN catalog.redevelopment_projects p
            ON p.snapshot_id=l.snapshot_id AND l.source_key=p.snapshot_id || ':' || p.source_row::text
            WHERE l.relation_status='reviewed_project_identity'
              AND l.site_key = ANY(%s) ORDER BY 1, 2""",
            ([link['site_id'] for link in item['site_links'] if link['status'] == 'verified'],)).fetchall()
    if item is None:
        raise SessionError('pf_observation_not_found', 404)
    item['official_links'] = [list(link) for link in links]
    return item


def evaluate(envelope, selection, *, loader=lookup):
    if (not isinstance(selection, dict) or set(selection) != {'observation_id', 'target', 'revision', 'event_version', 'carry_forward_confirmed'}
            or not isinstance(selection['observation_id'], str)
            or not re.fullmatch(r'[a-f0-9]{64}', selection['observation_id'])
            or selection['target'] not in TARGETS
            or type(selection['carry_forward_confirmed']) is not bool
            or type(selection['revision']) is not int or type(selection['event_version']) is not int):
        raise SessionError('invalid_pf_selection')
    view = envelope['view']
    if view['revision'] != selection['revision'] or envelope['event_version'] != selection['event_version']:
        raise SessionError('pf_session_changed', 409)
    item = loader(selection['observation_id'])
    row = item['observation']
    finance = view['request']['finance']
    target = selection['target']
    assessment_date = finance['opening_balance_date']
    carry = False
    try:
        carry = (target == 'opening_debt' and selection['carry_forward_confirmed']
                 and date.fromisoformat(row.get('as_of_date', '')) + timedelta(days=1)
                 == date.fromisoformat(assessment_date))
    except (TypeError, ValueError):
        pass
    if carry:
        assessment_date = row['as_of_date']
    assessment = assess(item, purpose=target, as_of=assessment_date, require_site=True)
    reasons = list(assessment['reasons'])
    identity = (view.get('claim_boundary') or {}).get('verified_site_identity') or {}
    official_id = identity.get('official_site_id')
    matching_sites = {link[0] for link in item['official_links'] if link[1] == official_id}
    if not official_id or len(matching_sites) != 1:
        reasons.append('verified_site_binding_required')
    loan = finance['loan']
    if loan.get('facility_id') != item.get('facility_id'):
        reasons.append('facility_binding_mismatch')
    if not row.get('borrower') or loan.get('borrower_id') not in (row.get('borrower'), row.get('borrower_corp_code')):
        reasons.append('borrower_binding_mismatch')
    if type(row.get('value')) is not int or row['value'] < 0 or row['value'] > 2**53 - 1:
        reasons.append('unsupported_finance_value')
    candidate = None
    if not reasons:
        candidate = {'target': target, 'value': row['value'], 'as_of': row['as_of_date'],
                     'source_ref': 'pf:' + item['observation_id'] + ':' + item['snapshot_id'],
                     'observation_id': item['observation_id'], 'rule_version': assessment['rule_version'],
                     'note': '사용자 가정: 전일 잔액과 개시일 사이 변동 없음' if carry else None}
    token = digest([envelope['session_id'], selection, item, candidate]) if candidate else None
    return {'state': 'eligible' if candidate else 'ineligible', 'reasons': reasons,
            'candidate': candidate, 'confirmation_token': token,
            'evidence_status': assessment['evidence_status'], 'model_validity': 'not_assessed'}


def apply_candidate(envelope, command, *, loader=lookup):
    result = evaluate(envelope, command['selection'], loader=loader)
    if result['state'] != 'eligible':
        raise SessionError(result['reasons'][0], 409)
    if command['confirmed'] is not True or command['confirmation_token'] != result['confirmation_token']:
        raise SessionError('pf_confirmation_changed', 409)
    return result['candidate']


def validate_bound(view, *, loader=lookup):
    """Re-read bound evidence before and after a calculation."""
    finance = view.get('request', {}).get('finance')
    if not isinstance(finance, dict):
        return
    loan = finance.get('loan') if isinstance(finance.get('loan'), dict) else {}
    for target, value in (('opening_debt', finance.get('opening_debt')), ('loan_limit', loan.get('limit'))):
        if not isinstance(value, dict) or not str(value.get('source_ref', '')).startswith('pf:'):
            continue
        parts = value['source_ref'].split(':', 2)
        if len(parts) != 3:
            raise SessionError('pf_evidence_changed', 409)
        selection = {'observation_id': parts[1], 'target': target,
                     'revision': view['revision'], 'event_version': 0,
                     'carry_forward_confirmed': value.get('note') == '사용자 가정: 전일 잔액과 개시일 사이 변동 없음'}
        result = evaluate({'session_id': 'calculation', 'event_version': 0, 'view': view}, selection, loader=loader)
        candidate = result['candidate']
        if (not candidate or value.get('status') != 'observed' or value.get('unit') != 'KRW'
                or any(value.get(key) != candidate[key] for key in ('value', 'as_of', 'source_ref', 'note'))):
            raise SessionError('pf_evidence_changed', 409)


def dispatch(handler, session_id, action):
    try:
        handler.check_origin()
        if urlsplit(handler.path).query:
            raise SessionError('invalid_pf_selection')
        body = handler.read_body()
        applying = action == 'apply'
        if not isinstance(body, dict) or set(body) != ({'selection', 'confirmed', 'confirmation_token', 'operation_id'} if applying else {'selection'}):
            raise SessionError('invalid_pf_selection')
        store = handler.store()
        if not applying:
            return handler.respond(200, evaluate(store.get(session_id), body['selection']))
        selection = body['selection']
        if not isinstance(selection, dict) or type(selection.get('revision')) is not int:
            raise SessionError('invalid_pf_selection')
        result = store.command(session_id, {'operation': 'adopt_pf', 'operation_id': body['operation_id'],
            'revision': selection['revision'], 'selection': selection, 'confirmed': body['confirmed'],
            'confirmation_token': body['confirmation_token']}, pf_resolver=apply_candidate)
        return handler.respond(200, result)
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except InventoryUnavailable:
        return handler.respond(503, {'error': 'pf_evidence_database_unavailable'})
    except (KeyError, TypeError, ValueError):
        return handler.respond(400, {'error': 'invalid_pf_selection'})
