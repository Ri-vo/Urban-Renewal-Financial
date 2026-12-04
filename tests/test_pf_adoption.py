from copy import deepcopy
import pytest
from services.data_adapter.service import digest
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


def test_project_condition_uses_exact_catalog_link_and_initializes_unbound_loan():
    item, envelope, selection = fixture()
    view = envelope['view']
    project = dict(site_id='site1', catalog_id='edition:1', evidence_snapshot='packet', catalog_raw_digest='digest')
    view['claim_boundary'] = {'reviewed_project_binding': project}
    view['request']['plan'] = {'site_id': 'site1'}
    view['request']['finance']['loan'].update(facility_id='unknown', borrower_id='unknown')
    item['catalog_links'] = [deepcopy(project)]
    selection['information_cutoff'] = '2026-04-01'
    loader = lambda _: item
    preview = evaluate(envelope, selection, loader=loader)
    assert preview['state'] == 'eligible'
    assert preview['candidate']['loan_binding'] == {'facility_id': 'reviewed:F1', 'borrower_id': 'borrower'}
    assert preview['candidate']['provenance']['project_binding'] == project
    item['catalog_links'][0]['evidence_snapshot'] = 'different-edition'
    assert 'verified_site_binding_required' in evaluate(envelope, selection, loader=loader)['reasons']
    selection['mode'] = 'user_confirmed_reference'
    reference = evaluate(envelope, selection, loader=loader)['candidate']
    assert reference['status'] == 'assumed'
    assert 'loan_binding' not in reference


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


def test_saved_legacy_carry_requires_reconfirmation_without_rewriting_saved_value():
    from services.review_ui.pf_adoption import LEGACY_CARRY_NOTE

    item, envelope, selection = fixture()
    view = envelope['view']
    finance = view['request']['finance']
    finance['opening_balance_date'] = '2026-06-01'
    source_ref = f"pf:{ID}:{item['snapshot_id']}"
    legacy = {'value': item['observation']['value'], 'unit': 'KRW', 'status': 'assumed',
              'as_of': '2026-06-01', 'source_ref': source_ref, 'note': LEGACY_CARRY_NOTE}
    finance['opening_debt'] = deepcopy(legacy)
    loader = lambda _: deepcopy(item)

    with pytest.raises(SessionError, match='pf_evidence_changed'):
        validate_bound(view, loader=loader)
    assert finance['opening_debt'] == legacy

    selection.update(carry_forward_confirmed=True, information_cutoff='2026-04-01')
    preview = evaluate(envelope, selection, loader=loader)
    candidate = apply_candidate(envelope, {'selection': selection, 'confirmed': True,
        'confirmation_token': preview['confirmation_token']}, loader=loader)
    finance['opening_debt']['note'] = candidate['note']
    validate_bound(view, loader=loader)
    assert finance['opening_debt']['value'] == legacy['value']


def test_lookup_uses_existing_d_observation_and_verified_site_links():
    from contextlib import contextmanager
    from services.review_ui.pf_adoption import lookup
    item, _, _ = fixture()
    peers = [{'official_authority': 'incheon'}]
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
            return Query(rows=[('site1', 'official1', 'edition:1', 'packet', digest({}), {},
                                {'official_authority': 'seoul'}, peers)])
    @contextmanager
    def connect(): yield DB()
    assert lookup(ID, connect=connect)['official_links'] == [['site1', 'official1']]
    peers.append({'official_authority': 'Seoul cleanup municipal project registry'})
    assert lookup(ID, connect=connect)['official_links'] == []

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


def test_retained_maturity_preserves_date_semantics_and_reference_mode():
    item, envelope, selection = fixture()
    item['source_id'] = 'pf:r10-b1:20240516001454'
    item['observation'].update(field='maturity_date', value='2028-06-15', unit='date')
    selection.update(target='maturity', mode='user_confirmed_reference', information_cutoff='2026-04-01')
    candidate = evaluate(envelope, selection, loader=lambda _: item)['candidate']
    assert candidate['value'] == '2028-06'
    assert candidate['status'] == 'assumed'
    assert candidate['source_ref'] == 'pf:' + ID + ':' + item['snapshot_id']
    item['observation'].update(field='loan_maturity_month', value='2028-06')
    assert 'field_not_suitable_for_purpose' in evaluate(envelope, selection, loader=lambda _: item)['reasons']
    item['observation'].update(field='maturity_date', value='2028-06-15')
    item['source_id'] = 'pf:r10-a:20240516001454'
    assert 'field_not_suitable_for_purpose' in evaluate(envelope, selection, loader=lambda _: item)['reasons']


