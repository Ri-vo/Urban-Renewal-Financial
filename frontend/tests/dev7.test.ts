import { groupNumber, rawNumber, numericValid } from '../src/features/finance/GroupedNumberInput';
import assert from 'node:assert/strict';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { sessionSchema } from '../src/contracts';
import { Finance } from '../src/features/finance/FinanceResults';
import { DecisionBrief } from '../src/features/decision-brief/DecisionBrief';
import { ClaimBoundary } from '../src/features/screening/ClaimBoundary';
import { sourceName } from '../src/features/screening/evidence-copy';
import { BudgetBreakdown, CashFlowHelp, FinanceAssumptionNotice, financeContext } from '../src/features/finance/finance-disclosure';
import { hideResult, reviewState } from '../src/state';
import { proposalRunNotice, readProposalRuns, recordProposalRun } from '../src/features/deal-pipeline/pipeline';

const hash = 'a'.repeat(64);
const request = { contract_version: 'test', model_version: 'test-model',
  plan: { site_id: 'synthetic', plan_id: 'p', version: 1, source_version: 'test-source' },
  scenario: { site_id: 'synthetic', plan_id: 'p', scenario_id: 's', version: 1, plan_version: 1 },
  budget: {}, finance: {} };
const axis = { state: 'unknown', reason: 'test', source: [], as_of: [], scope: 'synthetic', next_action: 'inspect' };
const safety = { version: 'x1-finance-safety-1', support: 'limited', reason: 'scenario_only_declared_scope',
  semantic_validation: 'not_assessed', unsupported: [], warnings: [],
  distribution_eligibility: 'not_assessed', actual_pf_eligibility: 'not_assessed', next_action: 'inspect' };
function session(profit: number | null = 0) {
  return sessionSchema.parse({ session_id: 'test-session', event_version: 0, view: {
    contract_version: 'x1-session-candidate-1', revision: 1, request_sequence: 1,
    snapshot_id: hash, mode: 'mock', source_state: 'ready', freshness: { retrieval: 'fixture', reference: 'fixture' },
    mapping: { site_id: 'synthetic', site_version: '1', snapshot_id: hash, plan_site_id: 'synthetic' },
    source: { contract_version: 'b1-data-v1', source: 'sites', source_version: 'test-source',
      snapshot_id: hash, mode: 'mock', state: 'ready', freshness: { retrieval: 'fixture', reference: 'fixture' }, records: [] },
    request, calculation_state: 'current', calculation_error: null, screening_state: 'needs_data',
    screening: null, screening_mapping: null, screening_input: null, rule_id: null,
    legal_status: 'needs_expert', mapping_verified: false, finance_is_legal_approval: false, actual_project_verified: false,
    claim_boundary: { version: 'x1-claim-boundary-1', source_snapshot: hash, plan_version: 1,
      legal_rule_active: false, legal_threshold: null, source_state: 'ready', mode: 'mock', usage_rights: 'fixture',
      axes: Object.fromEntries(['catalog','official_identity','spatial','administrative_edition',
        'legal_applicability','finance_input','scenario'].map(key => [key, axis])) },
    finance_safety: safety, result: { status: 'calculated',
      binding: { contract_version: 'test', quantity_model_version: 'test', site_id: 'synthetic',
        plan_id: 'p', plan_version: 1, source_version: 'test-source', scenario_id: 's', scenario_version: 1,
        model_version: 'test-model', quantity_hash: hash, scenario_hash: hash, input_hash: hash },
      actual_project_verified: false, product_contract_approved: false, currency: 'KRW', period_unit: 'month',
      economics: { revenue: 100, cost_before_finance: 80, finance_cost: 20, project_profit: profit },
      periods: [{ month: '2026-01', receipts: 100, payments: 80, debt_draw: 0, principal_repayment: 0,
        interest_paid: 20, closing_cash: 0, closing_debt: 0, cash_deficit: 0 }],
      closing_cash: 0, closing_debt: 0, maximum_cash_deficit: 0 } } });
}
test('summary displays provider amounts, valid zero and supported period without inventing ratios', () => {
  const html = renderToStaticMarkup(createElement(Finance, { session: session() }));
  assert.match(html, /가정 매출/);
  assert.match(html, /범위 내 사업이익/);
  assert.match(html, /<dd title="0원">0<\/dd>/);
  assert.match(html, /2026-01/);
  assert.ok(html.indexOf('현재 가정 경제성 요약') < html.indexOf('월별 원장 (원)'));
  assert.match(html, /<polyline[^>]+points=/);
  const partial = renderToStaticMarkup(createElement(Finance, { session: session(null) }));
  assert.match(partial, /미산정 · 부분 범위\/미지원/);
});
test('ledger and chart mark pre-repayment peak rather than the largest closing balance', () => {
  const s = session();
  const result = s.view.result;
  if (result?.status !== 'calculated') throw Error('fixture result');
  const row = result.periods[0];
  result.periods = [
    { ...row, month: '2026-01', opening_debt: 0, debt_draw: 1000, principal_repayment: 1000, closing_debt: 0, closing_cash: 20 },
    { ...row, month: '2026-02', opening_debt: 0, debt_draw: 100, principal_repayment: 0, closing_debt: 100, closing_cash: 10 },
    { ...row, month: '2026-03', opening_debt: 100, debt_draw: 900, principal_repayment: 1000, closing_debt: 0, closing_cash: 30 },
  ];
  const html = renderToStaticMarkup(createElement(Finance, { session: s }));
  const ledger = html.slice(html.indexOf('<table class="pf-ledger-table"'));
  assert.match(ledger, /<tr class="is-peak ?"><th scope="row"><strong>2026-01<\/strong>/);
  assert.doesNotMatch(ledger, /<tr class="is-peak ?"><th scope="row"><strong>2026-0[23]<\/strong>/);
  assert.match(ledger, /1개월차 · 상환 전 최대 차입/);
  assert.equal((html.match(/data-peak-month="2026-01"/g) ?? []).length, 2);
  assert.doesNotMatch(html, /data-peak-month="2026-0[23]"/);
});

