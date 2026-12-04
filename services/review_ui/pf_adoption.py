"""Explicit server-side selection of one D PF observation for an X1 input."""
from services.source_geo.site_identity import pf_official_links, project_identifiers_conflict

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
            links = pf_official_links(db, [link['site_id'] for link in item['site_links'] if link['status'] == 'verified'])
            from .atlas_catalog import lookup as catalog_lookup
            from .r8_membership import retained_registry_identity
            from .source_geo_postgres import _read_project
            eligible = []
            for link in links:
                catalog_id = link[2]
                registry = retained_registry_identity(catalog_id)
                if registry is None:
                    eligible.append(link)
                    continue
                edition, _, ordinal = catalog_id.rpartition(':')
                catalog, project = _read_project(db, catalog_id, edition, int(ordinal))
                if (project and not project.get('identity_conflict') and not (
                        catalog_lookup(catalog_id) == catalog
                        and project_identifiers_conflict(project['binding'], registry))):
                    eligible.append(link)
            links = eligible
    if item is None:
        raise SessionError('pf_observation_not_found', 404)
    item['official_links'] = [list(pair) for pair in sorted({(site, official) for site, official, *_ in links if official})]
    item['catalog_links'] = [
        dict(site_id=site, catalog_id=catalog, evidence_snapshot=snapshot, catalog_raw_digest=raw_digest)
        for site, _, catalog, snapshot, raw_digest in links
    ]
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
    loan_binding = project = None
    if not reference:
        claims = view.get('claim_boundary') or {}
        project = claims.get('reviewed_project_binding')
        verified_sites = {link['site_id'] for link in item['site_links'] if link['status'] == 'verified'}
        if project:
            bound = (project in item.get('catalog_links', [])
                     and verified_sites == {project['site_id']}
                     and view['request']['plan']['site_id'] == project['site_id'])
        else:
            # Already saved verified B1 adoptions retain their original binding.
            official = (claims.get('verified_site_identity') or {}).get('official_site_id')
            matching = {site for site, identifier in item.get('official_links', []) if identifier == official}
            bound = bool(official and len(matching) == 1 and matching == verified_sites)
        if not bound or (claims.get('axes') or {}).get('official_identity', {}).get('reason') == 'project_identity_conflict':
            reasons.append('verified_site_binding_required')
        loan = finance['loan']
        facility = item.get('facility_id')
        borrowers = {value for value in (row.get('borrower'), row.get('borrower_corp_code')) if value}
        can_bind = project and bound and facility and borrowers
        if loan.get('facility_id') != facility and not (can_bind and loan.get('facility_id') == 'unknown'):
            reasons.append('facility_binding_mismatch')
        if borrowers and loan.get('borrower_id') not in borrowers and not (can_bind and loan.get('borrower_id') == 'unknown'):
            reasons.append('borrower_binding_mismatch')
        if can_bind:
            loan_binding = dict(facility_id=facility, borrower_id=loan['borrower_id'] if loan['borrower_id'] in borrowers
                                else row.get('borrower_corp_code') or row['borrower'])
        if any(replaces_facility(rel, item['facility_id'], assessment_date, cutoff)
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
        if project:
            provenance['project_binding'] = project
        candidate = {'target': target, 'value': value,
                     'as_of': assessment_date if carry or reference else row['as_of_date'],
                     'status': 'assumed' if carry or reference else 'observed',
                     'source_ref': 'pf:' + item['observation_id'] + ':' + item['snapshot_id'],
                     'observation_id': item['observation_id'], 'rule_version': assessment['rule_version'],
                     'provenance': provenance, 'exposure_scope': exposure_scope(item)}
        if loan_binding:
            candidate['loan_binding'] = loan_binding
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


def bound_values(view):
    """(대상, 값) 목록 중 `pf:` 근거가 붙은 것만. validate_bound와 저장본 복원(#317)이 같이 쓴다."""
    finance = view.get('request', {}).get('finance')
    if not isinstance(finance, dict):
        return []
    loan = finance.get('loan') if isinstance(finance.get('loan'), dict) else {}
    maturity = view.get('request', {}).get('pf_maturity_adoption')
    return [(target, value) for target, value in (
        ('opening_debt', finance.get('opening_debt')), ('loan_limit', loan.get('limit')),
        ('interest_rate', loan.get('annual_rate_bps')), ('maturity', maturity))
        if isinstance(value, dict) and str(value.get('source_ref', '')).startswith('pf:')]


def validate_bound_target(view, target, value, *, loader=lookup):
    """Re-read one bound PF value; raises like validate_bound when it no longer matches."""
    loan = view['request']['finance'].get('loan')
    loan = loan if isinstance(loan, dict) else {}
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


def validate_bound(view, *, loader=lookup):
    """Re-read bound evidence before and after a calculation."""
    for target, value in bound_values(view):
        validate_bound_target(view, target, value, loader=loader)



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
            'confirmation_token': body['confirmation_token']}, pf_resolver=apply_candidate,
            wait_for=handler.wait_for_operation)
        return handler.respond(200, result)
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except InventoryUnavailable:
        return handler.respond(503, {'error': 'pf_evidence_database_unavailable'})
    except (KeyError, TypeError, ValueError):
        return handler.respond(400, {'error': 'invalid_pf_selection'})
