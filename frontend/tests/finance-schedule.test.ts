import assert from 'node:assert/strict';
import test from 'node:test';
import { register } from 'node:module';
import { readFileSync } from 'node:fs';
import type { ReviewRequest } from '../src/contracts';

register('data:text/javascript,' + encodeURIComponent(
  'export async function load(u, c, n) { if (u.endsWith(".css")) return { format: "module", source: "export default {};", shortCircuit: true }; return n(u, c); }',
));
const { applyManagementFinance } = await import('../src/features/project-management/ManagementEditors');
const { compositionInputs } = await import('../src/features/finance/FinanceAssumptionForm');
const { applySchedule, periodRange, scheduleContext, scheduleDraft, flowFields, fillNewMonthBlanks, addMonthsToYearMonth, retainedDurations } = await import('../src/features/finance/FinanceScheduleEditor');
function fixture(): ReviewRequest {
  const r = JSON.parse(readFileSync(new URL('../../urban-renewal-data/fixtures/dev1/synthetic_financed.json', import.meta.url), 'utf8'));
  r.budget.coverage = 'partial';
  r.budget.base_evidence = { general_sale: r.budget.base_evidence.general_sale, construction: r.budget.base_evidence.construction };
  r.budget.revenues = {}; r.budget.costs = {};
  r.scenario.commercial_price_krw_m2 = null;
  for (const row of r.finance.schedule) delete row.equity_distribution;
  r.finance.loan.interest_mode = 'explicit_schedule';
  for (const row of r.finance.schedule) {
    row.interest_paid = { value: 0, status: 'assumed', unit: 'KRW', as_of: '2026-11-05', note: 'test' };
  }
  r.semantic_scope = {version:'x1-finance-input-1', source_ref:'test-only', revenue_kinds:{},
    cost_finance:{construction:{periods:r.scenario.periods,includes_finance:false,evidence_ref:'test',vat_basis:'included'}}};
  return r;
}
test('whole-period assumptions preserve stored monthly evidence across mode changes', () => {
  const request = fixture();
  const original = scheduleContext(request)!.finance.schedule;
  const draft = scheduleDraft(scheduleContext(request)!);
  draft.costMode = 'total';
  draft.allocationMethod = 'cumulative_deficit';
  draft.values.cost_total = '0';
  draft.values.cost_total_source = '초기 수주 가정';
  assert.throws(() => applySchedule(request, draft, false), /확인/);
  const total = scheduleContext(applySchedule(request, draft, true))!;
  assert.deepEqual(total.finance.schedule, original);
  assert.equal(total.finance.cost_assumption?.mode, 'total');
  assert.equal(total.finance.cost_assumption?.mode === 'total' && total.finance.cost_assumption.total?.value, 0);
  assert.equal(total.finance.cost_assumption?.mode === 'total' && total.finance.cost_assumption.allocation_method, 'cumulative_deficit');
  const restored = scheduleDraft(total);
  assert.equal(restored.values.cost_total, '0');
  assert.equal(restored.values.cost_total_source, '초기 수주 가정');
  assert.equal(restored.allocationMethod, 'cumulative_deficit');
  restored.costMode = 'range';
  Object.assign(restored.values, { cost_lower: '10', cost_upper: '9', cost_lower_source: '하한 근거', cost_upper_source: '상한 근거' });
  assert.throws(() => applySchedule(request, restored, true), /상한은 하한 이상/);
  restored.costMode = 'monthly';
  const activeEntries = original.map(({ month, fees_paid, interest_paid }) => ({ month, fees_paid, interest_paid }));
  assert.deepEqual(scheduleContext(applySchedule(request, restored, true))!.finance.schedule, activeEntries);
});

test('manual total allocation retains the original total and validates monthly shares', () => {
  const request = fixture();
  const draft = scheduleDraft(scheduleContext(request)!);
  draft.costMode = 'total';
  draft.allocationMethod = 'manual';
  draft.values.cost_total = '101';
  draft.values.cost_total_source = 'test';
  draft.months.forEach(m => { draft.values['finance_allocation.' + m] = '0.2'; });
  assert.throws(() => applySchedule(request, draft, true), /100%/);
  draft.months.forEach((m, i) => { draft.values['finance_allocation.' + m] = ['0.25', '0.25', '0.5'][i]; });
  const edited = scheduleContext(applySchedule(request, draft, true))!;
  assert.equal(edited.finance.cost_assumption?.mode, 'total');
  assert.equal(scheduleDraft(edited).values.cost_total, '101');
  assert.equal(scheduleDraft(edited).allocationMethod, 'manual');
  assert.equal(scheduleDraft(edited).values['finance_allocation.' + draft.months[2]], '0.5');
});

