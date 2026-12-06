import assert from 'node:assert/strict';
import test from 'node:test';
import { execFileSync } from 'node:child_process';
import { applySchedule, scheduleContext, scheduleDraft, flowFields } from '../src/features/finance/FinanceScheduleEditor';
import { developmentDraft, developmentRequest } from '../src/features/spatial-studio/development-draft';
import type { ReviewRequest } from '../src/contracts';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import {
  adoptConstructionReference,
  adoptConstructionUnitRate,
  ConstructionPricing,
} from '../src/features/finance/ConstructionPricing';
import { applyConstructionRateInput, pyeongRateToKrwPerM2 } from '../src/features/finance/construction-input';
import { updateInterestAssumption } from '../src/features/finance/FinanceAssumptionForm';

for (const scenario of ['manual', 'catalog'] as const) test(`empty ${scenario} inputs can be explicitly completed and calculated`, () => {
  const setup = scenario === 'manual'
    ? "from services.x1_consumer.factory import build_pipeline\np=build_pipeline('manual',calculate=False)"
    : "from services.review_ui.sources import inspect\nfrom services.review_ui.project_review import build_project,catalog_only_request\ns=inspect('recorded')['response']; s['records']=s['records'][:1]\np=build_project(s,catalog_only_request(s['records'][0]['site_id'],'2026-01-01','test-catalog'))";
  const source = `import json\n${setup}\nprint(json.dumps(p.request))`;
  let r: ReviewRequest = JSON.parse(execFileSync('python',['-B','-c',source],{cwd:'..',encoding:'utf8'}));
  const empty = scheduleDraft(scheduleContext(r)!);
  assert.deepEqual(empty.months, []); assert.equal(empty.values.opening_cash, '');
  assert.throws(() => applySchedule(r, empty, true), /계산 월/);
  const b = developmentDraft(r); const d = structuredClone(b);
  d.area.legal_site_area_m2='10000'; d.bcr='2500'; d.area.other_residential_far_m2='0'; d.area.commercial_far_m2='0';
  d.area.above_grade_excluded_m2='0'; d.area.below_grade_gfa_m2='0'; d.basis='total_gfa_m2'; d.partition='synthetic_assumed';
  d.member='0'; d.rental='0'; d.products=[{id:'A',units:'100',private_m2:'60',common_m2:'30',other_common_m2:'0'}];
  r=developmentRequest(r,b,d); (r.scenario.price_rows as any[])[0].price_krw=1000000000;
  r.scenario.construction_rate_krw_m2='2000000';
  const finance=r.finance as any;
  finance.loan.interest_mode='explicit_schedule';
  finance.loan.annual_rate_bps=updateInterestAssumption(finance.loan.annual_rate_bps,500);
  const base = r.budget.base_evidence as any;
  base.general_sale = { ...base.general_sale, status: 'assumed', vat_basis: 'included', source_ref: 'user-confirmed-general_sale', note: 'test' };
  base.construction = { ...base.construction, status: 'assumed', vat_basis: 'included', source_ref: 'user-confirmed-construction', note: 'test' };
  r.semantic_scope = { version: 'x1-finance-input-1', source_ref: 'user-confirmed', revenue_kinds: {}, cost_finance: { construction: { includes_finance: false, evidence_ref: 'user-confirmed-construction', periods: [], vat_basis: 'included' } } };
  const ctx=scheduleContext(r)!; assert.ok(ctx); const s=scheduleDraft(ctx); s.months=['2027-01'];
  Object.assign(s.values,{opening_cash:'0', 'receipt.2027-01':'1','payment.2027-01':'1'});
  for(const [key] of flowFields) s.values[`2027-01.${key}`]='0';
  r=applySchedule(r,s,true);
  const script=`import json,sys\nfrom services.x1_consumer.comparison import compare\nr=json.load(sys.stdin)\ndef run():\n ${setup.replaceAll('\n','\n ')}\n t=p.view()\n p.edit(p.revision,r)\n m=t['screening_mapping']; m['plan_version']=p.request['plan']['version']\n p.attach_screening(p.revision,t['screening_input'],t['rule_id'],m)\n p.accept(p.execute(p.begin(),p.screening_service))\n return p\np=run(); q=run(); view=p.view(); v=view['result']\ncomparison=compare(view,q.view())\np.edit(p.revision,p.request); stale=p.view()['result']\np.undo(p.revision); undo=p.view()['result']\nprint(json.dumps(dict(status=v['status'],missing=v.get('missing_inputs'),reason=v.get('reason'),support=view['finance_safety']['support'],comparison=comparison['state'],stale=stale,undo=undo)))`;
  const result=JSON.parse(execFileSync('python',['-B','-c',script],{cwd:'..',encoding:'utf8',input:JSON.stringify(r)}));
  assert.equal(result.status,'calculated',JSON.stringify(result));
  assert.equal(result.support,'limited');
  assert.equal(result.comparison,'comparable'); assert.equal(result.stale,null); assert.equal(result.undo,null);
  const observed={value:500,status:'observed',source_ref:'source',as_of:'2024-01-01'};
  assert.deepEqual(updateInterestAssumption(observed,500),observed);
  assert.equal(updateInterestAssumption(observed,0).source_ref,undefined);
});