def test_verified_field_cannot_cross_an_executed_replacement_or_two_verified_sites():
    item, envelope, selection = fixture()
    item['observation'].update(field='interest_rate', unit='percent', value='4.25')
    selection.update(target='interest_rate', information_cutoff='2026-04-01')
    item['relationships'] = [{'from_facility': 'reviewed:F1', 'to_facility': 'reviewed:F2',
                              'kind': 'executed_observed', 'evidence': {'resolved': True},
                              'event_date': '2026-03-01', 'publication_date': '2026-03-02'}]
    item['site_links'].append({'status': 'verified', 'site_id': 'site2'})
    reasons = evaluate(envelope, selection, loader=lambda _: item)['reasons']
    assert {'verified_site_binding_required', 'facility_replaced_before_calculation'} <= set(reasons)
    selection['mode'] = 'user_confirmed_reference'
    assert evaluate(envelope, selection, loader=lambda _: item)['state'] == 'eligible'


def test_individual_reference_conditions_change_calculation_and_undo():
    from services.x1_consumer.session import binding, calculate
    from services.x1_consumer.test_session import X1Tests
    test = X1Tests(); test.setUp(); session = test.session
    baseline = calculate(session.request, binding(session.request))
    original = deepcopy(session.request)
    item, _, _ = fixture()
    item.update(facility_id=None, site_links=[], official_links=[])
    item['observation'].update(as_of_date='2026-03-31', borrower=None)
    loader = lambda _: deepcopy(item)
    for target, field, value, unit in [
        ('opening_debt', 'outstanding_amount', 10_000_000, 'KRW'),
        ('loan_limit', 'commitment_amount', 100_000_000, 'KRW'),
        ('interest_rate', 'interest_rate', '6.5', 'percent'),
        ('maturity', 'loan_maturity', '2026-12-20', None),
    ]:
        item['observation'].update(field=field, value=value, unit=unit,
            original_value=value, original_unit='KRW' if unit == 'KRW' else None)
        view = session.view()
        envelope = {'session_id':'test', 'event_version':0, 'view':view}
        selection = {'observation_id':ID, 'target':target, 'revision':view['revision'], 'event_version':0,
            'mode':'user_confirmed_reference', 'carry_forward_confirmed':True, 'information_cutoff':'2026-04-01'}
        result = evaluate(envelope, selection, loader=loader)
        assert result['state'] == 'eligible', result['reasons']
        candidate = apply_candidate(envelope, {'selection':selection, 'confirmed':True,
            'confirmation_token':result['confirmation_token']}, loader=loader)
        session.adopt_pf(view['revision'], candidate)
        if target == 'interest_rate':
            assert session.request['finance']['loan']['annual_rate_bps']['value'] == 650
        if target == 'maturity':
            assert session.request['finance']['loan']['maturity'] == '2026-12'
            assert session.request['pf_maturity_adoption']['note'].startswith('PF provenance: ')
    result = calculate(session.request, binding(session.request))
    assert result['status'] == 'calculated'
    assert result['periods'][0]['opening_debt'] == 10_000_000
    assert result['periods'][0]['interest_paid'] != baseline['periods'][0]['interest_paid']
    assert result['periods'][1]['maturity_unpaid'] is True
    session.undo(session.revision)
    assert session.request['finance']['loan']['maturity'] == original['finance']['loan']['maturity']
    assert 'pf_maturity_adoption' not in session.request
    edited = deepcopy(session.request)
    edited['finance']['loan']['annual_rate_bps'] = {'value': 900, 'status':'assumed', 'unit':'bps_per_year',
                                                      'as_of':'2026-11-01', 'note':'manual'}
    session.edit(session.revision, edited)
    assert session.request['finance']['loan']['annual_rate_bps']['value'] == 900


def test_facility_conflicts_and_maturity_metadata_are_guarded():
    item, envelope, selection = fixture()
    selection.update(mode='user_confirmed_reference', information_cutoff='2026-04-01')
    item['observation']['field'] = 'interest_rate'
    item['observation']['value'] = '4.25'
    item['observation']['unit'] = 'percent'
    envelope['view']['request']['finance']['opening_debt'] = {
        'note': 'PF provenance: {"facility_id":"reviewed:other"}'}
    assert 'different_pf_facility' in evaluate(envelope, selection | {'target':'interest_rate'}, loader=lambda _: item)['reasons']
    envelope['view']['request']['finance']['opening_debt'] = None
    item['observation']['value'] = '4.251'
    assert 'unsupported_finance_value' in evaluate(envelope, selection | {'target':'interest_rate'}, loader=lambda _: item)['reasons']


