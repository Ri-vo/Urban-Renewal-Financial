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
    field: 'construction_cost_amendment' as const,
    label: '변경 공사비', value: '7130000', unit: '원/평' as const, version: '32086338',
    date: '2024-10-30', url: 'https://opengov.seoul.go.kr/test', sha256: null, applied: false, status: 'observed' as const,
  };
  // Default adoption preserves unresolved VAT & finance inclusion (never fabricates not_applicable / false)
  const rawAdopted = adoptConstructionUnitRate(base, {
    field: financeRow.field,
    label: financeRow.label, value: financeRow.value, unit: financeRow.unit,
    version: financeRow.version, referenceDate: financeRow.date, sourceUrl: financeRow.url, status: 'observed' as const,
  });
  assert.equal((rawAdopted.budget.base_evidence as any).construction.vat_basis, 'unknown');
  assert.equal((rawAdopted as any).semantic_scope, undefined);

  // Explicit user-declared VAT & finance exclusion via real Python Session path
  const declared = adoptConstructionUnitRate(base, {
    field: financeRow.field,
    label: financeRow.label, value: financeRow.value, unit: financeRow.unit,
    version: financeRow.version, referenceDate: financeRow.date, sourceUrl: financeRow.url, status: 'observed' as const,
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

test('PR B: sequential source adoption prevents carryover, preserves provenance, and explicit null clears basis area', async () => {
  const { Finance, FinanceSafetyDisclosure } = await import('../src/features/finance/FinanceResults');
  const { ScenarioComparison } = await import('../src/features/scenario-comparison/ScenarioComparison');
  const { StressControls, StressResult } = await import('../src/features/fixed-stress/FixedStress');
  const { RiskWorkspace, isRiskGoalSupported } = await import('../src/features/risk/RiskWorkspace');
  const { isValidReverseRule, percentageFraction, ratioMetric, serializeReverseTargets } = await import('../src/features/risk/ReverseUnderwriting');
  const { sessionSchema } = await import('../src/contracts');

  const source = `import json\nfrom services.x1_consumer.factory import build_pipeline\nprint(json.dumps(build_pipeline('manual',calculate=False).request))`;
  let base: ReviewRequest = JSON.parse(execFileSync('python', ['-B', '-c', source], { cwd: '..', encoding: 'utf8' }));
  const d = structuredClone(developmentDraft(base));
  d.area.legal_site_area_m2 = '10000'; d.bcr = '2500'; d.area.other_residential_far_m2 = '0';
  d.area.commercial_far_m2 = '0'; d.area.above_grade_excluded_m2 = '0'; d.area.below_grade_gfa_m2 = '0';
  d.basis = 'explicit'; d.partition = 'synthetic_assumed'; d.member = '0'; d.rental = '0';
  d.products = [{ id: 'A', units: '100', private_m2: '60', common_m2: '30', other_common_m2: '0' }];
  base = developmentRequest(base, developmentDraft(base), d);

  const sourceA = {
    label: '최초 계약 단가', value: '6000000', unit: '원/평' as const,
    document_id: 'DOC-A', edition: 'v1', reference_date: '2024-01-15',
    source_url: 'https://example.com/doc-a.pdf', source_sha256: null,
    field: 'construction_contract' as const, kind: 'initial_contract' as const,
    verification: 'derived' as const, scope: '계약 단가', vat_basis: 'excluded' as const,
  };
  const sourceB = {
    field: 'construction_cost_amendment' as const,
    label: '변경 추정 단가', value: '7500000', unit: '원/평' as const,
    version: 'DOC-B', referenceDate: '2025-02-20',
    sourceUrl: 'https://example.com/doc-b.pdf', status: 'observed' as const,
  };

  // 1) Adopt sourceA with declared VAT & finance exclusion
  const adoptedA = adoptConstructionUnitRate(base, sourceA, {
    vatBasis: 'excluded', includesFinance: false, basis: 'explicit', basisAreaM2: '9000',
  });
  assert.equal((adoptedA.budget.base_evidence as any).construction.source_ref, sourceA.source_url);
  assert.equal((adoptedA.budget.base_evidence as any).construction.vat_basis, 'excluded');
  assert.equal((adoptedA as any).semantic_scope.cost_finance.construction.includes_finance, false);
  assert.equal(adoptedA.plan.construction_basis_area_m2, '9000');

  // 2) Adopt different sourceB (unresolved VAT & finance) -> must NOT inherit excluded/false from sourceA
  const adoptedB = adoptConstructionUnitRate(adoptedA, sourceB);
  const evB = (adoptedB.budget.base_evidence as any).construction;
  assert.equal(evB.source_ref, sourceB.sourceUrl);
  assert.equal(evB.as_of, sourceB.referenceDate);
  assert.equal(evB.vat_basis, 'unknown');
  assert.equal((adoptedB as any).semantic_scope.cost_finance.construction.includes_finance, null);
  assert.doesNotMatch(String(evB.note), /DOC-A/);

  // 3) Update VAT/finance & basis area without changing unit rate -> sourceB provenance preserved
  const confirmedB = applyConstructionRateInput(adoptedB, {
    vatBasis: 'included', includesFinance: false, preserveIncludesFinance: false,
    basis: 'explicit', basisAreaM2: '9500',
    sourceRef: evB.source_ref, asOf: evB.as_of, note: evB.note,
  });
  assert.equal((confirmedB.budget.base_evidence as any).construction.source_ref, sourceB.sourceUrl);
  assert.equal((confirmedB.budget.base_evidence as any).construction.as_of, sourceB.referenceDate);
  assert.equal((confirmedB.budget.base_evidence as any).construction.note, evB.note);
  assert.equal((confirmedB.budget.base_evidence as any).construction.vat_basis, 'included');
  assert.equal(confirmedB.plan.construction_basis_area_m2, '9500');

  // 4) Explicitly clear basisAreaM2 with null -> must NOT restore previous 9500
  const clearedBasis = applyConstructionRateInput(confirmedB, { basis: 'explicit', basisAreaM2: null });
  assert.equal(clearedBasis.plan.construction_basis_area_m2, null);

  // 5) Keep basis area when basisAreaM2 is undefined (and preserve adopted source date when only assumptions/basis change)
  const keptBasis = applyConstructionRateInput(confirmedB, { basis: 'explicit' });
  assert.equal(keptBasis.plan.construction_basis_area_m2, '9500');
  assert.equal((keptBasis.budget.base_evidence as any).construction.as_of, sourceB.referenceDate);

  // 6) Manual unit rate change -> replaces adopted sourceB provenance and updates as_of date
  const manualEdited = applyConstructionRateInput(confirmedB, {
    rate: '2500000', sourceRef: 'user-input-construction', note: '사용자 직접 단가',
  });
  assert.equal((manualEdited.budget.base_evidence as any).construction.source_ref, 'user-input-construction');
  assert.equal((manualEdited.budget.base_evidence as any).construction.note, '사용자 직접 단가');
  assert.equal((manualEdited.budget.base_evidence as any).construction.as_of, new Date().toISOString().slice(0, 10));

  // 7) UI guidance & downstream components on partial runs from real backend SessionStore
  const hash = 'a'.repeat(64);
  const pyScript = `import json,sys\nfrom services.x1_consumer.api import decimal_json\nfrom services.x1_consumer.factory import build_pipeline\np=build_pipeline('manual',calculate=False)\nt=p.view()\nr=json.load(sys.stdin)\np.edit(p.revision,r)\nm=dict(t['screening_mapping'],plan_version=p.request['plan']['version'])\np.attach_screening(p.revision,t['screening_input'],t['rule_id'],m)\np.accept(p.execute(p.begin(),p.screening_service))\nprint(json.dumps({'session_id':'prb-test','event_version':1,'view':p.view()},default=decimal_json))`;
  const partialSession = sessionSchema.parse(JSON.parse(execFileSync('python', ['-B', '-c', pyScript], {
    cwd: '..', encoding: 'utf8', input: JSON.stringify(confirmedB),
  })));
  assert.equal(partialSession.view.calculation_status, 'partially_calculated');
  assert.ok((partialSession.view.result?.scoped_metrics as Record<string, unknown> | undefined)?.cost_before_finance);

  const cashflowHtml = renderToStaticMarkup(createElement(Finance, { session: partialSession, mode: 'cashflow', onScheduleEdit: () => {} }));
  assert.match(cashflowHtml, /월별 자금수지 미산정 사유 및 구분/);
  assert.match(cashflowHtml, /수납·지급·금융비용 일정 입력/);
  assert.doesNotMatch(cashflowHtml, /general_sale\.weights|opening_cash/);

  const comparisonPreHtml = renderToStaticMarkup(createElement(ScenarioComparison, {
    comparison: null, baseline: null, alternative: partialSession, baselineConfigured: true, ready: true, onCompare: () => {},
  }));
  assert.match(comparisonPreHtml, /기준 입력 설정됨 · 비교 실행 시 산정/);
  assert.doesNotMatch(comparisonPreHtml, /유효한 현재 비교에 사용할 산정 결과가 필요합니다/);

  const stressHtml = renderToStaticMarkup(createElement(StressControls, {
    session: partialSession, value: { state: 'idle', reply: null }, execute: () => {}, check: () => {},
    canCheck: false, enabled: true, baselineRunId: null,
  }));
  assert.match(stressHtml, /공사비 단독 충격/);

  const disabledStressHtml = renderToStaticMarkup(createElement(StressControls, {
    session: null, value: { state: 'idle', reply: null }, execute: () => {}, check: () => {},
    canCheck: false, enabled: false, baselineRunId: null,
  })) + renderToStaticMarkup(createElement(StressResult, {
    value: { state: 'idle', reply: null },
    blockReason: '먼저 상단에서 사업수지 산정(또는 재산정)을 실행해 기준 결과를 만드세요.',
  }));
  assert.match(disabledStressHtml, /먼저 상단에서 사업수지 산정/);

  // Initial / partial finance states must not render error (.bad) styling
  const partialDisclosureHtml = renderToStaticMarkup(createElement(FinanceSafetyDisclosure, {
    session: partialSession, current: true,
  }));
  assert.match(partialDisclosureHtml, /class="cv-note-sand">금융 지원 범위 · 확인된 항목만 부분 범위로 계산/);
  assert.doesNotMatch(partialDisclosureHtml, /class="bad">/);
  const initialSession = structuredClone(partialSession);
  initialSession.view.result = null;
  initialSession.view.calculation_status = 'not_yet_calculated';
  initialSession.view.finance_safety = {
    ...partialSession.view.finance_safety,
    support: 'not_calculable',
    calculation_status: 'not_yet_calculated',
    reason: 'not_yet_calculated',
  };
  const initialDisclosureHtml = renderToStaticMarkup(createElement(FinanceSafetyDisclosure, {
    session: initialSession, current: true,
  }));
  assert.match(initialDisclosureHtml, /class="cv-note-sand">금융 지원 범위 · 초기 검토 상태 · 산정 전/);
  assert.doesNotMatch(initialDisclosureHtml, /class="bad">/);
  const errorDisclosureSession = structuredClone(initialSession);
  errorDisclosureSession.view.finance_safety.reason = 'finance_cost_scope_unresolved';
  const errorDisclosureHtml = renderToStaticMarkup(createElement(FinanceSafetyDisclosure, {
    session: errorDisclosureSession, current: true,
  }));
  assert.match(errorDisclosureHtml, /class="bad">금융 지원 범위/);

  // RiskWorkspace goal availability follows metric-level calculation prerequisites
  const partialAfterFinanceSession = structuredClone(partialSession);
  if (partialAfterFinanceSession.view.result && partialAfterFinanceSession.view.result.status === 'blocked_missing_inputs') {
    (partialAfterFinanceSession.view.result.scoped_metrics as Record<string, unknown>).scoped_margin_after_finance = 120000000;
  }
  assert.equal(isRiskGoalSupported(partialAfterFinanceSession.view.result, 'scoped_margin_after_finance'), true);
  assert.equal(isRiskGoalSupported(partialAfterFinanceSession.view.result, 'maximum_cash_deficit'), false);
  const { act, create } = await import('react-test-renderer');
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  const partialBaselineApi = new Proxy({
    riskBaseline: async () => ({
      run: {
        binding: partialAfterFinanceSession.view.result!.binding,
        mapping: partialAfterFinanceSession.view.mapping,
        comparison_basis: { coverage: 'partial', interest_mode: 'explicit_schedule' },
      },
    }),
  }, { get: (target: any, key) => target[key] ?? (async () => ({ items: [], total: 0 })) });
  let riskTree: any;
  await act(async () => {
    riskTree = create(createElement(RiskWorkspace, { api: partialBaselineApi, session: partialAfterFinanceSession }));
  });
  const optionNodes = riskTree.root.findAllByType('option');
  const marginOpt = optionNodes.find((n: any) => n.props.value === 'scoped_margin_after_finance');
  const deficitOpt = optionNodes.find((n: any) => n.props.value === 'maximum_cash_deficit');
  assert.equal(Boolean(marginOpt?.props.disabled), false);
  assert.equal(Boolean(deficitOpt?.props.disabled), true);

  const riskHtml = renderToStaticMarkup(createElement(RiskWorkspace, {
    api: {} as any, session: null,
  }));
  assert.match(riskHtml, /민감도 분석을 실행하려면 먼저 상단에서 사업수지를 산정/);

  // ReverseUnderwriting schema and ratio targets (construction_cost_coverage_ratio & construction_and_financing_cost_coverage_ratio)
  const { reverseBaselineSchema } = await import('../src/features/risk/reverse-contract');
  assert.ok(reverseBaselineSchema.safeParse({
    baseline: { session_id: 's', event_version: 0, run_id: hash, run: { binding: partialSession.view.result!.binding, mapping: partialSession.view.mapping, revision: 1, request_sequence: 1, source_snapshot: hash, source_mode: 'mock', comparison_basis: { currency: 'KRW', periods: [], plan_id: 'p', scenario_id: 's', reference_date: '2025-01-01', model: 'm', contract: 'c', scope_note: 'n', quantity_definition: {}, base_definitions: {}, stream_definitions: { revenues: {}, costs: {} }, interest_mode: 'explicit_schedule', coverage: 'partial', semantic_scope: null } } },
    variables: { construction_rate_krw_m2: '2268671' },
    rows: [{ id: 'R1', value: null, units: null }],
    current: { metrics: { closing_cash: null, cost_before_finance: '21552375000' }, binding: {}, periods: [] },
    coverage: 'partial', assumptions: 'partial', provenance: {},
  }).success);
  assert.equal(ratioMetric('construction_cost_coverage_ratio'), true);
  assert.equal(ratioMetric('construction_and_financing_cost_coverage_ratio'), true);
  assert.equal(ratioMetric('closing_cash'), false);
  const ratioRules = [
    { metric: 'construction_cost_coverage_ratio', op: '>=', value: percentageFraction('12.5'), percentDraft: '12.5' },
    { metric: 'construction_and_financing_cost_coverage_ratio', op: '>=', value: percentageFraction('20'), percentDraft: '20' },
  ];
  assert.ok(ratioRules.every(isValidReverseRule));
  assert.deepEqual(serializeReverseTargets(ratioRules), [
    { metric: 'construction_cost_coverage_ratio', op: '>=', value: { numerator: '1', denominator: '8' } },
    { metric: 'construction_and_financing_cost_coverage_ratio', op: '>=', value: { numerator: '1', denominator: '5' } },
  ]);
});
