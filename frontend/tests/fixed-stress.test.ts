import assert from 'node:assert/strict';
import test from 'node:test';
import { execFileSync } from 'node:child_process';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createApiClient } from '../src/api';
import { sessionSchema } from '../src/contracts';
import { replySchema, termsSchema, formatMoney } from '../src/features/fixed-stress/contract';
import { StressResult } from '../src/features/fixed-stress/FixedStress';
import { contextKey, stressBlockReason, stressCapabilities } from '../src/features/fixed-stress/useFixedStress';

const root = process.cwd().replace(/[\\/]frontend$/, '');
function loadStressFixture(mutatePy = '', termsPy = "dict(version='fixed-stress-1',sales_start={'general_sale':'2026-11'},streams=['general_sale'],other_revenues_unaffected=True,financing_fixed=True)", opId = 'test') {
  const script = `
import json, importlib
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.finance_input import convert_legacy_request, fixture_scope
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionStore
from services.x1_consumer.api import decimal_json
cases=importlib.import_module('experiments.finance-combined-stress.cases')
def factory(_):
 t=build_pipeline()
 r=convert_legacy_request(cases.synthetic())
 r['finance']['loan']['interest_mode']='explicit_schedule'
 for row,amt in zip(r['finance']['schedule'],(0,3,2,0,0,0)):
  row['interest_paid']=dict(value=amt,status='assumed',unit='KRW',as_of=r['finance']['opening_balance_date'],note='Explicit synthetic schedule')
${mutatePy}
 r['semantic_scope']=fixture_scope(r)
 p=Pipeline(t.response,r,t.mapping,t.screening_service)
 p.attach_screening(p.revision,t.screening_input,t.rule_id,t.screening_mapping)
 assert p.accept(Pipeline.execute(p.begin(),p.screening_service))
 return p
store=SessionStore(factory)
session=store.create()
baseline=store.risk_baseline(session['session_id'])
terms=${termsPy}
reply=store.run_fixed_stress(baseline,${JSON.stringify(opId)},terms)
r=reply['result']
for group in ('baseline','stress','delta'):
 r[group]={k:str(v) if type(v) is int else v for k,v in r[group].items()}
for rows in r['monthly'].values():
 for row in rows:
  for k,v in row.items():
   if type(v) is int: row[k]=str(v)
for lines in r['streams'].values():
 for line in lines.values():
  for k in ('economic_total','cash_total'):
   if type(line[k]) is int: line[k]=str(line[k])
  if line['allocations'] is not None: line['allocations']=[str(v) for v in line['allocations']]
print(json.dumps(dict(session=session,baseline=baseline,terms=terms,reply=reply),default=decimal_json))
`;
  return JSON.parse(execFileSync('python', ['-B', '-c', script], { cwd: root, encoding: 'utf8' }));
}
const fixture = loadStressFixture();
const session = sessionSchema.parse(fixture.session);

test('backend DTO preserves exact money and produces one shared result presentation', async () => {
  const reply = structuredClone(fixture.reply);
  reply.result.stress.scoped_margin_after_finance = '900719925474099312345';
  reply.result.delta.scoped_margin_after_finance = '900719925474099311933';
  assert.equal(formatMoney(reply.result.stress.scoped_margin_after_finance), '900,719,925,474,099,312,345원');
  const api = createApiClient({ fetch: async (_path, init) => {
    assert.equal(JSON.parse(String(init?.body)).operation_id, 'test');
    return Response.json(reply);
  } });
  const accepted = await api.fixedStress(session, fixture.baseline, 'test', fixture.terms);
  assert.equal(accepted.result.state, 'calculated');
  const state = { state: 'calculated' as const, reply: replySchema.parse(reply) };
  const finance = renderToStaticMarkup(createElement(StressResult, { value: state }));
  const decision = renderToStaticMarkup(createElement(StressResult, { value: state }));
  assert.equal(finance, decision);
  assert.match(finance, /900,719,925,474,099,312,345원/);
  assert.doesNotMatch(finance, /결과 ID/);
  assert.match(finance, /월별 원장과 수납 배분/);
});