test('a total assumption preserves the API null horizon and allocation weights', () => {
  const request = fixture();
  request.scenario.periods = null;
  request.scenario.receipt_weights = null;
  request.scenario.payment_weights = null;
  request.finance.schedule = null;
  const draft = scheduleDraft(scheduleContext(request)!);
  draft.costMode = 'total';
  draft.values.cost_total = '100';
  draft.values.cost_total_source = '운영 재현용 가정';
  const edited = applySchedule(request, draft, true);
  assert.equal(edited.scenario.periods, null);
  assert.equal(edited.scenario.receipt_weights, null);
  assert.equal(edited.scenario.payment_weights, null);
});

test('month expansion preserves existing amounts and independent allocations; new months stay missing',()=>{
  const r=fixture(); const c=scheduleContext(r)!; const d=scheduleDraft(c); d.months=periodRange('2026-11','2027-02');
  assert.equal(d.values['2026-11.fees_paid'],'3');
  assert.equal(d.values['2027-02.fees_paid'],undefined);
  assert.throws(()=>applySchedule(r,d,true),/배분 비중/);
  assert.deepEqual(r.scenario.periods,['2026-11','2026-12','2027-01']);
});
test('extended period updates allocations, schedule, opening date, and mirrors zero assumed opening cash',()=>{
  const r=fixture(); const c=scheduleContext(r)!; const d=scheduleDraft(c); d.months=periodRange('2026-11','2027-02');
  const allocationKeys=Object.keys(d.values).filter(k=>k.endsWith('.2026-11')).map(k=>k.slice(0,-8));
  for(const key of allocationKeys) d.values[`${key}.2027-02`]='0';
  for(const [key] of flowFields) d.values[`2027-02.${key}`]='0';
  const changed=applySchedule(r,d,true); const after=scheduleContext(changed)!;
  assert.equal(after.finance.schedule.length,4);
  assert.equal(after.finance.schedule[3].fees_paid.value,0);
  assert.equal(after.finance.schedule[3].fees_paid.status,'assumed');
  assert.equal(after.finance.schedule[3].interest_paid?.value,0);
  assert.equal(after.finance.opening_cash.value,0);
  assert.equal(after.finance.opening_cash.status,'assumed');
  assert.equal(after.finance.opening_cash.source_ref,undefined);
  assert.equal(after.scenario.opening_cash_krw,0);
  assert.equal(after.finance.opening_balance_date,'2026-11-01');
  for(const entry of Object.values(after.semantic_scope.cost_finance)) assert.deepEqual(entry.periods,d.months);
  assert.throws(()=>applySchedule(r,d,false),/확인/);
});
test('exact decimal weights, blanks kept unknown and unsafe won inputs fail instead of becoming zero or silently normalized',()=>{
  const r=fixture(); const d=scheduleDraft(scheduleContext(r)!);
  d.values['receipt.2026-11']='0.100001'; assert.throws(()=>applySchedule(r,d,true),/합은 1/);
  d.values['receipt.2026-11']='0.1'; d.values['2026-12.fees_paid']='9007199254740992'; assert.throws(()=>applySchedule(r,d,true),/정수 금액/);
  d.values['2026-12.fees_paid']='';
  const updated=applySchedule(r,d,true) as unknown as { finance: { opening_cash: { value: unknown; status: string }; schedule: Array<{ fees_paid: { value: unknown; status: string } }> }; scenario: { opening_cash_krw: unknown } };
  assert.equal(updated.finance.opening_cash.value,0);
  assert.equal(updated.finance.opening_cash.status,'assumed');
  assert.equal(updated.scenario.opening_cash_krw,0);
  assert.equal(updated.finance.schedule[1].fees_paid.value,null);
  assert.equal(updated.finance.schedule[1].fees_paid.status,'unknown');
});
test('unknown evidence and both interest modes are preserved without fabricating zero',()=>{
  const r=fixture(); const c=scheduleContext(r)!; c.finance.opening_cash.status='unknown'; c.finance.opening_cash.value=null;
  r.finance=c.finance; assert.equal(scheduleDraft(scheduleContext(r)!).values.opening_cash,'');
  r.finance={...c.finance,loan:{...c.finance.loan,interest_mode:'opening_balance_rate'},
    schedule:c.finance.schedule.map(row=>({...row,interest_paid:null}))};
  assert.ok(scheduleContext(r));
  assert.throws(()=>periodRange('2027-01','2026-11'),/순서/);
  assert.throws(()=>periodRange('2026-01','2037-01'),/120개월/);
});
test('moving the opening date marks carried balances as assumptions rather than reusing dated observed evidence',()=>{
  const r=fixture(); const c=scheduleContext(r)!;
  c.finance.opening_cash.status='observed'; c.finance.opening_cash.source_ref='dated-observation'; r.finance=c.finance;
  const d=scheduleDraft(scheduleContext(r)!); d.months=periodRange('2026-10','2027-01');
  for(const key of Object.keys(d.values).filter(k=>k.endsWith('.2026-11')).map(k=>k.slice(0,-8))) d.values[`${key}.2026-10`]='0';
  for(const [key] of flowFields) d.values[`2026-10.${key}`]='0';
  const after=scheduleContext(applySchedule(r,d,true))!;
  assert.equal(after.finance.opening_cash.status,'assumed'); assert.equal(after.finance.opening_cash.source_ref,undefined);
  assert.equal(after.finance.opening_balance_date,'2026-10-01');
});

