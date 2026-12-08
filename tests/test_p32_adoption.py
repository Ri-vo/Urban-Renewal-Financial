"""Synthetic P32-FS Finance acceptance tests through the Review HTTP handler."""
from copy import deepcopy
from http.client import HTTPResponse
from io import BytesIO
import json
from types import SimpleNamespace

import pytest

from services.market_intelligence.analysis import OBS_FIELDS, evidence_version, market_analysis, parse_filters
from services.market_intelligence.snapshot import write_snapshot
from services.x1_consumer.claims import IDENTITY_VALUES
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionStore
from tests.atlas_parcel_fixture import InProcessHandler, ResponseSocket
from tests.site_identity_fixture import synthetic_catalog


class AdoptionHandler(InProcessHandler):
    def setup(self):
        super().setup()
        self.connection = SimpleNamespace(settimeout=lambda seconds: None)


def post(server, path, value):
    payload = json.dumps(value).encode()
    raw = (f'POST {path} HTTP/1.0\r\nContent-Type: application/json\r\n'
           f'Content-Length: {len(payload)}\r\n\r\n').encode() + payload
    out = BytesIO()
    AdoptionHandler((BytesIO(raw), out), ('127.0.0.1', 0), server)
    out.seek(0)
    response = HTTPResponse(ResponseSocket(out))
    response.begin()
    return response.status, json.loads(response.read())


def approved_fixture():
    template = build_pipeline(calculate=False)
    source = synthetic_catalog()
    source['records'] = source['records'][:1]
    row = source['records'][0]
    mapping = dict(template.mapping, site_id=row['site_id'], site_version=row['version'],
                   snapshot_id=source['snapshot_id'])
    pipeline = Pipeline(source, template.request, mapping, template.screening_service)
    screening_mapping = dict(template.screening_mapping, source_site_id=row['site_id'],
                             source_site_version=row['version'], source_snapshot=source['snapshot_id'])
    pipeline.attach_screening(pipeline.revision, template.screening_input, template.rule_id, screening_mapping)
    assert pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
    return pipeline, row['verified_site_identity']


@pytest.fixture
def contract(monkeypatch, tmp_path):
    pipeline, identity = approved_fixture()
    store = SessionStore(build_pipeline)
    envelope = store.create(build=lambda: pipeline)
    server = SimpleNamespace(server_port=18767, sessions=store)
    entry = {
        'site': {'official_ref': ['synthetic', identity['official_site_id']]},
        'verified_product_identity': {key: identity[key] for key in IDENTITY_VALUES},
        'indicators': {'resale_market': {'exploratory_housing_prices': {'models': {
            'fixture_060': {'target_exclusive_m2': '60', 'krw_per_target_unit': 1200},
        }}}},
        'finance': {'status': 'evidence_only', 'automatic_application': False},
        '_observations': {
            'fields': list(OBS_FIELDS), 'district': '11530', 'has_anchor': True,
            'districts_by_radius': {str(radius): ['11530'] for radius in (500, 1000, 1500)},
            'contract_end': '2026-10-31',
            'district_months': {'11530': ['202511', '202512', *[f'2026{m:02d}' for m in range(1, 11)]]},
            'complex_names': {},
            'rows': [['2026-10-10', '11530', '60', price, 2020, complex_id, complex_id, 400]
                     for complex_id, price in (('a', '10.2'), ('b', '20.0'), ('c', '35.5'))],
        },
    }
    version = evidence_version(entry)
    analysis = market_analysis(entry, parse_filters({}), version)
    entry['_approved_adoption'] = {
        'state': 'approved', 'house_type': 'fixture_060', 'exclusive_m2': '60.0000',
        'method': 'transaction_weighted_target_median', 'price_krw': 1200,
        'sample_version': analysis['sample_version'], 'approval_ref': 'synthetic-approval-for-test-only',
        'finance_type_id': 'S60', 'finance_row_id': 'synthetic-S60',
    }
    snapshot = tmp_path / 'market.json'
    monkeypatch.setenv('P32_MARKET_SNAPSHOT', str(snapshot))

    def publish():
        write_snapshot(snapshot, {'schema_version': 1, 'sites': {'sample': entry}})

    publish()
    body = {
        'site': 'sample', 'scenario_id': pipeline.request['scenario']['scenario_id'],
        'revision': pipeline.revision, 'event_version': envelope['event_version'],
        'evidence_version': version, 'sample_version': analysis['sample_version'],
        'house_type': 'fixture_060', 'exclusive_m2': '60', 'filters': {},
    }
    path = f"/api/x1/sessions/{envelope['session_id']}"
    return SimpleNamespace(store=store, envelope=envelope, server=server, entry=entry, snapshot=snapshot,
                           post=lambda suffix, value: post(server, path + suffix, value), body=body, publish=publish)


