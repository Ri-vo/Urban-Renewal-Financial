import assert from 'node:assert/strict';
import test from 'node:test';
import { execFileSync } from 'node:child_process';
import { applyAccountInputs } from '../src/features/finance/AccountInputs';
import { applySchedule, scheduleContext, scheduleDraft, flowFields } from '../src/features/finance/FinanceScheduleEditor';
import { developmentDraft, developmentRequest } from '../src/features/spatial-studio/development-draft';
import type { ReviewRequest } from '../src/contracts';
import { adoptConstructionReference } from '../src/features/finance/ConstructionPricing';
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
  const finance=r.finance as any; finance.loan.annual_rate_bps=updateInterestAssumption(finance.loan.annual_rate_bps,500);
  const draft: Record<string,string>={coverage:'declared_complete',commercial:'0','base.construction.classification':'false'};
  for(const k of ['general_sale','commercial','construction']) draft[`base.${k}.vat`]='included';
  for(const side of ['revenues','costs']) for(const k of Object.keys((r.budget as any)[side])) {
    draft[`${side}.${k}.economic_total`]='0'; draft[`${side}.${k}.cash_total`]='0'; draft[`${side}.${k}.vat`]='included';
    draft[`${side}.${k}.classification`]=side==='revenues'?'nonrefundable':'false';
  }
  r=applyAccountInputs(r,draft);
  const preserved = structuredClone(r);
  (preserved.budget as any).revenues.member.economic_total = {value:7,status:'observed',unit:'KRW',source_ref:'source-1',as_of:'2024-01-01'};
  draft['revenues.member.economic_total']='7';
  const preservedAfter = applyAccountInputs(preserved,draft);
  assert.deepEqual((preservedAfter.budget as any).revenues.member.economic_total,(preserved.budget as any).revenues.member.economic_total);
  draft['revenues.member.economic_total']='0';
  const ctx=scheduleContext(r)!; assert.ok(ctx); const s=scheduleDraft(ctx); s.months=['2027-01'];
  Object.assign(s.values,{opening_cash:'0',opening_debt:'0',limit:'0',available_from:'2027-01',maturity:'2027-01', 'receipt.2027-01':'1','payment.2027-01':'1'});
  for(const side of ['revenues','costs']) for(const k of Object.keys((r.budget as any)[side])) s.values[`${side}.${k}.2027-01`]='1';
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