test('response identity and current run context guard changes', async () => {
  const reply = structuredClone(fixture.reply);
  reply.operation_id = 'other';
  const api = createApiClient({ fetch: async () => Response.json(reply) });
  await assert.rejects(api.fixedStress(session, fixture.baseline, 'test', fixture.terms), { kind: 'binding_mismatch' });
  assert.notEqual(contextKey(session, true), contextKey({ ...session, event_version: session.event_version + 1 }, true));
  assert.equal(contextKey(session, false), '');
  assert.notEqual(contextKey(session, true), contextKey({ ...session, session_id: 'other-project' }, true));
  const nextRun = structuredClone(session);
  if (nextRun.view.result) nextRun.view.result.binding.input_hash = 'b'.repeat(64);
  assert.notEqual(contextKey(session, true), contextKey(nextRun, true));
});

test('overflow presents reason and exact amount', () => {
  const reply = { ...fixture.reply, result: { state: 'not_calculable', reason: 'receipt_horizon_overflow',
    recovery: 'extend', overflow: [{ stream: 'general_sale', month: '2027-04', amount: '9007199254740993' }] } };
  const html = renderToStaticMarkup(createElement(StressResult, {
    value: { state: 'not_calculable', reply: replySchema.parse(reply) },
  }));
  assert.match(html, /분석기간을 벗어납니다/);
  assert.match(html, /9,007,199,254,740,993원/);
  assert.equal(formatMoney('0'), '0원');
  assert.equal(formatMoney(null), '미산정');
});

test('pending replay uses the same operation and stale replies cannot restore results', async () => {
  const React = await import('react');
  const { act, create } = await import('react-test-renderer');
  const { useFixedStress } = await import('../src/features/fixed-stress/useFixedStress');
  (globalThis as any).IS_REACT_ACT_ENVIRONMENT = true;
  let calls: string[] = [];
  let finish!: (value: any) => void;
  let mode: 'pending' | 'delayed' | 'done' = 'pending';
  const api = {
    riskBaseline: async (active: typeof session) => ({ ...fixture.baseline, event_version: active.event_version }),
    fixedStress: async (_session: unknown, baseline: unknown, operation: string) => {
      calls.push(operation);
      if (mode === 'pending') return { ...fixture.reply, operation_id: operation, result: { state: 'calculating', reason: null } };
      if (mode === 'delayed') return new Promise(resolve => { finish = resolve; });
      return { ...fixture.reply, baseline, operation_id: operation };
    },
  } as unknown as ReturnType<typeof createApiClient>;
  let state!: ReturnType<typeof useFixedStress>;
  function Harness({ active, enabled = true }: { active: typeof session; enabled?: boolean }) {
    state = useFixedStress(api, active, enabled);
    return null;
  }
  let renderer!: ReturnType<typeof create>;
  await act(async () => { renderer = create(React.createElement(Harness, { active: session })); });
  await act(async () => { await state.execute(fixture.terms); });
  assert.equal(String(state.value.state), 'calculating');
  assert.equal(state.canCheck, true);
  mode = 'done';
  await act(async () => { await state.check(); });
  assert.equal(String(state.value.state), 'calculated');
  assert.equal(calls[0], calls[1]);
  const beforeNavigation = calls.length;
  await act(async () => { renderer.update(React.createElement(Harness, { active: { ...session } })); });
  assert.equal(String(state.value.state), 'calculated');
  assert.equal(calls.length, beforeNavigation);

  mode = 'delayed';
  let pending!: Promise<void>;
  await act(async () => { pending = state.execute(fixture.terms); await Promise.resolve(); });
  const count = calls.length;
  await act(async () => { await state.execute(fixture.terms); });
  assert.equal(calls.length, count);
  const changed = { ...session, event_version: session.event_version + 1 };
  await act(async () => { renderer.update(React.createElement(Harness, { active: changed })); });
  assert.equal(String(state.value.state), 'stale');
  const oldOperation = calls.at(-1);
  mode = 'done';
  await act(async () => { await state.execute(fixture.terms); });
  assert.equal(String(state.value.state), 'calculated');
  await act(async () => { finish({ ...fixture.reply, operation_id: oldOperation }); await pending; });
  assert.equal(String(state.value.state), 'calculated');
  await act(async () => { renderer.unmount(); });
});