test('general-sale installment drafts keep commercial weights and reject obsolete payment months', () => {
  const r = fixture();
  const draft = scheduleDraft(scheduleContext(r)!);
  draft.values.sale_start = '2026-11';
  draft.values.construction_start = '2026-11';
  draft.values.construction_end = '2026-12';
  draft.payments = [
    { kind: 'deposit', month: '2026-11', bps: '1000' },
    { kind: 'installment', month: '2026-12', bps: '6000' },
    { kind: 'balance', month: '2027-01', bps: '' },
  ];
  const edited = applySchedule(r, draft, true);
  assert.deepEqual(edited.scenario.receipt_weights, r.scenario.receipt_weights);
  assert.equal(scheduleContext(edited)?.project_schedule?.payments?.[2].bps, null);
  assert.deepEqual(scheduleDraft(scheduleContext(edited)!).payments, draft.payments);
  draft.payments[2].bps = '4000';
  assert.throws(() => applySchedule(r, draft, true), /10,000/);
  draft.payments[2].bps = '3000';
  draft.months.pop();
  assert.throws(() => applySchedule(r, draft, true), /납부 월/);
});

test('explicit bulk zero fills only blank fields in the selected NEW month and preserves prior inputs',()=>{
  const c=scheduleContext(fixture())!; const d=scheduleDraft(c); d.months=periodRange('2026-11','2027-03');
  d.values['2027-02.fees_paid']='123'; d.values['receipt.2027-02']='0.25';
  const before=JSON.stringify(d); const filled=fillNewMonthBlanks(c,d,'2027-02');
  assert.ok(filled.count>0); assert.equal(filled.draft.values['2027-02.fees_paid'],'123');
  assert.equal(filled.draft.values['receipt.2027-02'],'0.25');
  assert.equal(filled.draft.values['2027-02.interest_paid'],'0');
  assert.equal(filled.draft.values['2026-12.fees_paid'],'0');
  assert.equal(filled.draft.values['2027-03.fees_paid'],undefined);
  assert.equal(JSON.stringify(d),before);
  assert.equal(fillNewMonthBlanks(c,filled.draft,'2027-02').count,0);
  assert.throws(()=>fillNewMonthBlanks(c,d,'2027-01'),/새로 추가/);
});