def test_p32_confirmed_adoption_replays_undo_and_invalidates_run_p33_and_p35(contract):
    c = contract
    sid = c.envelope['session_id']
    before = c.store.get(sid)
    baseline = c.store.risk_baseline(sid)
    status, preview = c.post('/market-price/preview', c.body)
    assert status == 200 and preview['state'] == 'eligible'
    assert preview['candidate']['price_krw'] == 1200
    # Dismissing a read-only preview creates no command and changes no inputs.
    assert c.store.get(sid) == before
    confirm = dict(c.body, operation_id='p32-test', confirmed=True,
                   confirmation_token=preview['confirmation_token'])
    assert c.post('/market-price/apply', dict(confirm, confirmed=False)) == (
        409, {'error': 'market_price_confirmation_required'})
    status, result = c.post('/market-price/apply', confirm)
    assert status == 200, result
    view = result['view']
    original = before['view']['request']
    changed = view['request']
    assert changed['plan'] == original['plan']
    assert changed['budget'] == original['budget'] and changed['finance'] == original['finance']
    prior = deepcopy(original['scenario'])
    prior['version'] += 1
    prior['price_rows'][0]['price_krw'] = 1200
    assert changed['scenario'] == prior
    assert changed['p32_price_adoption']['approval_ref'] == 'synthetic-approval-for-test-only'
    assert view['screening_input'] == before['view']['screening_input']
    assert view['result'] is None and view['calculation_state'] == 'stale'
    assert result['event_version'] == before['event_version'] + 1
    assert c.post('/market-price/apply', confirm) == (200, result)
    assert c.post('/market-price/apply', dict(confirm, confirmation_token='f' * 64)) == (
        409, {'error': 'operation_id_conflict'})
    assert c.post('/reverse/result', {'baseline': baseline, 'operation_id': 'previous'}) == (
        409, {'error': 'risk_baseline_changed'})
    calculated = c.store.command(sid, {'operation': 'calculate', 'revision': view['revision'],
                                      'operation_id': 'rerun'})['view']
    assert calculated['result']['status'] == 'calculated'
    assert calculated['result']['economics'] != before['view']['result']['economics']
    restored = c.store.command(sid, {'operation': 'undo', 'revision': view['revision'],
                                     'operation_id': 'undo'})['view']
    assert restored['request']['plan'] == original['plan']
    assert restored['request']['scenario']['price_rows'] == original['scenario']['price_rows']
    assert 'p32_price_adoption' not in restored['request']


def test_approved_price_can_initialize_the_row_before_finance_calculation(contract):
    from services.market_intelligence.adoption import evaluate

    envelope = deepcopy(contract.envelope)
    view = envelope['view']
    view.update(calculation_state='not_calculated', result=None)
    view['request']['scenario']['price_rows'][0]['price_krw'] = None
    preview = evaluate(envelope, contract.body, snapshot=({'sample': contract.entry}, None))
    assert preview['state'] == 'eligible'
    assert preview['candidate']['previous_price_krw'] is None
    assert preview['candidate']['price_krw'] == 1200


def multifloor_envelope(contract, split=(None, None)):
    """승인 행(synthetic-S60)을 같은 유형의 두 층 행으로 쪼갠 세션(#299): 승인 행은 2층, 1층은 승인 대상이 아니다."""
    envelope = deepcopy(contract.envelope)
    request = envelope['view']['request']
    row, = request['scenario']['price_rows']
    units = request['plan']['products'][0]['units']
    first = units // 2 if split[0] is None else split[0]
    second = units - first if split[1] is None else split[1]
    request['scenario']['price_rows'] = [
        dict(row, row_id='synthetic-S60-1F', floor='1층', units=first, price_krw=1000),
        dict(row, row_id='synthetic-S60', floor='2층', units=second, price_krw=1100)]
    return envelope


def test_approved_price_changes_only_the_named_row_of_a_multifloor_type(contract):
    from services.market_intelligence.adoption import evaluate, verify_applied

    snapshot = ({'sample': contract.entry}, None)
    envelope = multifloor_envelope(contract)
    preview = evaluate(envelope, contract.body, snapshot=snapshot)
    assert preview['state'] == 'eligible'
    assert preview['candidate']['row_id'] == 'synthetic-S60' and preview['candidate']['previous_price_krw'] == 1100
    # 저장본 재검증도 같은 대상 행 규칙을 쓴다: 적용 뒤 가격이 승인가와 같으면 통과한다.
    applied = deepcopy(envelope)
    applied['view']['request']['scenario']['price_rows'][1]['price_krw'] = 1200
    assert verify_applied(applied, preview['candidate'], snapshot=snapshot) is None
    applied['view']['request']['scenario']['price_rows'][0]['price_krw'] = 999   # 다른 행 변경은 근거에 영향 없음
    assert verify_applied(applied, preview['candidate'], snapshot=snapshot) is None
    applied['view']['request']['scenario']['price_rows'][1]['price_krw'] = 1300  # 대상 행이 바뀌면 거절
    assert verify_applied(applied, preview['candidate'], snapshot=snapshot) == 'finance_target_row_unverified'