test('generalized stress terms validate modes and StressResult displays applied parameters', () => {
  const validCostOnly = {
    version: 'fixed-stress-1', mode: 'cost_only',
    construction_increase_percent: 15, receipt_delay_months: 0,
    streams: [], sales_start: {}, other_revenues_unaffected: true, financing_fixed: true,
  };
  assert.equal(termsSchema.safeParse(validCostOnly).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 10.25 }).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 19.99 }).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 1.13 }).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 10.125 }).success, false);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 0.001 }).success, false);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, receipt_delay_months: 2 }).success, false);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, mode: 'delay_only' }).success, false);

  const customReply = structuredClone(fixture.reply);
  if (customReply.result.state === 'calculated') {
    customReply.result.terms = {
      version: 'fixed-stress-1', mode: 'combined',
      construction_increase_percent: 15, receipt_delay_months: 2,
      streams: ['general_sale'], sales_start: fixture.terms.sales_start,
      other_revenues_unaffected: true, financing_fixed: true,
    };
    customReply.result.assumption_provenance.mode = 'combined';
    customReply.result.assumption_provenance.construction_increase_percent = '15';
    customReply.result.assumption_provenance.receipt_delay_months = 2;
  }
  const html = renderToStaticMarkup(createElement(StressResult, {
    value: { state: 'calculated', reply: replySchema.parse(customReply) },
  }));
  assert.match(html, /직접 공사비 \+15% · 선택 수납 2개월 지연/);
});

test('ambiguous network failure retains operation for replay; confirmed failure uses new ID', async () => {
  const React = await import('react');
  const { act, create } = await import('react-test-renderer');
  const { useFixedStress } = await import('../src/features/fixed-stress/useFixedStress');
  (globalThis as any).IS_REACT_ACT_ENVIRONMENT = true;
  let ids: string[] = [];
  let mode: 'network' | 'failed' | 'success' = 'network';
  const api = {
    riskBaseline: async () => fixture.baseline,
    fixedStress: async (_session: unknown, baseline: unknown, operation: string) => {
      ids.push(operation);
      if (mode === 'network') throw new Error('offline');
      if (mode === 'failed') return { ...fixture.reply, operation_id: operation,
        result: { state: 'error', reason: 'calculation_failed', overflow: [], recovery: 'retry' } };
      return { ...fixture.reply, baseline, operation_id: operation };
    },
  } as unknown as ReturnType<typeof createApiClient>;
  let state!: ReturnType<typeof useFixedStress>;
  function Harness() { state = useFixedStress(api, session, true); return null; }
  let renderer!: ReturnType<typeof create>;
  await act(async () => { renderer = create(React.createElement(Harness)); });
  await act(async () => { await state.execute(fixture.terms); });
  assert.equal(String(state.value.state), 'error');
  assert.equal(state.canCheck, true);
  mode = 'failed';
  await act(async () => { await state.check(); });
  assert.equal(ids[0], ids[1]);
  assert.equal(state.canCheck, false);
  mode = 'success';
  await act(async () => { await state.execute(fixture.terms); });
  assert.notEqual(ids[1], ids[2]);
  assert.equal(String(state.value.state), 'calculated');
  await act(async () => { renderer.unmount(); });
});

