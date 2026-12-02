from copy import deepcopy
import pytest
from services.review_ui.pf_adoption import evaluate, apply_candidate, validate_bound
from services.x1_consumer.sessions import SessionError

ID = 'a' * 64


def fixture():
    item = {'observation_id': ID, 'snapshot_id': 'pf:r10:receipt:sha', 'facility_id': 'reviewed:F1',
            'metadata': {'source_url': 'https://example.test/report', 'publication_date': '2026-04-01'},
            'site_links': [{'status': 'verified', 'site_id': 'site1'}], 'official_links': [['site1', 'official1']],
            'observation': {'field': 'outstanding_amount', 'value': 40000000000, 'unit': 'KRW',
                'original_value': 40000, 'original_unit': '백만원', 'source_location': 'report#L1',
                'as_of_date': '2026-03-31', 'verification_status': 'matched_expected',
                'evidence_status': 'observed', 'borrower': 'borrower'}}
    view = {'revision': 1, 'claim_boundary': {'verified_site_identity': {'official_site_id': 'official1'}},
            'request': {'finance': {'opening_balance_date': '2026-03-31', 'opening_debt': None,
                'loan': {'facility_id': 'reviewed:F1', 'borrower_id': 'borrower', 'limit': None}}}}
    envelope = {'session_id': 'session', 'event_version': 0, 'view': view}
    selection = {'observation_id': ID, 'target': 'opening_debt', 'revision': 1, 'event_version': 0, 'carry_forward_confirmed': False}
    return item, envelope, selection


def test_preview_apply_and_revalidation():
    item, envelope, selection = fixture()
    loader = lambda _: deepcopy(item)
    selection['information_cutoff'] = '2026-04-01'
    preview = evaluate(envelope, selection, loader=loader)
    assert preview['state'] == 'eligible'
    command = {'selection': selection, 'confirmed': True, 'confirmation_token': preview['confirmation_token']}
    candidate = apply_candidate(envelope, command, loader=loader)
    envelope['view']['request']['finance']['opening_debt'] = {
        'value': candidate['value'], 'as_of': candidate['as_of'], 'source_ref': candidate['source_ref'],
        'unit': 'KRW', 'status': 'observed', 'note': candidate['note']}
    validate_bound(envelope['view'], loader=loader)
    item['conflicting'] = True
    with pytest.raises(SessionError, match='pf_evidence_changed'):
        validate_bound(envelope['view'], loader=loader)
    with pytest.raises(SessionError):
        apply_candidate(envelope, command, loader=loader)


def test_scope_semantics_and_parser_are_independent():
    item, envelope, selection = fixture()
    item['observation']['field'] = 'guarantee_limit'
    assert 'field_not_suitable_for_purpose' in evaluate(envelope, selection, loader=lambda _: item)['reasons']
    item['observation']['field'] = 'outstanding_amount'
    item['observation']['verification_status'] = 'parser_auto_unverified'
    assert 'independent_validation_unavailable' in evaluate(envelope, selection, loader=lambda _: item)['reasons']
    item['observation']['verification_status'] = 'matched_expected'
    item['official_links'] = []
    assert 'verified_site_binding_required' in evaluate(envelope, selection, loader=lambda _: item)['reasons']
    assert evaluate(envelope, selection, loader=lambda _: item)['evidence_status'] == 'validated'


def test_session_only_server_command_can_introduce_or_alter_pf_source():
    from services.x1_consumer.test_session import X1Tests
    test = X1Tests()
    test.setUp()
    session = test.session
    candidate = {'target': 'opening_debt', 'value': 12, 'as_of': '2026-11-01',
                 'source_ref': 'pf:' + ID + ':snapshot'}
    attempted = deepcopy(session.request)
    attempted['finance']['opening_debt'] = {'value': 12, 'status': 'observed', 'unit': 'KRW',
                                            'as_of': '2026-11-01', 'source_ref': candidate['source_ref']}
    with pytest.raises(ValueError, match='invalid_pf_adoption_edit'):
        session.edit(1, attempted)
    session.adopt_pf(1, candidate)
    edited = deepcopy(session.request)
    edited['finance']['opening_debt']['value'] = 13
    with pytest.raises(ValueError, match='invalid_pf_adoption_edit'):
        session.edit(2, edited)
    assumption = deepcopy(session.request)
    assumption['finance']['opening_debt'] = {'value': 13, 'status': 'assumed', 'unit': 'KRW',
                                              'as_of': '2026-11-01', 'note': 'explicit scenario assumption'}
    session.edit(2, assumption)
    assert session.request['finance']['opening_debt']['status'] == 'assumed'


def test_historical_value_requires_explicit_carry_assumption():
    item, envelope, selection = fixture()
    envelope['view']['request']['finance']['opening_balance_date'] = '2026-06-01'
    assert 'calculation_date_mismatch' in evaluate(envelope, selection, loader=lambda _: item)['reasons']
    selection['carry_forward_confirmed'] = True
    result = evaluate(envelope, selection, loader=lambda _: item)
    assert result['state'] == 'eligible'
    candidate = result['candidate']
    assert candidate['status'] == 'assumed'
    assert candidate['provenance']['observation_date'] == '2026-03-31'
    assert candidate['as_of'] == '2026-06-01'
    selection['information_cutoff'] = '2026-03-31'
    assert 'publication_after_information_cutoff' in evaluate(envelope, selection, loader=lambda _: item)['reasons']