@pytest.mark.parametrize('mutate', [
    lambda e: e['view']['request']['scenario']['price_rows'][1].update(units=1),             # 층별 세대수 합 불일치
    lambda e: e['view']['request']['scenario']['price_rows'][0].update(units=None),          # 세대수 미확정
    lambda e: e['view']['request']['scenario']['price_rows'][0].update(row_id='synthetic-S60'),  # 대상 행 중복
    lambda e: e['view']['request']['scenario']['price_rows'][1].update(row_id='another-row'),    # 승인 행 없음
    lambda e: e['view']['request']['scenario']['price_rows'][1].update(type_id='OTHER'),         # 승인 유형과 다른 행
])
def test_approved_price_still_blocks_unclear_multifloor_targets(contract, mutate):
    from services.market_intelligence.adoption import evaluate

    envelope = multifloor_envelope(contract)
    mutate(envelope)
    preview = evaluate(envelope, contract.body, snapshot=({'sample': contract.entry}, None))
    assert preview['state'] == 'ineligible' and preview['reasons'] == ['finance_target_row_unverified']


def test_p32_declines_missing_approval_stale_source_wrong_target_and_bad_sample(contract):
    c = contract
    sid = c.envelope['session_id']
    before = c.store.get(sid)
    assert c.post('/market-price/preview', dict(c.body, scenario_id='another')) == (
        409, {'error': 'market_scenario_changed'})
    assert c.post('/market-price/preview', dict(c.body, site='wrong_site')) == (
        409, {'error': 'market_site_changed'})
    assert c.post('/market-price/preview', dict(c.body, revision=0)) == (
        409, {'error': 'market_scenario_changed'})
    assert c.post('/market-price/preview', dict(c.body, evidence_version='e' * 64)) == (
        409, {'error': 'market_evidence_changed'})
    status, result = c.post('/market-price/preview', dict(c.body, exclusive_m2='61'))
    assert status == 200 and result['reasons'] == ['approved_target_mismatch']
    status, result = c.post('/market-price/preview', dict(c.body, sample_version='e' * 64))
    assert status == 200 and result['reasons'] == ['market_sample_not_approved']
    status, preview = c.post('/market-price/preview', c.body)
    assert status == 200 and preview['state'] == 'eligible'
    confirm = dict(c.body, operation_id='stale', confirmed=True, confirmation_token=preview['confirmation_token'])
    c.entry['_observations']['rows'][1][2] = '61'
    c.publish()
    assert c.post('/market-price/apply', confirm) == (409, {'error': 'market_evidence_changed'})
    c.entry['_observations']['rows'][1][2] = '60'
    c.entry.pop('_approved_adoption')
    c.publish()
    status, result = c.post('/market-price/preview', c.body)
    assert status == 200 and result['reasons'] == ['approved_market_price_unavailable']
    c.snapshot.unlink()
    status, result = c.post('/market-price/preview', c.body)
    assert status == 200 and result['reasons'] == ['market_snapshot_unavailable']
    assert c.store.get(sid) == before


def test_p32_raw_command_and_approved_null_price_cannot_apply(contract):
    c = contract
    sid = c.envelope['session_id']
    before = c.store.get(sid)
    model = c.entry['indicators']['resale_market']['exploratory_housing_prices']['models']['fixture_060']
    model['krw_per_target_unit'] = None
    model['normalized_price_distribution_krw'] = {'median': 1200}
    c.publish()
    status, preview = c.post('/market-price/preview', dict(c.body, evidence_version=None))
    assert status == 200 and preview['reasons'] == ['approved_market_price_unavailable']
    assert c.post('/commands', {
        'operation': 'adopt_market_price', 'operation_id': 'client-injection', 'revision': c.body['revision'],
        'selection': c.body, 'confirmed': True, 'confirmation_token': 'a' * 64,
    }) == (400, {'error': 'invalid_command'})
    c.entry['verified_product_identity']['administrative_edition'] = 'different-edition'
    c.publish()
    status, preview = c.post('/market-price/preview', dict(c.body, evidence_version=None))
    assert status == 200 and preview['reasons'] == [
        'verified_site_binding_required', 'approved_market_price_unavailable']
    assert c.store.get(sid) == before


