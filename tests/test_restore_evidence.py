"""#317 저장본 복원: PF·시장 근거를 서버가 대상별로 다시 확인한다."""
from copy import deepcopy

import pytest

from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.pf_adoption import apply_candidate, evaluate, validate_bound
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.pipeline import verify_saved_evidence
from services.x1_consumer.session import RESTORE_UNVERIFIED_NOTE
from services.x1_consumer.sessions import SessionError, SessionStore
from tests.test_pf_adoption import fixture


def adopted(target='interest_rate', field='interest_rate', value='24', unit='percent'):
    """참고 모드 PF 채택이 들어간 세션의 request와 그 관측을 읽는 loader."""
    pipeline = build_pipeline()
    item, _, selection = fixture()
    item.update(facility_id=None, site_links=[], official_links=[])
    item['observation'].update(field=field, value=value, unit=unit, borrower=None)
    loader = lambda _: deepcopy(item)
    selection.update(target=target, mode='user_confirmed_reference', information_cutoff='2026-04-01',
                     revision=pipeline.revision)
    envelope = {'session_id': 'origin', 'event_version': 0, 'view': pipeline.view()}
    preview = evaluate(envelope, selection, loader=loader)
    assert preview['state'] == 'eligible', preview['reasons']
    pipeline.adopt_pf(pipeline.revision, apply_candidate(envelope, {
        'selection': selection, 'confirmed': True, 'confirmation_token': preview['confirmation_token']}, loader=loader))
    return deepcopy(pipeline.request), item, loader


def restore(saved, loader):
    fresh = build_pipeline()
    fresh.restore(fresh.revision, saved, verify=lambda view: verify_saved_evidence(view, pf_loader=loader))
    return fresh


def test_ordinary_edit_cannot_carry_saved_pf_evidence_into_a_new_session():
    # 재현: 기존 복원 경로(새 세션 + edit)는 PF 근거가 있던 저장본 전체를 거절했다.
    saved, _, _ = adopted()
    fresh = build_pipeline()
    with pytest.raises(ValueError, match='invalid_pf_adoption_edit'):
        fresh.edit(fresh.revision, saved)


def test_restore_keeps_reverified_pf_evidence_and_passes_calculation_check():
    saved, _, loader = adopted()
    session = restore(saved, loader)
    rate = session.request['finance']['loan']['annual_rate_bps']
    assert rate == saved['finance']['loan']['annual_rate_bps'] and rate['source_ref'].startswith('pf:')
    assert session.view()['restore_verification'] == {'revision': session.revision, 'items': [
        {'kind': 'pf', 'target': 'interest_rate', 'row_id': None, 'state': 'verified', 'reason': None}]}
    validate_bound(session.view(), loader=loader)


@pytest.mark.parametrize('change,reason', [
    (lambda saved, item: saved['finance']['loan']['annual_rate_bps'].update(value=2500), 'pf_evidence_changed'),
    (lambda saved, item: item.update(conflicting=True), 'pf_evidence_changed'),
])
def test_forged_or_changed_pf_evidence_is_kept_as_unverified_assumption(change, reason):
    saved, item, loader = adopted()
    change(saved, item)
    session = restore(saved, loader)
    rate = session.request['finance']['loan']['annual_rate_bps']
    assert 'source_ref' not in rate and rate['status'] == 'assumed' and rate['note'] == RESTORE_UNVERIFIED_NOTE
    assert rate['value'] == saved['finance']['loan']['annual_rate_bps']['value']
    item_state, = session.view()['restore_verification']['items']
    assert (item_state['state'], item_state['reason']) == ('unverified', reason)
    validate_bound(session.view(), loader=loader)  # 남은 근거가 없어 계산 전 재검증을 막지 않는다.


def test_unavailable_pf_store_and_failed_maturity_keep_values_without_evidence():
    saved, _, _ = adopted('maturity', 'loan_maturity', '2026-12-31', None)
    assert saved['pf_maturity_adoption']['source_ref'].startswith('pf:')

    def unavailable(_):
        raise InventoryUnavailable('source_geo_unconfigured')
    session = restore(saved, unavailable)
    assert 'pf_maturity_adoption' not in session.request
    assert session.request['finance']['loan']['maturity'] == saved['finance']['loan']['maturity']
    assert session.view()['restore_verification']['items'][0]['reason'] == 'pf_evidence_database_unavailable'


def test_restore_command_through_store_without_pf_database_reports_unverified():
    saved, _, _ = adopted()
    store = SessionStore(build_pipeline)
    created = store.create(build=build_pipeline)
    sid, view = created['session_id'], created['view']
    reply = store.command(sid, {'operation': 'restore', 'operation_id': 'restore-1',
                                'revision': view['revision'], 'request': saved})
    assert reply['view']['revision'] == view['revision'] + 1
    item, = reply['view']['restore_verification']['items']
    assert item == {'kind': 'pf', 'target': 'interest_rate', 'row_id': None, 'state': 'unverified',
                    'reason': 'pf_evidence_database_unavailable'}
    assert 'source_ref' not in reply['view']['request']['finance']['loan']['annual_rate_bps']
    with pytest.raises(SessionError, match='restore_requires_new_session'):
        store.command(sid, {'operation': 'restore', 'operation_id': 'restore-2',
                            'revision': reply['view']['revision'], 'request': saved})