test('missing opening debt leaves peak unassessed and does not mark a fallback month', () => {
  const s = session();
  const result = s.view.result;
  if (result?.status !== 'calculated') throw Error('fixture result');
  delete result.periods[0].opening_debt;
  const html = renderToStaticMarkup(createElement(Finance, { session: s }));
  const ledger = html.slice(html.indexOf('<table class="pf-ledger-table"'));
  assert.doesNotMatch(ledger, /class="is-peak"|개월차 · 상환 전 최대 차입/);
  assert.doesNotMatch(html, /data-peak-month=/);
  assert.match(html, /상환 전 최대 차입잔액<\/dt><dd title="미산정">미산정<\/dd>/);
});

test('partial Finance uses only bound scoped metrics and does not invent monthly points', () => {
  const s = session();
  s.view.result = { status: 'blocked_missing_inputs', binding: s.view.result!.binding, economics: null, periods: null,
    scoped_metrics: { revenue: 120000000, cost_before_finance: 0, duration: 12 }, reason: 'missing_finance' };
  const html = renderToStaticMarkup(createElement(Finance, { session: s, mode: 'summary' }));
  assert.match(html, /현재 산출 가능 금액 · 부분 범위/);
  assert.match(html, /120,000,000원/);
  assert.match(html, /title="0원"/);
  assert.doesNotMatch(html, /<polyline/);
  assert.match(html, /월별 잔액 미산정/);
  assert.doesNotMatch(renderToStaticMarkup(createElement(Finance, { session: hideResult(s), mode: 'summary' })), /pf-scoped-chart/);
});

test('stale, calculating and unsupported sessions never render summary or ledger numbers', () => {
  for (const current of [hideResult(session()), session(), session()]) {
    if (current.view.calculation_state === 'current') {
      if (current.view.finance_safety.support === 'limited') current.view.calculation_state = 'calculating';
    }
    const html = renderToStaticMarkup(createElement(Finance, { session: current }));
    assert.doesNotMatch(html, /<dd>/);
    assert.doesNotMatch(html, /<table>/);
  }
  const unsupported = session();
  unsupported.view.finance_safety.support = 'not_calculable';
  assert.doesNotMatch(renderToStaticMarkup(createElement(Finance, { session: unsupported })), /<table>|<dd>/);
});
test('direct-entry input-only drafts preserve mode and never restore runs or deltas', () => {
  const draft = { case: 'synthetic' as const, entryMode: 'assumed' as const,
    restoreA: request, restoreB: request, decision: 'hold' as const, note: 'assumed note' };
  const raw = reviewState.saveInputs(draft);
  const restored = reviewState.restoreInputs(raw)!;
  assert.equal(restored.entryMode, 'assumed');
  assert.equal(restored.note, 'assumed note');
  assert.equal(restored.decision, 'hold');
  for (const field of ['result','session_id','event_version','comparison']) assert.equal(field in JSON.parse(raw), false);
  const legacy = { ...JSON.parse(raw) }; delete legacy.entryMode;
  assert.equal(reviewState.restoreInputs(JSON.stringify(legacy))?.entryMode, undefined);
  assert.equal(reviewState.restoreInputs(JSON.stringify({ ...legacy, entryMode: 'live-approved' })), null);
});