test('generalized stress terms validate modes and StressResult displays applied parameters', () => {
  const validCostOnly = {
    version: 'fixed-stress-1', mode: 'cost_only',
    construction_increase_percent: 15, receipt_delay_months: 0,
    streams: [], sales_start: {}, other_revenues_unaffected: true, financing_fixed: true,
  };
  assert.equal(termsSchema.safeParse(validCostOnly).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 10.25 }).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 19.99 }).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 1.13 }).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 10.125 }).success, false);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 0.001 }).success, false);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, receipt_delay_months: 2 }).success, false);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, mode: 'delay_only' }).success, false);

  const customReply = structuredClone(fixture.reply);
  if (customReply.result.state === 'calculated') {
    customReply.result.terms = {
      version: 'fixed-stress-1', mode: 'combined',
      construction_increase_percent: 15, receipt_delay_months: 2,
      streams: ['general_sale'], sales_start: fixture.terms.sales_start,
      other_revenues_unaffected: true, financing_fixed: true,
    };
    customReply.result.assumption_provenance.mode = 'combined';
    customReply.result.assumption_provenance.construction_increase_percent = '15';
    customReply.result.assumption_provenance.receipt_delay_months = 2;
  }
  const html = renderToStaticMarkup(createElement(StressResult, {
    value: { state: 'calculated', reply: replySchema.parse(customReply) },
  }));
  assert.match(html, /직접 공사비 \+15% · 선택 수납 2개월 지연/);
});

test('unsupported and partial states have distinct explanations', () => {
  for (const [reason, expected] of [
    ['shared_weights_cannot_isolate_stream', /일부만 지연/],
    ['rate_precision_unrepresentable', /정밀도/],
    ['no_eligible_sales_cash', /수납이 없습니다/],
    ['stress_dependencies_unconfirmed', /확인/],
  ] as const) {
    const reply = { ...fixture.reply, result: { state: 'not_calculable', reason, overflow: [], recovery: 'review' } };
    const html = renderToStaticMarkup(createElement(StressResult, {
      value: { state: 'not_calculable', reply: replySchema.parse(reply) },
    }));
    assert.match(html, expected);
  }
  const partial = structuredClone(fixture.reply);
  partial.result.baseline.scoped_margin_after_finance = '0';
  partial.result.stress.scoped_margin_after_finance = '0';
  partial.result.delta.scoped_margin_after_finance = '0';
  partial.result.metric_reasons.project_profit = 'partial_coverage';
  const html = renderToStaticMarkup(createElement(StressResult, {
    value: { state: 'calculated', reply: replySchema.parse(partial) },
  }));
  assert.match(html, /부분 회계 범위/);
  assert.match(html, /미산정/);
});

