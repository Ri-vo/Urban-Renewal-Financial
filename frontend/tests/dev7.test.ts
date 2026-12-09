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
      economics: { revenue: 100, cost_before_finance: 80, finance_cost: 20,
        scoped_margin_before_finance: 20, scoped_margin_after_finance: profit ?? 0,
        construction_cost_coverage_ratio: { numerator: 5, denominator: 4 },
        construction_and_financing_cost_coverage_ratio: { numerator: 1, denominator: 1 },
        additional_funding_required: 0, remaining_funds: Math.max(0, profit ?? 0) },
      periods: [{ month: '2026-01', receipts: 100, payments: 80,
        interest_paid: 20, closing_cash: 0, cash_deficit: 0 }],
      closing_cash: 0, maximum_cash_deficit: 0, no_modeled_cash_shortfall: true } } });
}
test('summary displays provider amounts, valid zero and supported period without inventing ratios', () => {
  const html = renderToStaticMarkup(createElement(Finance, { session: session() }));
  assert.match(html, /일반분양 수입/);
  assert.match(html, /금융비용 후 부분 수지/);
  assert.match(html, /<dd title="0원">0<\/dd>/);
  assert.match(html, /2026-01/);
  assert.ok(html.indexOf('현재 가정 부분 수지 요약') < html.indexOf('월별 원장 (원)'));
  assert.match(html, /<polyline[^>]+points=/);
  const partial = renderToStaticMarkup(createElement(Finance, { session: session(null) }));
  assert.match(partial, /전체 사업이익 아님/);
});
test('opening_balance_rate dependency reports reason and preserves pre-financing cash flow', () => {
  const s = session();
  s.view.result = {
    status: 'blocked_missing_inputs',
    binding: s.view.result!.binding,
    economics: null,
    periods: null,
    reason: 'financing_cost_requires_debt_schedule',
    financing_cost_dependency: 'opening_balance_rate_requires_removed_debt_schedule',
    scoped_metrics: { revenue: 100, cost_before_finance: 80, scoped_margin_before_finance: 20, duration: 3, pre_financing_max_cash_shortfall: 50 },
    pre_financing_summary: { maximum_cash_shortfall: 50, first_shortfall_month: '2026-01', max_shortfall_month: '2026-01', shortfall_months: 1 },
  };
  const html = renderToStaticMarkup(createElement(Finance, { session: s, mode: 'summary' }));
  assert.match(html, /금융 전 최대 누적 부족액/);
  assert.match(html, /50/);
  assert.match(html, /금융비용 전 부분 수지/);
  assert.match(html, /제거된 차입·상환 일정에 의존/);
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

test('fixed-context notice uses supplied period and preserves unknown versus valid zero opening cash', () => {
  const s = session();
  s.view.request.scenario.periods = ['2030-04', '2030-05'];
  s.view.request.finance = { opening_cash: { value: 0, status: 'assumed' } };
  const before = JSON.stringify(s);
  assert.equal(financeContext(s)?.scenario.periods.length, 2);
  const html = renderToStaticMarkup(createElement(FinanceAssumptionNotice, { session: s }));
  assert.match(html, /2030-04 ~ 2030-05 · 2개월/);
  assert.match(html, /기초 현금잔액<\/dt><dd>0원/);
  assert.doesNotMatch(html, /대출 만기일|현재 대출 한도|2026-11|2027-01|3개월/);
  assert.equal(JSON.stringify(s), before);
  const help = renderToStaticMarkup(createElement(CashFlowHelp, { session: s }));
  assert.match(help, /명시된 금융비용 기준의 월말 잔액을 계산/);
});

test('missing fixed context does not fabricate dates or amounts', () => {
  const s = session();
  assert.equal(financeContext(s), null);
  const html = renderToStaticMarkup(createElement(FinanceAssumptionNotice, { session: s }));
  assert.match(html, /기간·기초 현금 조건을 확인할 수 없습니다/);
  assert.doesNotMatch(html, /현재 대출 한도|대출 만기일/);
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
  assert.match(html, /월말 부족액/);
  assert.match(html, /실제 사업의 분배 가능성을 확정하는 판정은 아닙니다/);
  assert.doesNotMatch(html, /원금 상환액|월말 차입잔액|기초 차입금|신규 차입/);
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

test('#295 a completed run records every scoped metric without removed debt fields', () => {
  const s = session(20);
  const result = s.view.result;
  if (result?.status !== 'calculated') throw Error('fixture result');
  result.pre_financing_summary = { maximum_cash_shortfall: 0, first_shortfall_month: null, max_shortfall_month: null, shortfall_months: 0 };
  const map = new Map<string, string>();
  const storage = { getItem: (key: string) => map.get(key) ?? null, setItem: (key: string, value: string) => { map.set(key, value); } };
  const id = '00000000-0000-4000-8000-000000000001';
  recordProposalRun(storage, id, s);
  assert.deepEqual(readProposalRuns(storage, id).runs[0].metrics, {
    revenue: 100, cost_before_finance: 80, finance_cost: 20,
    scoped_margin_before_finance: 20, scoped_margin_after_finance: 20,
    closing_cash: 0, maximum_cash_deficit: 0, duration: 1,
    pre_financing_max_cash_shortfall: 0,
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
  req.scenario={...req.scenario,construction_rate_krw_m2:'0'};
  req.finance={loan:{annual_rate_bps:{value:0}}};
  const baseline=structuredClone(req);
  const html=renderToStaticMarkup(createElement(ProjectFinanceInputs,{session:s,baseline,busy:false,blocked:false,onDraftChange:()=>{},onCalculate:()=>{}}));
  assert.match(html,/<span class="pf-condition-base" title="0">0<\/span>/);
  assert.match(html,/name="cost"[^>]*value="0"/);
  assert.match(html,/참고 저장 연 금리 0 bps \(현재 모형 계산 미반영/);
  assert.doesNotMatch(html,/name="rate"/);
  req.scenario={...req.scenario,construction_rate_krw_m2:null};
  req.finance={loan:{annual_rate_bps:{value:null}}};
  const unknown=renderToStaticMarkup(createElement(ProjectFinanceInputs,{session:s,baseline:structuredClone(req),busy:false,blocked:false,onDraftChange:()=>{},onCalculate:()=>{}}));
  assert.match(unknown,/<span class="pf-condition-base" title="미확인">미확인<\/span>/);
  assert.match(unknown,/name="cost"[^>]*value=""/);
  assert.doesNotMatch(unknown,/참고 저장 연 금리/);
});

test('multiple price rows: the single-row form says the price is the first row only and opens the per-row editor (#299 P7)',async()=>{
  const { Composition }=await import('../src/features/finance/FinanceAssumptionForm');
  const s=session();
  const req=s.view.request;
  const row={row_id:'A-1F',type_id:'A',floor:'1층',units:10,price_krw:1000};
  const base={...req.plan,areas:{building_footprint_m2:'100'}};
  const render=(rows:unknown[],link=true)=>{
    s.view.request={...req,plan:base,finance:{loan:{annual_rate_bps:{value:0}}},scenario:{...req.scenario,construction_rate_krw_m2:'1',price_rows:rows}} as typeof req;
    return renderToStaticMarkup(createElement(Composition,{session:s,busy:false,footprint:'100',onFootprint:()=>{},onEdit:()=>{},onUndo:()=>{},
      ...(link?{onOpenPriceRows:()=>{}}:{})})).replace(/<!-- -->/g,'');
  };
  const single=render([row]);
  assert.match(single,/name="price"/);
  assert.doesNotMatch(single,/첫 번째 행의 값|행별 가격 편집/);          // 단일 행: 기존 간편 입력 그대로
  const html=render([row,{...row,row_id:'A-2F',floor:'2층'}]);
  assert.match(html,/일반분양 가격 행이 2개입니다\. 이 단가는 첫 번째 행의 값이며 전체 일반분양 가격이 아닙니다/);
  assert.match(html,/<button type="button">행별 가격 편집<\/button>/);
  const withoutLink=render([row,{...row,row_id:'A-2F'}],false);
  assert.match(withoutLink,/첫 번째 행의 값/);
  assert.doesNotMatch(withoutLink,/행별 가격 편집/);
});