test('construction adoption retains confirmed scope and refuses incompatible bases', () => {
  const source = `import json\nfrom services.x1_consumer.factory import build_pipeline\nprint(json.dumps(build_pipeline('manual',calculate=False).request))`;
  const request: ReviewRequest = JSON.parse(execFileSync('python',['-B','-c',source],{cwd:'..',encoding:'utf8'}));
  const fact = {field:'construction_contract',label:'컨소시엄 총액',value:'616808000000',unit:'원',document_id:'D1',edition:'v1',reference_date:'2025-01-01',source_url:'https://example.com/report',source_sha256:null,scope:'최초 계약 합계',verification:'derived',kind:'derived',vat_basis:'excluded'} as const;
  const result = adoptConstructionReference(request, { ...fact, classification: 'initial_consortium_total' });
  const value = result.p33_construction_total as any;
  assert.equal(value.value,616808000000); assert.equal(value.status,'assumed'); assert.equal(value.source_ref,fact.source_url);
  assert.equal(JSON.parse(value.note).scope,fact.scope); assert.equal(JSON.parse(value.note).vat_basis,'excluded');
  assert.equal(JSON.parse(value.note).edition,'v1'); assert.equal(value.as_of,fact.reference_date);
  assert.throws(()=>adoptConstructionReference(request,{...fact,unit:'원/평'}));
  assert.throws(()=>adoptConstructionReference(request,{...fact,participation_pct:51}));
  assert.throws(()=>adoptConstructionReference(request,{...fact,vat_basis:'unknown'}));
  assert.equal(request.p33_construction_total,undefined);
});

test('unit-rate adoption preserves unknown VAT/finance by default and calculates when declared', () => {
  assert.equal(pyeongRateToKrwPerM2(7130000), '2156825');
  const source = `import json\nfrom services.x1_consumer.factory import build_pipeline\nprint(json.dumps(build_pipeline('manual',calculate=False).request))`;
  let base: ReviewRequest = JSON.parse(execFileSync('python', ['-B', '-c', source], { cwd: '..', encoding: 'utf8' }));
  const d = structuredClone(developmentDraft(base));
  d.area.legal_site_area_m2 = '10000'; d.bcr = '2500'; d.area.other_residential_far_m2 = '0';
  d.area.commercial_far_m2 = '0'; d.area.above_grade_excluded_m2 = '0'; d.area.below_grade_gfa_m2 = '0';
  d.basis = 'total_gfa_m2'; d.partition = 'synthetic_assumed'; d.member = '0'; d.rental = '0';
  d.products = [{ id: 'A', units: '100', private_m2: '60', common_m2: '30', other_common_m2: '0' }];
  base = developmentRequest(base, developmentDraft(base), d);
  (base.scenario.price_rows as any[])[0].price_krw = 1000000000;
  const baseEvidence = base.budget.base_evidence as Record<string, any>;
  baseEvidence.general_sale = {
    ...baseEvidence.general_sale, status: 'assumed', vat_basis: 'excluded', source_ref: 'user-input-general-sale', note: 'test',
  };

  const financeRow = {
    label: '변경 공사비', value: '7130000', unit: '원/평' as const, version: '32086338',
    date: '2024-10-30', url: 'https://opengov.seoul.go.kr/test', sha256: null, applied: false, status: 'observed' as const,
  };
  // Default adoption preserves unresolved VAT & finance inclusion (never fabricates not_applicable / false)
  const rawAdopted = adoptConstructionUnitRate(base, {
    label: financeRow.label, value: financeRow.value, unit: financeRow.unit,
    version: financeRow.version, referenceDate: financeRow.date, sourceUrl: financeRow.url, status: 'observed',
  });
  assert.equal((rawAdopted.budget.base_evidence as any).construction.vat_basis, 'unknown');
  assert.equal((rawAdopted as any).semantic_scope, undefined);

  // Explicit user-declared VAT & finance exclusion via real Python Session path
  const declared = adoptConstructionUnitRate(base, {
    label: financeRow.label, value: financeRow.value, unit: financeRow.unit,
    version: financeRow.version, referenceDate: financeRow.date, sourceUrl: financeRow.url, status: 'observed',
  }, { vatBasis: 'excluded', includesFinance: false, basis: 'total_gfa_m2' });
  const script = `import json,sys\nfrom services.x1_consumer.factory import build_pipeline\np=build_pipeline('manual',calculate=False)\nt=p.view()\nr=json.load(sys.stdin)\np.edit(p.revision,r)\nm=t['screening_mapping']; m['plan_version']=p.request['plan']['version']\np.attach_screening(p.revision,t['screening_input'],t['rule_id'],m)\np.accept(p.execute(p.begin(),p.screening_service))\nv=p.view()\nprint(json.dumps(dict(status=v['calculation_status'], metrics=v['result']['scoped_metrics'], reason=v['result'].get('semantic_reason'))))`;
  const reply = JSON.parse(execFileSync('python', ['-B', '-c', script], { cwd: '..', encoding: 'utf8', input: JSON.stringify(declared) }));
  assert.equal(reply.status, 'partially_calculated');
  assert.equal(reply.reason, null);
  assert.ok(reply.metrics.cost_before_finance > 0);
  assert.ok(reply.metrics.scoped_margin_before_finance !== undefined);

  // Mutual exclusivity when switching back from manual rate to clear/total preserves unknown VAT if unset
  const cleared = applyConstructionRateInput(declared, { rate: null, vatBasis: 'unknown', includesFinance: null, preserveIncludesFinance: false });
  assert.equal((cleared.budget.base_evidence as any).construction.vat_basis, 'unknown');

  // financeUnitRates preserves observed status and skips estimate rows without promoting to reviewed
  const pricingHtml = renderToStaticMarkup(createElement(ConstructionPricing, {
    request: base, disabled: false, onEdit: () => {},
    project: {
      observations: [],
      finance: [financeRow, { ...financeRow, label: '추정 공사비', value: '8000000', status: 'estimate' as const }],
      unit_types: [],
    } as any,
  }));
  assert.match(pricingHtml, /기록 관측치/);
  assert.doesNotMatch(pricingHtml, /추정 공사비|contract_amendment/);
});