def test_reviewed_catalog_binding_opens_retained_market_for_reference_only(contract):
    from services.market_intelligence.http import resolve_product_site
    from services.x1_consumer.sessions import SessionError

    envelope = deepcopy(contract.envelope)
    view = envelope['view']
    view['claim_boundary'] = {}
    view['source']['project_review'] = {
        'key': 'sample', 'catalog_id': 'edition:1', 'official_project_id': 'official1',
        'reviewed_binding': {'catalog_id': 'edition:1', 'site_id': view['mapping']['site_id']},
    }
    entry = deepcopy(contract.entry)
    entry['site']['official_ref'] = ['seoul_cleanup', 'official1']
    site, binding = resolve_product_site({'sample': entry}, envelope, contract.body['scenario_id'], allow_reference=True)
    assert site == 'sample'
    assert binding['scope'] == 'reviewed_project_reference'
    assert binding['source_snapshot'] == view['snapshot_id']
    with pytest.raises(SessionError, match='market_site_binding_unverified'):
        resolve_product_site({'sample': entry}, envelope, contract.body['scenario_id'])
    entry['site']['official_ref'][1] = 'another-project'
    with pytest.raises(SessionError, match='market_site_binding_unverified'):
        resolve_product_site({'sample': entry}, envelope, contract.body['scenario_id'], allow_reference=True)


def test_saved_market_adoption_is_reverified_on_restore_not_lost_or_trusted(contract):
    # #317: 저장본을 새 세션에 복원할 때 시장 근거를 버리지도, 그대로 믿지도 않는다.
    c = contract
    status, preview = c.post('/market-price/preview', c.body)
    status, applied = c.post('/market-price/apply', dict(c.body, operation_id='p32-saved', confirmed=True,
                                                         confirmation_token=preview['confirmation_token']))
    assert status == 200, applied
    saved = applied['view']['request']
    row_id = saved['p32_price_adoption']['row_id']

    def fresh():
        pipeline, _ = approved_fixture()
        return c.store.create(build=lambda: pipeline)

    # 재현: 기존 복원 경로(edit)는 근거 키를 모두 버려 시장 출처가 사라진다.
    edited = fresh()
    edit = c.store.command(edited['session_id'], {'operation': 'edit', 'operation_id': 'edit',
                                                  'revision': edited['view']['revision'], 'request': saved})['view']
    assert 'p32_price_adoptions' not in edit['request'] and edit['request']['scenario']['price_rows'][0]['price_krw'] == 1200

    restored = fresh()
    view = c.store.command(restored['session_id'], {'operation': 'restore', 'operation_id': 'restore',
                                                    'revision': restored['view']['revision'], 'request': saved})['view']
    assert view['request']['p32_price_adoptions'] == saved['p32_price_adoptions']
    assert view['request']['p32_price_adoption'] == saved['p32_price_adoption']
    assert view['restore_verification']['items'] == [
        {'kind': 'market_price', 'target': 'price_row', 'row_id': row_id, 'state': 'verified', 'reason': None}]

    c.entry['_approved_adoption']['approval_ref'] = 'a-different-approval'
    c.publish()
    changed = fresh()
    view = c.store.command(changed['session_id'], {'operation': 'restore', 'operation_id': 'restore',
                                                   'revision': changed['view']['revision'], 'request': saved})['view']
    assert 'p32_price_adoptions' not in view['request'] and 'p32_price_adoption' not in view['request']
    assert view['request']['scenario']['price_rows'][0]['price_krw'] == 1200
    assert view['restore_verification']['items'][0]['reason'] == 'market_approval_changed'

    forged = deepcopy(saved)
    forged['scenario']['price_rows'][0]['price_krw'] = 1300
    c.entry['_approved_adoption']['approval_ref'] = 'synthetic-approval-for-test-only'
    c.publish()
    tampered = fresh()
    view = c.store.command(tampered['session_id'], {'operation': 'restore', 'operation_id': 'restore',
                                                    'revision': tampered['view']['revision'], 'request': forged})['view']
    assert view['restore_verification']['items'][0]['reason'] == 'finance_target_row_unverified'
    for field, value, reason in (('complex_count', 99, 'market_sample_changed'),
                                 ('contract_window', ['2020-01-01', '2020-12-31'], 'market_sample_changed'),
                                 ('unexpected', True, 'market_adoption_fields_unverified')):
        altered = deepcopy(saved)
        for record in (altered['p32_price_adoption'], altered['p32_price_adoptions'][row_id]):
            record[field] = value
        target = fresh()
        view = c.store.command(target['session_id'], {'operation': 'restore', 'operation_id': 'restore',
                                                      'revision': target['view']['revision'], 'request': altered})['view']
        assert view['restore_verification']['items'][0]['reason'] == reason, field
        assert 'p32_price_adoptions' not in view['request']