test('Finance and Decision render the same bound stress Run and values', async () => {
  const { Finance } = await import('../src/features/finance/FinanceResults');
  const { DecisionBrief } = await import('../src/features/decision-brief/DecisionBrief');
  const stress = { state: 'calculated' as const, reply: replySchema.parse(fixture.reply) };
  const finance = renderToStaticMarkup(createElement(Finance, { session, stress }));
  const decision = renderToStaticMarkup(createElement(DecisionBrief, {
    session, baseline: null, comparison: null, stress, review: { decision: '', note: '' },
    storageUnavailable: false, onRetrySave() {}, busy: false, editable: true, onChange() {},
  }));
  assert.doesNotMatch(finance, new RegExp(fixture.reply.result.run_id));
  assert.doesNotMatch(decision, new RegExp(fixture.reply.result.run_id));
  assert.match(finance, /복합 충격 \(공사비 \+ 수납 지연\) · 직접 공사비 \+10% · 일반분양 수납 3개월 지연/);
  assert.match(finance, /536원/);
  assert.match(decision, /536원/);
  assert.match(decision, /기준과 복합 스트레스 비교/);
  assert.doesNotMatch(decision, /현재 기준 결과/);

  const costOnlyReply = structuredClone(fixture.reply);
  costOnlyReply.result.terms = {
    version: 'fixed-stress-1', mode: 'cost_only',
    construction_increase_percent: 12.5, receipt_delay_months: 0,
    streams: [], sales_start: {}, other_revenues_unaffected: true, financing_fixed: true,
  };
  costOnlyReply.result.assumption_provenance.mode = 'cost_only';
  costOnlyReply.result.assumption_provenance.construction_increase_percent = '12.5';
  costOnlyReply.result.assumption_provenance.receipt_delay_months = 0;
  const costOnlyFinance = renderToStaticMarkup(createElement(Finance, {
    session, stress: { state: 'calculated' as const, reply: replySchema.parse(costOnlyReply) }, mode: 'summary',
  }));
  assert.match(costOnlyFinance, /공사비 단독 충격 · 직접 공사비 \+12\.5% · 분양 수납 일정 유지\(0개월\)/);

  const delayOnlyReply = structuredClone(fixture.reply);
  delayOnlyReply.result.terms = {
    version: 'fixed-stress-1', mode: 'delay_only',
    construction_increase_percent: 0, receipt_delay_months: 6,
    streams: ['general_sale'], sales_start: fixture.terms.sales_start,
    other_revenues_unaffected: true, financing_fixed: true,
  };
  delayOnlyReply.result.assumption_provenance.mode = 'delay_only';
  delayOnlyReply.result.assumption_provenance.construction_increase_percent = '0';
  delayOnlyReply.result.assumption_provenance.receipt_delay_months = 6;
  const delayOnlyFinance = renderToStaticMarkup(createElement(Finance, {
    session, stress: { state: 'calculated' as const, reply: replySchema.parse(delayOnlyReply) }, mode: 'summary',
  }));
  assert.match(delayOnlyFinance, /분양 수납 지연 단독 충격 · 직접 공사비 유지\(0%\) · 일반분양 수납 6개월 지연/);

  const { StressControls } = await import('../src/features/fixed-stress/FixedStress');
  const withoutSchedule = structuredClone(session);
  delete (withoutSchedule.view.request as any).project_schedule;
  const controlsWithoutSchedule = renderToStaticMarkup(createElement(StressControls, {
    session: withoutSchedule, value: { state: 'idle', reply: null }, execute() {}, check() {},
    canCheck: false, enabled: true, baselineRunId: null,
  }));
  assert.match(controlsWithoutSchedule, /step="0\.01"/);
  assert.match(controlsWithoutSchedule, /가정 시작월 \(기존 시작월 미확인\)/);
  assert.match(controlsWithoutSchedule, /확인된 실제 분양 개시일이 아닙니다/);

  const withSchedule = structuredClone(session);
  (withSchedule.view.request as any).project_schedule = { sale_start: '2026-11' };
  const controlsWithSchedule = renderToStaticMarkup(createElement(StressControls, {
    session: withSchedule, value: { state: 'idle', reply: null }, execute() {}, check() {},
    canCheck: false, enabled: true, baselineRunId: null,
  }));
  assert.doesNotMatch(controlsWithSchedule, /확인된 실제 분양 개시일이 아닙니다/);
});