test('fixed-context notice uses supplied period/maturity and preserves unknown versus valid zero', () => {
  const s = session();
  s.view.request.scenario.periods = ['2030-04', '2030-05'];
  s.view.request.finance = { opening_cash: { value: 0, status: 'assumed' },
    loan: { limit: { value: null, status: 'unknown' }, maturity: '2030-09' } };
  const before = JSON.stringify(s);
  assert.equal(financeContext(s)?.scenario.periods.length, 2);
  const html = renderToStaticMarkup(createElement(FinanceAssumptionNotice, { session: s }));
  assert.match(html, /2030-04 ~ 2030-05 · 2개월/);
  assert.match(html, /대출 만기일 \(가정\)<\/dt><dd>2030-09/);
  assert.match(html, /현재 대출 한도<\/dt><dd>미확인/);
  assert.match(html, /기초 현금잔액<\/dt><dd>0원/);
  assert.doesNotMatch(html, /2026-11|2027-01|3개월/);
  assert.equal(JSON.stringify(s), before);
  const help = renderToStaticMarkup(createElement(CashFlowHelp, { session: s }));
  assert.match(help, /2030-09/);
  assert.match(help, /마지막 표시 월을 만기로 추정하지/);
});

test('missing fixed context does not fabricate dates or amounts', () => {
  const s = session();
  assert.equal(financeContext(s), null);
  const html = renderToStaticMarkup(createElement(FinanceAssumptionNotice, { session: s }));
  assert.match(html, /기간·만기·금융 조건을 확인할 수 없습니다/);
  assert.doesNotMatch(html, /현재 대출 한도<\/dt><dd>0|3개월/);
});

test('budget breakdown exposes only current provider cost lines, including explicit zero', () => {
  const s = session();
  if (s.view.result?.status !== 'calculated') throw Error('fixture result');
  s.view.result.lines = [{ id: 'construction', side: 'cost', economic_total: 45 },
    { id: 'cost.tax', side: 'cost', economic_total: 0 },
    { id: 'general_sale', side: 'revenue', economic_total: 9999999 }];
  const before = JSON.stringify(s);
  const html = renderToStaticMarkup(createElement(BudgetBreakdown, { session: s }));
  assert.match(html, /직접공사비<\/th><td>45/);
  assert.match(html, /세금<\/th><td>0/);
  assert.doesNotMatch(html, /9,999,999|9999999/);
  assert.equal(JSON.stringify(s), before);
  const stale = renderToStaticMarkup(createElement(BudgetBreakdown, { session: hideResult(s) }));
  assert.doesNotMatch(stale, /<table>|<td>/);
});

test('cash deficit and distribution warning are explained without claiming real eligibility', () => {
  const s = session();
  s.view.finance_safety.warnings = ['distribution_during_funding_shortfall'];
  const html = renderToStaticMarkup(createElement(Finance, { session: s }));
  assert.match(html, /원금 상환액/);
  assert.match(html, /월말 차입잔액/);
  assert.match(html, /월말 부족액/);
  assert.match(html, /실제 사업의 분배 가능성을 확정하는 판정은 아닙니다/);
  assert.match(html, /이것만으로 만기 상환 실패라고 판단하지 않습니다/);
  assert.match(html, /차입잔액 0원이어도 월말 부족액이 남으면/);
});


test('presentation keeps identifiers and calculation errors out of ordinary screens', () => {
  const current = session();
  current.view.calculation_state = 'error';
  current.view.calculation_error = { code: 'internal_calculation_failure', retryable: true };
  const finance = renderToStaticMarkup(createElement(Finance, { session: current }));
  assert.match(finance, /자금조달 조건과 일정을 확인한 뒤 재계산/);
  assert.doesNotMatch(finance, /internal_calculation_failure/);
  const brief = renderToStaticMarkup(createElement(DecisionBrief, {
    session: current, baseline: null, comparison: null, review: { decision: '', note: '' },
    storageUnavailable: false, onRetrySave() {}, busy: false, editable: true, onChange() {},
  }));
  assert.match(brief, /사업지 이름 미확인/);
  assert.doesNotMatch(brief, />synthetic</);
  const claims = renderToStaticMarkup(createElement(ClaimBoundary, { session: current }));
  assert.doesNotMatch(claims, /실제 화면에서는|합성 자료 v1/);
  assert.match(claims, /법적 적용 미판정/);
  assert.equal(sourceName('OA-22856'), '서울시 정비사업 목록');
  assert.equal(sourceName('internal-source'), '출처명 미확인');
});