def test_geographic_market_assumption_cannot_be_reverified_and_is_retired():
    saved = deepcopy(build_pipeline().request)
    row = saved['scenario']['price_rows'][0]
    record = dict(method='user_assumption_with_market_observation', row_id=row['row_id'], price_krw=row['price_krw'])
    saved.update(p32_price_adoptions={row['row_id']: record}, p32_price_adoption=record)
    saved['budget']['base_evidence']['general_sale'].update(source_ref='user-market-assumption')
    session = restore(saved, None)
    assert 'p32_price_adoptions' not in session.request and 'p32_price_adoption' not in session.request
    assert session.request['budget']['base_evidence']['general_sale']['source_ref'] == 'user-input-general-sale'
    assert session.request['scenario']['price_rows'][0]['price_krw'] == row['price_krw']
    assert session.view()['restore_verification']['items'] == [
        {'kind': 'market_price', 'target': 'price_row', 'row_id': row['row_id'], 'state': 'unverified',
         'reason': 'market_observation_reverification_unsupported'}]


def test_restored_view_matches_x1_schema():
    import json
    from pathlib import Path
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource
    from services.x1_consumer.api import decimal_json
    root = Path(__file__).resolve().parents[1]
    load = lambda path: json.loads((root / path).read_text(encoding='utf-8'))
    registry = Registry()
    for path in ('services/data_adapter/schema.json', 'services/screening_adapter/schema.json'):
        schema = load(path)
        registry = registry.with_resource(schema['$id'], Resource.from_contents(schema))
    saved, _, loader = adopted()
    view = json.loads(json.dumps(restore(saved, loader).view(), default=decimal_json))
    Draft202012Validator(load('services/x1_consumer/schema.json'), registry=registry).validate(view)


def test_mixed_pf_targets_keep_only_verified_evidence_and_still_calculate():
    pipeline = build_pipeline()
    items = {}
    for observation_id, target, field, value, unit in (('a' * 64, 'interest_rate', 'interest_rate', '24', 'percent'),
                                                       ('b' * 64, 'maturity', 'loan_maturity', '2026-12-31', None)):
        item, _, selection = fixture()
        item.update(observation_id=observation_id, facility_id=None, site_links=[], official_links=[])
        item['observation'].update(field=field, value=value, unit=unit, borrower=None)
        items[observation_id] = item
        loader = lambda key: deepcopy(items[key])
        selection.update(observation_id=observation_id, target=target, mode='user_confirmed_reference',
                         information_cutoff='2026-04-01', revision=pipeline.revision)
        envelope = {'session_id': 'origin', 'event_version': 0, 'view': pipeline.view()}
        preview = evaluate(envelope, selection, loader=loader)
        pipeline.adopt_pf(pipeline.revision, apply_candidate(envelope, {
            'selection': selection, 'confirmed': True, 'confirmation_token': preview['confirmation_token']}, loader=loader))
    saved = deepcopy(pipeline.request)
    saved['finance']['loan']['annual_rate_bps']['value'] = 2500
    session = restore(saved, loader)
    states = {item['target']: item['state'] for item in session.view()['restore_verification']['items']}
    assert states == {'interest_rate': 'unverified', 'maturity': 'verified'}
    assert session.request['pf_maturity_adoption'] == saved['pf_maturity_adoption']
    validate_bound(session.view(), loader=loader)


def test_restored_pf_baseline_calculates_and_compares(monkeypatch):
    # #317: PF 채택이 든 기준안을 비교용 새 세션에 복원해도 계산 전 재검증과 비교를 통과한다.
    import services.review_ui.pf_adoption as adoption
    from services.x1_consumer.comparison import compare
    from services.x1_consumer.pipeline import Pipeline
    saved, _, loader = adopted()
    monkeypatch.setattr(adoption, 'validate_bound', lambda view: validate_bound(view, loader=loader))
    alternative = build_pipeline()
    baseline = restore(saved, loader)
    assert baseline.view()['restore_verification']['items'][0]['state'] == 'verified'
    template = alternative.view()
    mapping = deepcopy(template['screening_mapping'])
    mapping['plan_version'] = baseline.request['plan']['version']
    baseline.attach_screening(baseline.revision, template['screening_input'], template['rule_id'], mapping)
    assert baseline.accept(Pipeline.execute(baseline.begin(), baseline.screening_service))
    result = compare(baseline.view(), alternative.view())
    assert result['state'] == 'comparable', result