test('management finance fields preserve untouched snapshot and validate numeric changes', () => {
  const r = fixture(); const c = compositionInputs(r)!;
  const before = { finance_input: r, other: { preserved: 0 } };
  const unchanged = { price: String(c.scenario.price_rows[0].price_krw), cost: String(c.scenario.construction_rate_krw_m2 ?? ''), rate: String(c.finance.loan.annual_rate_bps?.value ?? '') };
  assert.deepEqual(applyManagementFinance(before, unchanged), before);
  const changed = applyManagementFinance(before, { ...unchanged, price: '123', rate: '0' });
  const actual = changed.finance_input as ReviewRequest;
  assert.equal(compositionInputs(actual)!.scenario.price_rows[0].price_krw, 123);
  assert.equal(compositionInputs(actual)!.finance.loan.annual_rate_bps?.value, 0);
  assert.deepEqual(actual.budget, r.budget);
  assert.deepEqual((changed as Record<string, unknown>).other, before.other);
  assert.throws(() => applyManagementFinance(before, { ...unchanged, rate: '-1' }), /유효한/);
  assert.throws(() => applyManagementFinance(before, { ...unchanged, price: '9007199254740992' }), /유효한/);
});

test('retainedDurations and addMonthsToYearMonth extract calendar and relative durations independently', () => {
  assert.equal(addMonthsToYearMonth('2026-03', 35), '2029-02');
  const durations = retainedDurations({
    external_evidence: {
      contracts: [
        {
          edition: 'opendart:test', record_id: '20261204800252', receipt_no: '20261204800252',
          source_id: 'opendart:contract-disclosures', source_sha256: 'a'.repeat(64),
          status: 'disclosure_available', issuer: '현대건설', project_name: '압구정3구역',
          publication_date: '2026-12-04', relationship: 'candidate',
          observation: { contract_start_date: '2026-03-01', contract_end_date: '2029-02-28', construction_duration_months: 36 },
        },
        {
          edition: 'opendart:test', record_id: '20261130800436', receipt_no: '20261130800436',
          source_id: 'opendart:contract-disclosures', source_sha256: 'b'.repeat(64),
          status: 'disclosure_available', issuer: 'GS건설', project_name: '송파한양2차',
          publication_date: '2026-11-30', relationship: 'candidate',
          observation: { contract_start_date: null, contract_end_date: null, construction_duration_months: 49 },
        },
      ],
      approvals: [], contract_state: 'available', approval_state: 'missing',
    },
  } as never);
  assert.equal(durations.length, 2);
  assert.deepEqual(durations[0], {
    id: 'opendart:test:20261204800252', issuer: '현대건설', projectName: '압구정3구역',
    relationship: 'candidate', startMonth: '2026-03', endMonth: '2029-02', durationMonths: 36,
  });
  assert.deepEqual(durations[1], {
    id: 'opendart:test:20261130800436', issuer: 'GS건설', projectName: '송파한양2차',
    relationship: 'candidate', startMonth: null, endMonth: null, durationMonths: 49,
  });
});

test('interest_mode transitions from opening_balance_rate to explicit_schedule and tolerates omitted annual_rate_bps', () => {
  const r = fixture();
  const c = scheduleContext(r)!;
  r.finance = {
    ...c.finance,
    loan: { interest_mode: 'opening_balance_rate' },
    schedule: c.finance.schedule.map(row => ({ ...row, interest_paid: null })),
  } as typeof r.finance;
  assert.ok(compositionInputs(r));
  const draft = scheduleDraft(scheduleContext(r)!);
  assert.equal(draft.interestMode, 'opening_balance_rate');
  draft.interestMode = 'explicit_schedule';
  draft.values['2026-11.interest_paid'] = '0';
  draft.values['2026-12.interest_paid'] = '3';
  draft.values['2027-01.interest_paid'] = '2';
  const switched = applySchedule(r, draft, true) as unknown as { finance: { loan: { interest_mode: string }; schedule: Array<{ interest_paid: { value: number } }> } };
  assert.equal(switched.finance.loan.interest_mode, 'explicit_schedule');
  assert.deepEqual(switched.finance.schedule.map(row => row.interest_paid.value), [0, 3, 2]);
  assert.throws(
    () => applySchedule(switched as unknown as typeof r, { ...scheduleDraft(scheduleContext(switched as unknown as typeof r)!), interestMode: 'opening_balance_rate' }, true),
    /선택할 수 없습니다/,
  );
});