test('#295 a completed run records every scoped metric a partial run had, with the same definitions', () => {
  const s = session(20);
  const result = s.view.result;
  if (result?.status !== 'calculated') throw Error('fixture result');
  result.periods = [{ ...result.periods[0], opening_debt: 50, debt_draw: 30, principal_repayment: 80, closing_debt: 0,
    maturity_unpaid: false }];
  const map = new Map<string, string>();
  const storage = { getItem: (key: string) => map.get(key) ?? null, setItem: (key: string, value: string) => { map.set(key, value); } };
  const id = '00000000-0000-4000-8000-000000000001';
  recordProposalRun(storage, id, s);
  // Margin 100 - 80 = 20; peak before repayment 50 + 30 = 80 although month-end debt is 0.
  assert.deepEqual(readProposalRuns(storage, id).runs[0].metrics, {
    revenue: 100, cost_before_finance: 80, finance_cost: 20, project_profit: 20, closing_cash: 0, closing_debt: 0,
    maximum_cash_deficit: 0, scoped_margin_before_finance: 20, peak_debt_before_repayment: 80,
    terminal_debt_unpaid: false, duration: 1, maturity_unpaid: false,
  });
});

test('#293 run history separates normal empty, access failure and damaged records, and never overwrites damage', () => {
  const id = '00000000-0000-4000-8000-000000000001';
  const key = 'urban-deal-review-v1:' + id + ':runs';
  const map = new Map<string, string>();
  const storage = { getItem: (k: string) => map.get(k) ?? null, setItem: (k: string, v: string) => { map.set(k, v); } };
  assert.deepEqual(readProposalRuns(storage, id), { state: 'empty', runs: [] });
  assert.equal(recordProposalRun(storage, id, session(20)), 'recorded');
  assert.equal(readProposalRuns(storage, id).state, 'saved');
  assert.equal(recordProposalRun(storage, id, session(20)), 'skipped');
  const denied = { getItem: () => { throw Error('SecurityError'); }, setItem: () => { throw Error('SecurityError'); } };
  assert.deepEqual(readProposalRuns(denied, id), { state: 'unavailable', runs: [] });
  assert.equal(recordProposalRun(denied, id, session(20)), 'unavailable');
  const full = { getItem: storage.getItem, setItem: () => { throw Error('QuotaExceededError'); } };
  map.delete(key);
  assert.equal(recordProposalRun(full, id, session(20)), 'unavailable');
  assert.equal(proposalRunNotice('unavailable').includes('재시도'), true);
  for (const damaged of ['{bad', '{"version":2}', '[{"inputHash":1}]']) {
    map.set(key, damaged);
    assert.deepEqual(readProposalRuns(storage, id), { state: 'invalid', runs: [] });
    assert.equal(recordProposalRun(storage, id, session(20)), 'invalid_history');
    assert.equal(map.get(key), damaged, 'damaged history is preserved, not replaced');
  }
  assert.doesNotMatch(proposalRunNotice('invalid_history'), /재시도/);
  assert.equal(proposalRunNotice('recorded') + proposalRunNotice('skipped'), '');
});

test('finance numeric grouping preserves decimals, missing and zero without changing model values', () => {
  assert.equal(groupNumber('1000000000'),'1,000,000,000');
  assert.equal(groupNumber('2450000.125'),'2,450,000.125');
  assert.equal(rawNumber('1,050,000,000'),'1050000000');
  assert.equal(groupNumber(''),'');
  assert.equal(groupNumber('0'),'0');
  assert.equal(numericValid('1,200'),true);
  assert.equal(numericValid('1,200.001',{decimals:3}),true);
  assert.equal(numericValid('1,200.0001',{decimals:3}),false);
  assert.equal(numericValid('',{required:true}),false);
  assert.equal(numericValid(''),true);
  assert.equal(numericValid('9007199254740992'),false);
  assert.equal(numericValid('1e9'),false);
});


