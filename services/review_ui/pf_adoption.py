"""Explicit server-side selection of one D PF observation for an X1 input."""
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from services.data_adapter.service import digest
from services.x1_consumer.sessions import SessionError
from .atlas_parcels import InventoryUnavailable
from .pf_evidence import OBSERVATIONS
from .pf_validation import assess, replaces_facility, exposure_scope
from .source_geo_postgres import connection

TARGETS = {'opening_debt', 'loan_limit', 'interest_rate', 'maturity'}
MODES = ('project_specific', 'user_confirmed_reference')
NOTE_PREFIX = 'PF provenance: '
LEGACY_CARRY_NOTE = '사용자 가정: 전일 잔액과 개시일 사이 변동 없음'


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
    required = {'observation_id', 'target', 'revision', 'event_version', 'carry_forward_confirmed'}
    if (not isinstance(selection, dict) or not required <= selection.keys()
            or selection.keys() - required - {'mode', 'information_cutoff'}
            or selection.get('mode', MODES[0]) not in MODES
            or ('information_cutoff' in selection and not isinstance(selection['information_cutoff'], str))
            or not isinstance(selection['observation_id'], str)
            or not re.fullmatch(r'[a-f0-9]{64}', selection['observation_id'])
            or not isinstance(selection['target'], str) or selection['target'] not in TARGETS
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
    assessment_date = finance.get('opening_balance_date')
    mode = selection.get('mode', MODES[0])
    reference = mode == 'user_confirmed_reference'
    cutoff = selection.get('information_cutoff', min(assessment_date or date.today().isoformat(), date.today().isoformat()))
    carry = selection['carry_forward_confirmed'] and row.get('as_of_date') != assessment_date
    assessment = assess(item, purpose=target, as_of=assessment_date, require_site=not reference,
                        information_cutoff=cutoff, carry_forward=carry, reference=reference)
    reasons = list(assessment['reasons'])
    if not reference:
        identity = (view.get('claim_boundary') or {}).get('verified_site_identity') or {}
        official_id = identity.get('official_site_id')
        matching_sites = {link[0] for link in item['official_links'] if link[1] == official_id}
        if not official_id or len(matching_sites) != 1:
            reasons.append('verified_site_binding_required')
        loan = finance['loan']
        if loan.get('facility_id') != item.get('facility_id'):
            reasons.append('facility_binding_mismatch')
        borrowers = {value for value in (row.get('borrower'), row.get('borrower_corp_code')) if value}
        if borrowers and loan.get('borrower_id') not in borrowers:
            reasons.append('borrower_binding_mismatch')
        if carry and any(replaces_facility(rel, item['facility_id'], assessment_date, cutoff)
                         for rel in item.get('relationships', [])):
            reasons.append('facility_replaced_before_calculation')
    value = row.get('value')
    if target == 'interest_rate' and finance['loan'].get('interest_mode', 'opening_balance_rate') != 'opening_balance_rate':
        reasons.append('interest_rate_not_used_by_current_mode')
    if target == 'interest_rate':
        try:
            rate = Decimal(str(value)) * 100
            if isinstance(value, bool) or not rate.is_finite() or rate < 0 or rate != rate.to_integral_value() or rate > 2**53 - 1:
                raise ValueError
            value = int(rate)
        except (InvalidOperation, ValueError, TypeError):
            reasons.append('unsupported_finance_value')
    elif target == 'maturity':
        try:
            value = date.fromisoformat(value).isoformat()[:7]
        except (ValueError, TypeError):
            reasons.append('unsupported_finance_value')
    elif type(value) is not int or value < 0 or value > 2**53 - 1:
        reasons.append('unsupported_finance_value')
    # Conditions from identified, different facilities cannot silently become one loan.
    for existing_target, existing in (('opening_debt', finance.get('opening_debt')), ('loan_limit', finance['loan'].get('limit')),
                     ('interest_rate', finance['loan'].get('annual_rate_bps')), ('maturity', view['request'].get('pf_maturity_adoption'))):
        if existing_target == target:
            continue
        if not isinstance(existing, dict):
            continue
        note = existing.get('note')
        try:
            previous = json.loads(note[len(NOTE_PREFIX):]) if isinstance(note, str) and note.startswith(NOTE_PREFIX) else {}
        except (ValueError, TypeError):
            previous = {}
        prior_facility = previous.get('facility_id')
        if item.get('facility_id') and prior_facility and item['facility_id'] != prior_facility:
            reasons.append('different_pf_facility')
            break
    candidate = None
    if not reasons:
        provenance = {
            'mode': mode, 'facility_id': item.get('facility_id'), 'source_url': item['metadata']['source_url'],
            'source_location': row['source_location'], 'observation_date': row['as_of_date'],
            'publication_date': item['metadata']['publication_date'], 'calculation_date': assessment_date,
            'information_cutoff': cutoff, 'carry_forward_confirmed': carry,
            'evidence_status': assessment['evidence_status'], 'rule_version': assessment['rule_version'],
            'parser_version': row.get('parser_version'), 'source_verification_status': row.get('verification_status'),
        }
        candidate = {'target': target, 'value': value,
                     'as_of': assessment_date if carry or reference else row['as_of_date'],
                     'status': 'assumed' if carry or reference else 'observed',
                     'source_ref': 'pf:' + item['observation_id'] + ':' + item['snapshot_id'],
                     'observation_id': item['observation_id'], 'rule_version': assessment['rule_version'],
                     'provenance': provenance, 'exposure_scope': exposure_scope(item)}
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
    candidate = result['candidate']
    candidate['provenance']['user_confirmed'] = True
    candidate['note'] = provenance_note(candidate['provenance'])
    return candidate


def provenance_note(provenance):
    # DEV1 evidence already supports an immutable source reference and a text note.
    # Keep both within that contract without changing the arithmetic input schema.
    return NOTE_PREFIX + json.dumps(provenance, ensure_ascii=False, sort_keys=True)


def is_reference(value):
    note = value.get('note')
    if value.get('status') != 'assumed' or not isinstance(note, str) or not note.startswith(NOTE_PREFIX):
        return False
    try:
        return json.loads(note[len(NOTE_PREFIX):]).get('mode') == 'user_confirmed_reference'
    except (ValueError, AttributeError):
        return False


def validate_bound(view, *, loader=lookup):
    """Re-read bound evidence before and after a calculation."""
    finance = view.get('request', {}).get('finance')
    if not isinstance(finance, dict):
        return
    loan = finance.get('loan') if isinstance(finance.get('loan'), dict) else {}
    maturity = view.get('request', {}).get('pf_maturity_adoption')
    for target, value in (('opening_debt', finance.get('opening_debt')), ('loan_limit', loan.get('limit')),
                          ('interest_rate', loan.get('annual_rate_bps')), ('maturity', maturity)):
        if not isinstance(value, dict) or not str(value.get('source_ref', '')).startswith('pf:'):
            continue
        parts = value['source_ref'].split(':', 2)
        if len(parts) != 3:
            raise SessionError('pf_evidence_changed', 409)
        note = value.get('note')
        modern = isinstance(note, str) and note.startswith(NOTE_PREFIX)
        try:
            saved = json.loads(note[len(NOTE_PREFIX):]) if modern else {}
            selection = {'observation_id': parts[1], 'target': target,
                         'revision': view['revision'], 'event_version': 0,
                         'carry_forward_confirmed': saved.get('carry_forward_confirmed', note == LEGACY_CARRY_NOTE)}
            if modern:
                selection.update(mode=saved['mode'], information_cutoff=saved['information_cutoff'])
        except (ValueError, KeyError, AttributeError):
            raise SessionError('pf_evidence_changed', 409) from None
        result = evaluate({'session_id': 'calculation', 'event_version': 0, 'view': view}, selection, loader=loader)
        candidate = result['candidate']
        expected_unit = 'bps_per_year' if target == 'interest_rate' else ('month' if target == 'maturity' else 'KRW')
        if not candidate or value.get('unit') != expected_unit or (target == 'maturity' and loan.get('maturity') != value.get('value')):
            raise SessionError('pf_evidence_changed', 409)
        expected = {key: candidate[key] for key in ('value', 'as_of', 'source_ref', 'status')}
        if modern:
            current_provenance = {**candidate['provenance'], 'user_confirmed': True}
            if 'facility_id' not in saved:
                current_provenance.pop('facility_id', None)
            expected['note'] = provenance_note(current_provenance)
        elif candidate['status'] == 'observed':
            expected['note'] = None
        else:
            raise SessionError('pf_evidence_changed', 409)
        if any(value.get(key) != expected_value for key, expected_value in expected.items()):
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