def test_management_never_exposes_saved_result_when_pf_validation_fails(monkeypatch):
    from services.management.finance_comparison import saved_results
    import services.review_ui.pf_adoption as adoption
    def changed(_):
        raise SessionError('pf_evidence_changed', 409)
    monkeypatch.setattr(adoption, 'validate_bound', changed)
    project = {'registration_decision': None}
    result, calculation = saved_results(project, {'finance_input': {'finance': {}}}, lambda x: str(x), current=True)
    assert result['status'] == 'stale'
    assert result['reason'] == 'pf_evidence_changed_or_unavailable'
    assert calculation is None


def test_lookup_uses_existing_d_observation_and_verified_site_links():
    from contextlib import contextmanager
    from services.review_ui.pf_adoption import lookup
    item, _, _ = fixture()
    class Query:
        def __init__(self, row=None, rows=None): self.row, self.rows = row, rows
        def fetchone(self): return self.row
        def fetchall(self): return self.rows
    class DB:
        def execute(self, sql, args=None):
            if 'SET TRANSACTION' in sql: return Query()
            if 'FROM pf.observations o JOIN' in sql:
                assert args == (ID,)
                return Query(row=(deepcopy(item),))
            assert 'reviewed_project_identity' in sql
            return Query(rows=[('site1', 'official1')])
    @contextmanager
    def connect(): yield DB()
    assert lookup(ID, connect=connect)['official_links'] == [['site1', 'official1']]

def test_unlinked_parser_reference_runs_as_assumption_and_keeps_provenance():
    from services.x1_consumer.session import binding, calculate
    from services.x1_consumer.test_session import X1Tests

    test = X1Tests()
    test.setUp()
    item, envelope, selection = fixture()
    envelope['view']['request'] = deepcopy(test.session.request)
    envelope['view']['claim_boundary'] = {}
    item.update(facility_id=None, site_links=[], official_links=[])
    item['observation'].update(borrower=None, value=11, original_value=11, original_unit='KRW',
                               verification_status='parser_auto_unverified',
                               parser_version='r10-a-parse-3+production.1')
    selection.update(mode='user_confirmed_reference', carry_forward_confirmed=True)
    loader = lambda _: item
    preview = evaluate(envelope, selection, loader=loader)
    assert preview['state'] == 'eligible'
    assert preview['evidence_status'] == 'partially_validated'
    candidate = apply_candidate(envelope, {'selection': selection, 'confirmed': True,
                                'confirmation_token': preview['confirmation_token']}, loader=loader)
    test.session.adopt_pf(1, candidate)
    validate_bound(test.session.view(), loader=loader)
    request = test.session.request
    result = calculate(request, binding(request))
    assert result['status'] == 'calculated'
    assert result['periods'][0]['opening_debt'] == 11
    assert request['finance']['opening_debt']['status'] == 'assumed'
    assert candidate['provenance']['user_confirmed'] is True
    assert candidate['provenance']['source_url'] == item['metadata']['source_url']
    replacement = deepcopy(request)
    replacement['finance']['loan']['borrower_id'] = 'another-scenario-borrower'
    test.session.edit(2, replacement)
    validate_bound(test.session.view(), loader=loader)


def test_refinancing_and_duplicate_scope_preserve_individual_reference():
    from services.review_ui.pf_validation import assess

    item, envelope, selection = fixture()
    envelope['view']['request']['finance']['opening_balance_date'] = '2026-06-01'
    selection['carry_forward_confirmed'] = True
    relation = {'from_facility': 'reviewed:F1', 'to_facility': 'reviewed:F2',
                'kind': 'planned_observed', 'evidence': {'resolved': True},
                'event_date': '2026-04-11', 'publication_date': '2026-04-12'}
    item['relationships'] = [relation]
    assert evaluate(envelope, selection, loader=lambda _: item)['state'] == 'eligible'
    relation['kind'] = 'executed_observed'
    assert 'facility_replaced_before_calculation' in evaluate(envelope, selection, loader=lambda _: item)['reasons']
    selection['mode'] = 'user_confirmed_reference'
    assert evaluate(envelope, selection, loader=lambda _: item)['state'] == 'eligible'
    security = deepcopy(item)
    security['observation']['field'] = 'outstanding_security'
    assert 'field_not_suitable_for_purpose' in evaluate(envelope, selection, loader=lambda _: security)['reasons']
    debt_scope = assess(item)['exposure_scope']
    security_scope = assess(security)['exposure_scope']
    assert debt_scope['reviewed_exposure_id'] == security_scope['reviewed_exposure_id'] == 'reviewed:F1'
    assert not debt_scope['aggregation_allowed']
    assert not security_scope['aggregation_allowed']