@pytest.mark.parametrize('target,field,value,unit,mode', [
    ('interest_rate','interest_rate','7.25','percent','user_confirmed_reference'),
    ('maturity','loan_maturity','2026-12-31',None,'user_confirmed_reference'),
    ('interest_rate','interest_rate','5.25','percent','project_specific'),
])
def test_rate_and_maturity_revalidate_source_and_reject_changed_evidence(target, field, value, unit, mode):
    from services.x1_consumer.test_session import X1Tests
    test = X1Tests(); test.setUp(); session = test.session
    item, envelope, selection = fixture()
    if mode == 'project_specific':
        session.request['finance']['loan'].update(facility_id='reviewed:F1', borrower_id='borrower')
    envelope['view']['request'] = deepcopy(session.request)
    envelope['view']['revision'] = session.revision
    item['observation'].update(field=field, value=value, unit=unit)
    selection.update(target=target, mode=mode, carry_forward_confirmed=False, information_cutoff='2026-04-01')
    loader = lambda _: deepcopy(item)
    preview = evaluate(envelope, selection, loader=loader)
    assert preview['state'] == 'eligible', preview['reasons']
    candidate = apply_candidate(envelope, {'selection':selection, 'confirmed':True,
        'confirmation_token':preview['confirmation_token']}, loader=loader)
    session.adopt_pf(session.revision, candidate)
    if mode == 'project_specific':
        # Use a view with the same verified binding as the preview.
        view = session.view(); view['claim_boundary'] = envelope['view']['claim_boundary']
        view['request']['finance']['loan']['facility_id'] = 'reviewed:F1'
        view['request']['finance']['loan']['borrower_id'] = 'borrower'
    else:
        view = session.view()
    validate_bound(view, loader=loader)
    item['conflicting'] = True
    with pytest.raises(SessionError, match='pf_evidence_changed'):
        validate_bound(view, loader=loader)


def test_adopted_rate_recalculates_and_compares_with_baseline(monkeypatch):
    from services.x1_consumer.api import build_pipeline
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.comparison import compare
    import services.review_ui.pf_adoption as adoption
    pipeline = build_pipeline(); baseline = pipeline.view()
    item, _, selection = fixture()
    item.update(facility_id=None, site_links=[], official_links=[])
    item['observation'].update(field='interest_rate', value='24', unit='percent', borrower=None)
    loader = lambda _: deepcopy(item)
    monkeypatch.setattr(adoption, 'validate_bound', lambda view: validate_bound(view, loader=loader))
    selection.update(target='interest_rate', mode='user_confirmed_reference', information_cutoff='2026-04-01',
                     revision=baseline['revision'])
    envelope={'session_id':'test','event_version':0,'view':baseline}
    preview=evaluate(envelope, selection, loader=loader)
    candidate=apply_candidate(envelope, {'selection':selection,'confirmed':True,
        'confirmation_token':preview['confirmation_token']}, loader=loader)
    pipeline.adopt_pf(pipeline.revision, candidate)
    mapping=deepcopy(baseline['screening_mapping']); mapping['plan_version']=pipeline.request['plan']['version']
    pipeline.attach_screening(pipeline.revision, baseline['screening_input'], baseline['rule_id'], mapping)
    pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
    comparison=compare(baseline,pipeline.view())
    assert comparison['state']=='comparable'
    assert comparison['metrics']['finance_cost']['delta']==5
    pipeline.undo(pipeline.revision)
    assert pipeline.request['finance']['loan']['annual_rate_bps']==baseline['request']['finance']['loan']['annual_rate_bps']


def test_incomplete_start_date_reports_missing_instead_of_failing():
    item, envelope, selection = fixture()
    envelope['view']['request']['finance']['opening_balance_date'] = None
    selection.update(mode='user_confirmed_reference', target='interest_rate', information_cutoff='2026-04-01')
    item['observation'].update(field='interest_rate', value='5', unit='percent')
    assert 'calculation_date_required' in evaluate(envelope, selection, loader=lambda _: item)['reasons']


def test_rate_is_not_adopted_when_explicit_interest_schedule_ignores_it():
    item, envelope, selection = fixture()
    item['observation'].update(field='interest_rate', value='5', unit='percent')
    envelope['view']['request']['finance']['loan']['interest_mode'] = 'explicit_schedule'
    selection.update(target='interest_rate', mode='user_confirmed_reference', information_cutoff='2026-04-01')
    assert 'interest_rate_not_used_by_current_mode' in evaluate(envelope, selection, loader=lambda _: item)['reasons']


def test_candidate_unvalidated_reference_remains_assumption_and_conflicts_block():
    item, envelope, selection = fixture()
    item['site_links'] = [{'status': 'candidate', 'site_id': 'site1'}]
    item['observation']['verification_status'] = 'parser_auto_unverified'
    item['observation']['parser_version'] = 'other-parser'
    selection.update(mode='user_confirmed_reference', information_cutoff='2026-04-01')
    preview = evaluate(envelope, selection, loader=lambda _: item)
    assert preview['state'] == 'eligible'
    assert preview['evidence_status'] == 'partially_validated'
    assert preview['candidate']['status'] == 'assumed'
    item['conflicting'] = True
    assert 'conflicting_values' in evaluate(envelope, selection, loader=lambda _: item)['reasons']
    item['conflicting'] = False
    selection['mode'] = 'project_specific'
    assert 'site_identity_unresolved' in evaluate(envelope, selection, loader=lambda _: item)['reasons']
