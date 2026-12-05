import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import test from 'node:test';
import { sessionSchema, type ReviewRequest, type Session } from '../src/contracts';
import { persistedRestoreRequest, restoreCarry } from '../src/features/finance/restore-carry';
import { reviewState } from '../src/state';

// #317 후속(2026-12-05). 서버의 실제 복원(Pipeline.restore)으로 강등본을 만든다.
// PF는 실제 재검증(verify_saved_evidence + 일시 장애 loader)이고, 시장 행은 판정만 고정하고 강등은 실제 서버 코드다.
const FIXTURES = String.raw`
import json, sys
from copy import deepcopy
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.pipeline import verify_saved_evidence
from tests.test_restore_evidence import adopted

def down(_):
    raise InventoryUnavailable('source_geo_unconfigured')

def restore(saved, verify):
    fresh = build_pipeline(calculate=False)
    fresh.restore(fresh.revision, deepcopy(saved), verify=verify)
    return dict(session_id='restored', event_version=1, view=fresh.view())

pf = lambda loader: (lambda view: verify_saved_evidence(view, pf_loader=loader))
out = {}
saved, item, loader = adopted()
changed = deepcopy(saved); changed['finance']['loan']['annual_rate_bps'].update(value=2500)
out['rate'] = dict(original=saved, transient=restore(saved, pf(down)), changed=restore(changed, pf(loader)))
saved, _, _ = adopted('maturity', 'loan_maturity', '2026-12-31', None)
out['maturity'] = dict(original=saved, transient=restore(saved, pf(down)))
saved = deepcopy(build_pipeline(calculate=False).request)
row = saved['scenario']['price_rows'][0]['row_id']
record = dict(row_id=row, method='approved_market_price', price_krw=1, snapshot_source='synthetic')
saved.update(p32_price_adoptions={row: record}, p32_price_adoption=record)
market = lambda reason: (lambda view: dict(pf={}, prices={row: reason}))
out['market'] = dict(original=saved, transient=restore(saved, market('market_snapshot_unavailable')),
                     unsupported=restore(saved, market('market_observation_reverification_unsupported')))
# 시장 관측을 참고한 사용자 가정 채택(adopt_market_price의 user_assumption_with_market_observation): 일반분양 라벨도 바뀐다.
assumed = deepcopy(saved)
assumed_record = dict(record, method='user_assumption_with_market_observation')
assumed.update(p32_price_adoptions={row: assumed_record}, p32_price_adoption=assumed_record)
assumed['budget']['base_evidence']['general_sale'].update(
    status='assumed', source_ref='user-market-assumption', note='사용자가 시장 관측을 참고해 주택형별 일반분양 가격을 입력했습니다.')
out['assumption'] = dict(original=assumed, transient=restore(assumed, market('market_snapshot_unavailable')))
# 라벨은 시장 가정인데 행 근거는 승인 시장가인 저장본: 서버는 장애가 풀려도 라벨을 되살리지 않는다.
approved = deepcopy(assumed)
approved.update(p32_price_adoptions={row: record}, p32_price_adoption=record)
out['approved_label'] = dict(original=approved, transient=restore(approved, market('market_snapshot_unavailable')))
print(json.dumps(out))
`;
// 장애가 풀린 뒤: 저장본 입력으로 다시 복원하면 PF 근거를 실제로 다시 확인하는지 본다.
const RERESTORE = String.raw`
import json, sys
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.pipeline import verify_saved_evidence
from tests.test_restore_evidence import adopted
_, _, loader = adopted()
fresh = build_pipeline(calculate=False)
fresh.restore(fresh.revision, json.loads(sys.stdin.read()), verify=lambda view: verify_saved_evidence(view, pf_loader=loader))
print(json.dumps(dict(items=fresh.view()['restore_verification']['items'],
                      rate=fresh.request['finance']['loan']['annual_rate_bps'])))
`;
// 장애가 풀린 뒤: 저장본 입력으로 다시 복원하면 시장 행이 확인되고 일반분양 라벨이 어떻게 남는지 본다.
const RERESTORE_MARKET = String.raw`
import json, sys
from services.x1_consumer.factory import build_pipeline
saved = json.loads(sys.stdin.read())
row = saved['scenario']['price_rows'][0]['row_id']
fresh = build_pipeline(calculate=False)
fresh.restore(fresh.revision, saved, verify=lambda view: dict(pf={}, prices={row: None}))
print(json.dumps(dict(items=fresh.view()['restore_verification']['items'],
                      general_sale=fresh.request['budget']['base_evidence']['general_sale'],
                      adoptions=fresh.request.get('p32_price_adoptions'))))
`;
const python = (program: string, input?: string) =>
  JSON.parse(execFileSync('python', ['-B', '-X', 'utf8', '-c', program], { cwd: '..', encoding: 'utf8', input }));