test('liquidity summary marks zero, separate shortage months and final recovery without treating zero as a shortage', async () => {
  const { liquiditySummary, CashFlowChart } = await import('../src/features/finance/CashFlowChart');
  const rows=[0,20,50,0,10,0].map((cash_deficit,i)=>({month:'2027-0'+(i+1),cash_deficit,closing_cash:0}));
  assert.deepEqual(liquiditySummary(rows),{first:'2027-02',maximum:50,peak:'2027-03',months:3,recovery:'2027-06',firstRecovery:'2027-04'});
  assert.equal(liquiditySummary(rows.slice(0,5)).recovery,null);
  assert.equal(liquiditySummary([rows[0]]).first,null);
  const html=renderToStaticMarkup(createElement(CashFlowChart,{periods:rows,reference:{label:'기준안',periods:rows}}));
  assert.match(html,/data-zero-line="true"/);
  assert.equal((html.match(/data-shortage-month=/g)??[]).length,3);
  assert.equal((html.match(/<polyline/g)??[]).length,1);
  const changed=rows.map((p,i)=>i===1?{...p,cash_deficit:25}:p);
  const compared=renderToStaticMarkup(createElement(CashFlowChart,{periods:changed,reference:{label:'기준안',periods:rows},label:'대안',selectedMonth:'2027-02'}));
  assert.equal((compared.match(/<polyline/g)??[]).length,2);
  assert.match(compared,/증감/);
});


test('project finance starts with identical confirmed baseline and alternative, preserving unknown and real zero',async()=>{
  const { ProjectFinanceInputs }=await import('../src/features/finance/FinanceAssumptionForm');
  const s=session();
  const req=s.view.request;
  req.scenario={...req.scenario,construction_rate_krw_m2:'2000000'};
  req.finance={loan:{annual_rate_bps:{value:0}}};
  const baseline=structuredClone(req);
  const html=renderToStaticMarkup(createElement(ProjectFinanceInputs,{session:s,baseline,busy:false,blocked:false,onDraftChange:()=>{},onCalculate:()=>{}}));
  assert.match(html,/<span class="pf-condition-base" title="2,000,000">2,000,000<\/span>/);
  assert.match(html,/name="cost"[^>]*value="2,000,000"/);
  assert.match(html,/<span class="pf-condition-base" title="0">0<\/span>/);
  assert.match(html,/name="rate"[^>]*value="0"/);
  req.finance={loan:{annual_rate_bps:{value:null}}};
  const unknown=renderToStaticMarkup(createElement(ProjectFinanceInputs,{session:s,baseline:structuredClone(req),busy:false,blocked:false,onDraftChange:()=>{},onCalculate:()=>{}}));
  assert.match(unknown,/<span class="pf-condition-base" title="미확인">미확인<\/span>/);
  assert.match(unknown,/name="rate"[^>]*value=""/);
});


test('finance evidence presents aligned counts and latest date without exposing internal IDs, and compact mode retains detail entry', async()=>{
  const { FinanceProjectEvidence,financeEvidenceRows }=await import('../src/features/site-selection/ProjectReviewEvidence');
  const project: import('../src/contracts').ProjectReview={
    catalog_id:'catalog:test',key:'test',official_project_id:null,identity_url:null,catalog_date:'2026-05-18',status:'partial',
    spatial:[],finance:[{label:'최초 공고 분양대금 합계',value:584993500000,unit:'원',version:'internal/version/hidden',date:'2025-05-08',url:'https://example.com/document',sha256:null,applied:true,status:'derived'}],
    assessment:{
      construction:{status:'observed',reason:'test',coverage:'record_scope',use:'reference',count:2,sources:[{source_record_id:'record:technical:hidden',source_version:'version:technical:hidden',reference_date:'2026-05-15'},{reference_date:'2024-07-30'}]},
      finance:{status:'reference',reason:'test',coverage:'record_scope',use:'reference',count:8,sources:[{reference_date:'2025-11-14'},{reference_date:'2026-03-18'}]},
      pf:{status:'missing',reason:'test',coverage:'linked_records',use:'reference',count:0,sources:[]},
    }
  };
  const rows=financeEvidenceRows(project);
  assert.equal(rows[0].latest,'2026-05-15');assert.equal(rows[0].summary,'2건');assert.equal(rows[2].summary,'연결 자료 없음');
  const full=renderToStaticMarkup(createElement(FinanceProjectEvidence,{project}));
  assert.match(full,/금융 근거 확보 현황/);assert.match(full,/584,993,500,000/);assert.match(full,/2026.05.15/);
  assert.doesNotMatch(full,/record:technical:hidden|version:technical:hidden|internal\/version\/hidden|2024.07.30/);
  const compact=renderToStaticMarkup(createElement(FinanceProjectEvidence,{project,compact:true}));
  assert.match(compact,/공사비·도급 2건 · 자금조달·재무 8건 · PF 공시 연결 자료 없음/);
  assert.match(compact,/상세 보기/);assert.doesNotMatch(compact,/584,993,500,000|금융 근거 확보 현황/);
  project.assessment!.pf={...project.assessment!.pf,status:'unavailable'};
  assert.equal(financeEvidenceRows(project)[2].summary,'조회 불가');
});