test('frontend API consumes the loopback HTTP response from X1', async () => {
  const { spawn } = await import('node:child_process');
  const { createInterface } = await import('node:readline');
  const script = `
import json, importlib
from http.server import ThreadingHTTPServer
from services.review_ui.server import Handler
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.finance_input import convert_legacy_request, fixture_scope
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionStore
from services.x1_consumer.api import decimal_json
cases=importlib.import_module('experiments.finance-combined-stress.cases')
def factory(_):
 t=build_pipeline(); r=convert_legacy_request(cases.synthetic()); r['semantic_scope']=fixture_scope(r)
 r['finance']['loan']['interest_mode']='explicit_schedule'
 for row,amt in zip(r['finance']['schedule'],(0,3,2,0,0,0)):
  row['interest_paid']=dict(value=amt,status='assumed',unit='KRW',as_of=r['finance']['opening_balance_date'],note='Explicit synthetic schedule')
 p=Pipeline(t.response,r,t.mapping,t.screening_service)
 p.attach_screening(p.revision,t.screening_input,t.rule_id,t.screening_mapping)
 assert p.accept(Pipeline.execute(p.begin(),p.screening_service))
 return p
server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
server.sessions=SessionStore(factory)
session=server.sessions.create()
print(json.dumps({'port':server.server_port,'session':session},default=decimal_json),flush=True)
server.serve_forever()
`;
  const child = spawn('python', ['-B', '-u', '-c', script], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
  const lines = createInterface({ input: child.stdout });
  try {
    const first = await new Promise<string>((resolve, reject) => {
      lines.once('line', resolve);
      child.once('error', reject);
      child.once('exit', code => reject(new Error('fixture server exited: ' + code)));
    });
    const info = JSON.parse(first);
    const actualSession = sessionSchema.parse(info.session);
    const api = createApiClient({ fetch: (path, init) => fetch('http://127.0.0.1:' + info.port + path, init) });
    const baseline = await api.riskBaseline(actualSession);
    const reply = await api.fixedStress(actualSession, baseline, 'loopback', fixture.terms);
    assert.equal(reply.result.state, 'calculated');
    if (reply.result.state === 'calculated') assert.equal(reply.result.stress.maximum_cash_deficit, '636');
  } finally {
    lines.close();
    child.kill();
  }
});

test('an in-flight replay cannot overwrite a completed calculation', async () => {
  const React = await import('react');
  const { act, create } = await import('react-test-renderer');
  const { useFixedStress } = await import('../src/features/fixed-stress/useFixedStress');
  (globalThis as any).IS_REACT_ACT_ENVIRONMENT = true;
  const resolutions: ((value: any) => void)[] = [];
  const ids: string[] = [];
  const api = {
    riskBaseline: async () => fixture.baseline,
    fixedStress: async (_session: unknown, _baseline: unknown, operation: string) => {
      ids.push(operation);
      return new Promise(resolve => resolutions.push(resolve));
    },
  } as unknown as ReturnType<typeof createApiClient>;
  let state!: ReturnType<typeof useFixedStress>;
  function Harness() { state = useFixedStress(api, session, true); return null; }
  let renderer!: ReturnType<typeof create>;
  await act(async () => { renderer = create(React.createElement(Harness)); });
  let first!: Promise<void>;
  await act(async () => { first = state.execute(fixture.terms); await Promise.resolve(); });
  let replay!: Promise<void>;
  await act(async () => { replay = state.check(); await Promise.resolve(); });
  assert.equal(ids.length, 2);
  assert.equal(ids[0], ids[1]);
  await act(async () => { resolutions[0]({ ...fixture.reply, operation_id: ids[0] }); await first; });
  assert.equal(String(state.value.state), 'calculated');
  await act(async () => { resolutions[1]({ ...fixture.reply, operation_id: ids[1],
    result: { state: 'calculating', reason: null } }); await replay; });
  assert.equal(String(state.value.state), 'calculated');
  await act(async () => { renderer.unmount(); });
});

test('generalized stress terms validate modes and StressResult displays applied parameters', () => {
  const validCostOnly = {
    version: 'fixed-stress-1', mode: 'cost_only',
    construction_increase_percent: 15, receipt_delay_months: 0,
    streams: [], sales_start: {}, other_revenues_unaffected: true, financing_fixed: true,
  };
  assert.equal(termsSchema.safeParse(validCostOnly).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 10.25 }).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 19.99 }).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 1.13 }).success, true);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 10.125 }).success, false);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, construction_increase_percent: 0.001 }).success, false);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, receipt_delay_months: 2 }).success, false);
  assert.equal(termsSchema.safeParse({ ...validCostOnly, mode: 'delay_only' }).success, false);

  const customReply = structuredClone(fixture.reply);
  if (customReply.result.state === 'calculated') {
    customReply.result.terms = {
      version: 'fixed-stress-1', mode: 'combined',
      construction_increase_percent: 15, receipt_delay_months: 2,
      streams: ['general_sale'], sales_start: fixture.terms.sales_start,
      other_revenues_unaffected: true, financing_fixed: true,
    };
    customReply.result.assumption_provenance.mode = 'combined';
    customReply.result.assumption_provenance.construction_increase_percent = '15';
    customReply.result.assumption_provenance.receipt_delay_months = 2;
  }
  const html = renderToStaticMarkup(createElement(StressResult, {
    value: { state: 'calculated', reply: replySchema.parse(customReply) },
  }));
  assert.match(html, /직접 공사비 \+15% · 선택 수납 2개월 지연/);
});