type Case = { original: ReviewRequest; transient: Session; changed?: Session; unsupported?: Session };
type Name = 'rate' | 'maturity' | 'market' | 'assumption' | 'approved_label';
const raw = python(FIXTURES) as Record<Name, Case>;
const parse = (value: unknown) => sessionSchema.parse(value);
const fixtures = Object.fromEntries(Object.entries(raw).map(([key, value]) => [key, {
  original: value.original, transient: parse(value.transient),
  changed: value.changed && parse(value.changed), unsupported: value.unsupported && parse(value.unsupported),
}])) as Record<Name, Case>;
const rate = (request: ReviewRequest) => (request.finance as { loan: { annual_rate_bps: Record<string, unknown> } }).loan.annual_rate_bps;
// 원래 근거 보관(carry)은 복원 응답으로 만들고, 그 뒤 같은 세션의 현재 상태(편집 포함)에 적용한다.
const persisted = (original: ReviewRequest, reply: Session, now: Session = reply) => persistedRestoreRequest(now, restoreCarry(original, reply));
const roundTrip = (request: ReviewRequest) => {
  const read = reviewState.readInputs(reviewState.saveInputs({ case: 'synthetic', restoreA: request, restoreB: request, decision: 'hold', note: '' }));
  assert.equal(read.state, 'ok');
  return (read as { inputs: { restoreB: ReviewRequest } }).inputs.restoreB;
};

test('#317 후속 PF 일시 장애: 화면은 미확인, 탭 저장본은 원래 근거를 남겨 장애 뒤 재복원에서 다시 확인된다', () => {
  const { original, transient } = fixtures.rate;
  assert.equal(rate(original).source_ref?.toString().startsWith('pf:'), true, 'fixture precondition');
  assert.equal(rate(transient.view.request).source_ref, undefined, 'server demoted the evidence');
  assert.equal(transient.view.restore_verification?.items[0].reason, 'pf_evidence_database_unavailable');
  const before = structuredClone(transient.view.request);
  const stored = persisted(original, transient);
  assert.deepEqual(rate(stored), rate(original), 'tab draft keeps the original PF evidence');
  assert.deepEqual(transient.view.request, before, 'the displayed (demoted) request is not changed');
  assert.deepEqual(rate(roundTrip(stored)), rate(original), 'saveInputs/readInputs keep source_ref and note');
  const again = python(RERESTORE, JSON.stringify(roundTrip(stored)));
  assert.deepEqual(again.items, [{ kind: 'pf', target: 'interest_rate', row_id: null, state: 'verified', reason: null }]);
  assert.deepEqual(again.rate, rate(original));
});

test('#317 후속 PF 일시 장애 뒤 사용자가 그 값을 고치면 원래 근거를 붙이지 않는다', () => {
  const { original, transient } = fixtures.rate;
  const edited = structuredClone(transient);
  rate(edited.view.request).value = 2600;
  assert.deepEqual(persisted(original, transient, edited), edited.view.request);
  // 다른 세션(새로 시작)에는 붙이지 않는다.
  const carry = restoreCarry(original, transient);
  assert.deepEqual(persistedRestoreRequest({ ...transient, session_id: 'other' }, carry), transient.view.request);
});

test('#317 후속 일시 장애가 아닌 사유(근거 변경·지도 관측)는 지금처럼 강등본을 저장한다', () => {
  const { original, changed } = fixtures.rate;
  assert.equal(changed!.view.restore_verification?.items[0].reason, 'pf_evidence_changed');
  assert.equal(restoreCarry(original, changed!), null);
  assert.deepEqual(persisted(original, changed!), changed!.view.request);
  const market = fixtures.market;
  assert.equal(market.unsupported!.view.restore_verification?.items[0].reason, 'market_observation_reverification_unsupported');
  assert.deepEqual(persisted(market.original, market.unsupported!), market.unsupported!.view.request);
});

test('#317 후속 PF 만기 일시 장애: 만기 값이 그대로면 만기 근거를 남기고, 바뀌면 남기지 않는다', () => {
  const { original, transient } = fixtures.maturity;
  assert.equal(transient.view.request.pf_maturity_adoption, undefined);
  assert.deepEqual(roundTrip(persisted(original, transient)).pf_maturity_adoption, original.pf_maturity_adoption);
  const edited = structuredClone(transient);
  (edited.view.request.finance as { loan: { maturity: unknown } }).loan.maturity = '2027-06-30';
  assert.equal(persisted(original, transient, edited).pf_maturity_adoption, undefined);
});

test('#317 후속 시장 스냅샷 일시 장애: 행·주택형이 그대로면 행별 근거를 남기고, 행을 고치면 남기지 않는다', () => {
  const { original, transient } = fixtures.market;
  assert.equal(transient.view.restore_verification?.items[0].reason, 'market_snapshot_unavailable');
  assert.equal(transient.view.request.p32_price_adoptions, undefined, 'server dropped the row evidence');
  const stored = roundTrip(persisted(original, transient));
  assert.deepEqual(stored.p32_price_adoptions, original.p32_price_adoptions);
  assert.deepEqual(stored.p32_price_adoption, original.p32_price_adoption);
  // 단수 키만 있는 이전 저장본(서버 _price_adoptions가 한 행짜리 매핑으로 읽는 형태)도 같은 근거를 남긴다.
  const legacy = structuredClone(original); delete legacy.p32_price_adoptions;
  assert.deepEqual(persisted(legacy, transient).p32_price_adoptions, original.p32_price_adoptions);
  const edited = structuredClone(transient);
  const rows = edited.view.request.scenario.price_rows as Array<Record<string, unknown>>;
  rows[0] = { ...rows[0], price_krw: 123 };
  assert.equal(persisted(original, transient, edited).p32_price_adoptions, undefined);
});

test('#317 후속 판본 불일치 저장본은 세션이 없고 사용자가 바꾸지 않으면 다시 쓰지 않는다', () => {
  const current = fixtures.rate.transient.view.request;
  const ok = reviewState.saveInputs({ case: 'synthetic', restoreA: current, restoreB: current, decision: 'hold', note: 'n' });
  const foreign = reviewState.readInputs(JSON.stringify({ ...JSON.parse(ok), version: 'review-ui-2' }));
  assert.equal(foreign.state, 'version_mismatch');
  const review = { decision: 'hold', note: 'n' };
  const mounted = [review, 'synthetic', 'candidate', null];
  // 마운트 직후(세션 없음, 편집 없음): 저장하지 않아 다음 새로고침에도 판본 불일치 안내가 남는다.
  assert.equal(reviewState.keepsStoredVersion(foreign, false, mounted, [...mounted]), true);
  // 사용자가 메모·판단을 고치면 저장한다.
  assert.equal(reviewState.keepsStoredVersion(foreign, false, mounted, [{ ...review, note: 'm' }, 'synthetic', 'candidate', null]), false);
  assert.equal(reviewState.keepsStoredVersion(foreign, false, mounted, [review, 'illustrative', 'candidate', null]), false);
  // 복원·새로 시작으로 세션이 생기면 저장한다.
  assert.equal(reviewState.keepsStoredVersion(foreign, true, mounted, [...mounted]), false);
  // 같은 판본 저장본은 지금처럼 저장한다.
  assert.equal(reviewState.keepsStoredVersion(reviewState.readInputs(ok), false, mounted, [...mounted]), false);
});

const generalSale = (request: ReviewRequest) => (request.budget as { base_evidence: { general_sale: Record<string, unknown> } }).base_evidence.general_sale;

test('#317 후속 L1 시장 가정 일시 장애: 일반분양 라벨도 원래 근거로 남겨 장애 뒤 재복원에서 시장 가정으로 확인된다', () => {
  const { original, transient } = fixtures.assumption;
  assert.equal(generalSale(original).source_ref, 'user-market-assumption', 'fixture precondition');
  assert.equal(generalSale(transient.view.request).source_ref, 'user-input-general-sale', 'server demoted the label');
  const stored = roundTrip(persisted(original, transient));
  assert.deepEqual(stored.p32_price_adoptions, original.p32_price_adoptions);
  assert.deepEqual(generalSale(stored), generalSale(original), 'tab draft keeps the original general_sale label');
  assert.equal(generalSale(transient.view.request).source_ref, 'user-input-general-sale', 'the displayed (demoted) request is not changed');
  const again = python(RERESTORE_MARKET, JSON.stringify(stored));
  assert.deepEqual(again.items.map((item: { state: string }) => item.state), ['verified']);
  assert.deepEqual(again.general_sale, generalSale(original), 're-restore keeps the market assumption label');
});

test('#317 후속 L1 일반분양을 고쳤거나 행 근거가 승인 시장가면 일반분양 라벨을 되살리지 않는다', () => {
  const { original, transient } = fixtures.assumption;
  // 사용자가 일반분양 부가세 기준을 바꾼 경우(AccountInputs와 같은 편집): 행 근거는 남기되 라벨은 지금 값 그대로.
  const edited = structuredClone(transient);
  Object.assign(generalSale(edited.view.request), { vat_basis: 'taxable', status: 'assumed',
    source_ref: 'user-confirmed-general_sale', note: '사용자가 확인한 시나리오 산정 범위' });
  const stored = persisted(original, transient, edited);
  assert.deepEqual(stored.p32_price_adoptions, original.p32_price_adoptions);
  assert.deepEqual(generalSale(stored), generalSale(edited.view.request));
  // 시장 행을 고쳐 행 근거를 붙이지 않으면 라벨도 붙이지 않는다.
  const row = structuredClone(transient);
  const rows = row.view.request.scenario.price_rows as Array<Record<string, unknown>>;
  rows[0] = { ...rows[0], price_krw: 123 };
  assert.equal(generalSale(persisted(original, transient, row)).source_ref, 'user-input-general-sale');
  // 승인 시장가 행: 서버 _market_assumption이 거짓이라 라벨은 강등본 그대로 둔다.
  const approved = fixtures.approved_label;
  assert.equal(generalSale(approved.transient.view.request).source_ref, 'user-input-general-sale');
  const kept = persisted(approved.original, approved.transient);
  assert.deepEqual(kept.p32_price_adoptions, approved.original.p32_price_adoptions);
  assert.equal(generalSale(kept).source_ref, 'user-input-general-sale');
});