test('partial baseline supports independent stress UI, removes obsolete confirmations, and blocks invalid baselines', async () => {
  const { StressControls } = await import('../src/features/fixed-stress/FixedStress');
  const { Finance } = await import('../src/features/finance/FinanceResults');
  const { stressBaselineSupported, stressCapabilities, contextKey } = await import('../src/features/fixed-stress/useFixedStress');
  const { hideResult } = await import('../src/state');

  const partialFixture = loadStressFixture(`
 r['scenario']['price_rows'][0]['price_krw']=None
 r['scenario']['receipt_weights']=None
 r['scenario']['payment_weights']=None
 r['finance']['opening_cash'].update(value=None,status='unknown')
 r['finance']['loan']['annual_rate_bps'].update(value=None,status='unknown')
 r['finance']['schedule']=None`,
    "dict(version='fixed-stress-1',mode='cost_only',construction_increase_percent=10,receipt_delay_months=0,sales_start={},streams=[],financing_fixed=False)",
    'partial-cost',
  );
  const partialSession = sessionSchema.parse(partialFixture.session);

  assert.deepEqual(stressCapabilities(session), { eligible: true, hasCost: true, hasDelay: true, hasFinancing: true });
  assert.equal(stressBaselineSupported(partialSession), true);
  assert.deepEqual(stressCapabilities(partialSession), { eligible: true, hasCost: true, hasDelay: false, hasFinancing: false });
  assert.notEqual(contextKey(partialSession, true), '');

  // Complete baseline with zero general-sale cash receipts supports cost_only only (not delay or combined).
  const zeroSales = structuredClone(session);
  if (zeroSales.view.result?.status === 'calculated') {
    zeroSales.view.result.economics.revenue = 0;
    zeroSales.view.result.periods = zeroSales.view.result.periods.map(p => ({ ...p, receipts: 0 }));
    if (zeroSales.view.result.lines) {
      zeroSales.view.result.lines = zeroSales.view.result.lines.map(l =>
        l.id === 'general_sale' ? { ...l, economic_total: 0, cash_total: 0, allocations: l.allocations?.map(() => 0) ?? null } : l);
    }
  }
  assert.deepEqual(stressCapabilities(zeroSales), { eligible: true, hasCost: true, hasDelay: false, hasFinancing: true });
  if (zeroSales.view.result?.status === 'calculated') delete zeroSales.view.result.lines;
  assert.deepEqual(stressCapabilities(zeroSales), { eligible: true, hasCost: true, hasDelay: false, hasFinancing: true });
  const zeroSalesHtml = renderToStaticMarkup(createElement(StressControls, {
    session: zeroSales, value: { state: 'idle', reply: null }, execute() {}, check() {},
    canCheck: false, enabled: true, baselineRunId: null,
  }));
  assert.match(zeroSalesHtml, /option value="cost_only" selected=""/);
  assert.doesNotMatch(zeroSalesHtml, /일반분양 수납 지연 \(개월\)/);

  // Compatibility field contract matches backend: true or omitted accepted, false rejected.
  const baseTerms = {
    version: 'fixed-stress-1', mode: 'cost_only',
    construction_increase_percent: 10, receipt_delay_months: 0,
    streams: [], sales_start: {}, financing_fixed: true,
  };
  assert.equal(termsSchema.safeParse(baseTerms).success, true);
  assert.equal(termsSchema.safeParse({ ...baseTerms, other_revenues_unaffected: true }).success, true);
  assert.equal(termsSchema.safeParse({ ...baseTerms, other_revenues_unaffected: false }).success, false);

  // Stale, violated financing constraints, or fully semantic-blocked stay disabled;
  // partial sales-only semantic error on construction still enables delay_only when general_sale schedule exists.
  assert.equal(stressBaselineSupported(hideResult(partialSession)), false);
  const semanticBlocked = structuredClone(partialSession);
  if (semanticBlocked.view.result && semanticBlocked.view.result.status === 'blocked_missing_inputs') {
    semanticBlocked.view.result.semantic_reason = 'finance_inclusive_cost_unsupported';
    semanticBlocked.view.result.scoped_metrics = {};
  }
  assert.equal(stressBaselineSupported(semanticBlocked), false);
  const semanticCostOnlyWithSales = structuredClone(semanticBlocked);
  if (semanticCostOnlyWithSales.view.result && semanticCostOnlyWithSales.view.result.status === 'blocked_missing_inputs') {
    semanticCostOnlyWithSales.view.result.lines = [
      { id: 'general_sale', side: 'revenue', economic_total: 1000, cash_total: 1000, allocations: [1000] },
    ];
  }
  assert.deepEqual(stressCapabilities(semanticCostOnlyWithSales), {
    eligible: true, hasCost: false, hasDelay: true, hasFinancing: false,
  });
  const semanticRevOnlyWithCost = structuredClone(partialSession);
  if (semanticRevOnlyWithCost.view.result && semanticRevOnlyWithCost.view.result.status === 'blocked_missing_inputs') {
    semanticRevOnlyWithCost.view.result.semantic_reason = 'refundability_unresolved';
    semanticRevOnlyWithCost.view.result.scoped_metrics = { cost_before_finance: 580 };
    semanticRevOnlyWithCost.view.result.lines = [
      { id: 'construction', side: 'cost', economic_total: 580, cash_total: 580, allocations: [580] },
    ];
  }
  assert.deepEqual(stressCapabilities(semanticRevOnlyWithCost), {
    eligible: true, hasCost: true, hasDelay: false, hasFinancing: false,
  });
  const semanticRevBlocked = structuredClone(semanticRevOnlyWithCost);
  if (semanticRevBlocked.view.result && semanticRevBlocked.view.result.status === 'blocked_missing_inputs') {
    semanticRevBlocked.view.result.scoped_metrics = {};
  }
  assert.match(stressBlockReason(semanticRevBlocked) ?? '', /분양·수입 항목의 환불 가능 여부/);
  const violated = structuredClone(partialSession);
  if (violated.view.result && violated.view.result.status === 'blocked_missing_inputs') {
    violated.view.result.reason = 'unsupported_interest_mode';
  }
  assert.equal(stressBaselineSupported(violated), false);

  const parsedReply = replySchema.parse(partialFixture.reply);
  const partialApi = createApiClient({ fetch: async () => Response.json(partialFixture.reply) });
  const acceptedPartial = await partialApi.fixedStress(partialSession, partialFixture.baseline, 'partial-cost', partialFixture.terms);
  assert.equal(acceptedPartial.result.state, 'calculated');
  const partialStressState = { state: 'calculated' as const, reply: parsedReply };
  const controlsHtml = renderToStaticMarkup(createElement(StressControls, {
    session: partialSession, value: partialStressState, execute() {}, check() {},
    canCheck: false, enabled: true, baselineRunId: null,
  }));
  // Obsolete member/rental/other confirmation and irrelevant financing confirmation are absent.
  assert.doesNotMatch(controlsHtml, /조합원·임대·기타 수입은 지연되지 않음을 확인합니다/);
  assert.doesNotMatch(controlsHtml, /대출·상환·출자 등 자금 일정은 고정됨을 확인합니다/);
  // Partial result clearly marks uncalculated metrics and does not report '없음' for uncalculated shortfall month.
  assert.match(controlsHtml, /부분 입력 기준 스트레스 산정/);
  assert.match(controlsHtml, /미산정 지표 사유/);
  assert.match(controlsHtml, /638원/);
  assert.doesNotMatch(controlsHtml, /<th>첫 월말 부족월<\/th><td>없음<\/td>/);

  // Finance in 'stress' mode renders StressControls even when full Finance result is unavailable.
  const financeStressTab = renderToStaticMarkup(createElement(Finance, {
    session: partialSession, stress: partialStressState, stressEnabled: true, mode: 'stress',
  }));
  assert.match(financeStressTab, /기본 조건과 스트레스 조건 비교하기/);
  assert.match(financeStressTab, /638원/);

  // Full baseline still renders financing confirmation checkbox.
  const fullControlsHtml = renderToStaticMarkup(createElement(StressControls, {
    session, value: { state: 'idle', reply: null }, execute() {}, check() {},
    canCheck: false, enabled: true, baselineRunId: null,
  }));
  assert.doesNotMatch(fullControlsHtml, /조합원·임대·기타 수입은 지연되지 않음을 확인합니다/);
  assert.match(fullControlsHtml, /기존 이자·수수료 및 기초 현금 등 금융 조건은 고정됨을 확인합니다/);
});
