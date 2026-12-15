import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import test from 'node:test';
import { renderToStaticMarkup } from 'react-dom/server';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { AxReportChart } from '../src/features/ax-review/AxReportChart';
import { sessionSchema } from '../src/contracts';
import { IntegratedReportSection } from '../src/features/ax-review/IntegratedReportSection';
import { AxDisplayValue, FactGrid, KpiGrid } from '../src/features/ax-review/AxWorkspacePane';
import { comparisonNumber, constructionAreaNote, displayNumber, indicator, reportNumeric } from '../src/features/ax-review/report-presentation';
import { reportSchema, axExecutionSchema } from '../src/features/ax-review/live-contract';

const originalFetch = globalThis.fetch;
let axFetch = originalFetch;
globalThis.fetch = (...args) => axFetch(...args);
const { DiscoveryTable, ReportTable, WorkingDocument } = await import('../src/features/ax-review/LiveAxReviewWorkspace');

test('legal evidence shows a bound summary or a bounded excerpt and keeps the source', () => {
  const title = '서울특별시 도시계획 조례';
  const original = `${title}\n해당 요건을 충족하는 경우 250% 이하.\n${title}\n${'추가 조건 '.repeat(60)}마지막 원문`;
  const render = (summary?: string) => renderToStaticMarkup(<ReportTable table={{
    id: 'legal_evidence', title: '법률 근거', rows: [{
      title, text: original, effective_date: '2026-01-02', reference_date: '2026-02-01',
      source_kind: 'municipal_plan_reference', source_url: 'https://example.org/plan.pdf#page=2',
      locator: 'PDF page 2', ...(summary ? { legal_summary: summary } : {}),
    }],
  }} />);
  for (const html of [render('요건 충족 시 250% 이하'), render()]) {
    assert.match(html, /법적 근거.*핵심 내용.*원문 위치.*원문/);
    assert.match(html, /시행일 2026-01-02.*자료 기준일 2026-02-01/);
    assert.match(html, /행정계획/);
    assert.match(html, /PDF page 2/);
    assert.match(html, /plan\.pdf#page=2/);
    assert.match(html, /<details><summary>원문 보기<\/summary><pre>[\s\S]*마지막 원문/);
  }
  assert.match(render('요건 충족 시 250% 이하'), /<td>요건 충족 시 250% 이하<\/td>/);
  assert.match(render(), /<td>[^<]{1,160}…<\/td>/);
});
globalThis.fetch = originalFetch;

const program = `
import json
from services.x1_consumer.sessions import SessionStore
from tests.test_p33_product import fixture
store = SessionStore(fixture)
session = store.create('gocheok')
ref = store.reverse.baseline(session['session_id'])['baseline']
print(json.dumps(dict(session=session, baseline=ref), default=str))
`;
const raw = JSON.parse(execFileSync('python', ['-B', '-c', program], { cwd: '..', encoding: 'utf8' }));
const session = sessionSchema.parse(raw.session);
const hash = 'a'.repeat(64);
const context = 'b'.repeat(32);
const binding = {
  session_id: session.session_id, event_version: session.event_version,
  revision: session.view.revision, source_snapshot: session.view.snapshot_id,
};
const approval = { baseline: raw.baseline, operation_id: 'ax-test', candidate_hash: hash };
const candidate = { id: 'alternative_2', title: '대안', rows: [{ alternative: 123 }], approval };
const question = (query_id: string, status = 'needs_clarification') =>
  ({ query_id, query: query_id, status, clarification: '조건을 확인해 주세요' });
const result = (operation_id: string) => ({
  schema_version: 'ax-composite-1', operation_id, context_ref: context,
  status: 'partial', binding, review: null,
  results: [question('q1'), question('q2'), {
    query_id: 'q3', query: '경제조건', status: 'supported', result: { approval }, tables: [candidate],
  }],
});

test('AX parses a concrete P33 root and table approval, and rejects invalid operation references', () => {
  const reply = result('first');
  assert.deepEqual(axExecutionSchema.parse(reply).results[2].tables[0].approval, approval);
  assert.equal(axExecutionSchema.safeParse({
    ...reply, results: [{ ...reply.results[2], result: { approval: { ...approval, operation_id: '' } } }],
  }).success, false);
});

test('AX accepts expected report tables with omitted or null notes', () => {
  const report = {
    title: '예상 사업안',
    tables: ['development_schedule', 'development_housing_mix', 'development_sale_price']
      .map(id => ({ id, title: id, rows: [{ scope: 'expected_report', value: 100 }], note: null })),
    sections: [], charts: [],
  };
  const reply = { ...result('expected-review'), results: [{
    query_id: 'q1', query: '예상 사업안', path: 'review', status: 'supported',
    result: { report }, tables: [],
  }], review: { report, snapshot: { snapshot_hash: hash,
    binding: { ...binding, site_id: session.view.mapping.plan_site_id }, sections: {} } } };
  const parsed = axExecutionSchema.parse(reply);
  assert.equal(parsed.review?.report.tables[0].note, null);
  assert.equal(parsed.review?.report.tables[0].rows[0].value, 100);
  assert.equal(reportSchema.safeParse({ ...report, tables: [
    { id: 't', title: 't', rows: [] },
    { id: 't2', title: 't2', rows: [], note: '근거' },
  ] }).success, true);
  assert.equal(reportSchema.safeParse({ ...report, tables: [
    { id: 't', title: 't', rows: [], note: 123 },
  ] }).success, false);
});

test('continuation preserves dismissal and applies the exact table candidate only after confirmation', async () => {
  let applyCalls = 0;
  let continuation = false;
  let serverSession = session;
  try {
    axFetch = async (path, options) => {
      if (String(path).endsWith('/reverse/apply')) {
        applyCalls += 1;
        assert.deepEqual(JSON.parse(String(options?.body)), { ...approval, confirmed: true });
        return Response.json({ ...session, session_id: 'c'.repeat(32) });
      }
      if (String(path).endsWith('/execute')) {
        const request = JSON.parse(String(options?.body));
        const reply = result(request.operation_id);
        if (request.answer_to) {
          assert.equal(request.answer_to, 'q2');
          assert.equal(request.context_ref, context);
          continuation = true;
          reply.results[1] = question('q2', 'supported');
        }
        return Response.json(reply);
      }
      return Response.json(serverSession);
    };
    const store = await import('../src/features/ax-review/ax-session-store');
    const { view } = session;
    const id = store.startAxReview({ id: 'controlled', name: '고척 검산', subtitle: '', isDemo: false }, '', 'controlled', async () => ({
      siteId: view.mapping.site_id, snapshot: view.snapshot_id, existing: session,
    }));
    await store.executeAxTurn(id, '질의');
    store.dismissAxQuestion(id, 'q1');
    await store.executeAxTurn(id, '답변', 'q2');
    assert.equal(continuation, true);
    assert.deepEqual(store.liveAxReview(id)?.dismissed, ['q1']);
    const task = store.liveAxReview(id)!.execution!.results[2];
    const table = task.tables[0];
    globalThis.window = { confirm: () => false } as Window & typeof globalThis;
    await store.applyAxAlternative(id, task, table);
    assert.equal(applyCalls, 0);
    globalThis.window.confirm = () => true;
    await store.applyAxAlternative(id, task, { ...table });
    assert.equal(applyCalls, 0);
    await store.applyAxAlternative(id, task, table);
    assert.equal(applyCalls, 1);
    assert.equal(store.liveAxReview(id)?.alternative?.session_id, 'c'.repeat(32));
    assert.equal(store.liveAxReview(id)?.session?.session_id, session.session_id);
    await store.executeAxTurn(id, '새 요청');
    assert.equal(store.liveAxReview(id)?.dismissed, undefined);

    const { openAxSession } = await import('../src/features/ax-review/live-session');
    const target = { siteId: view.mapping.site_id, snapshot: view.snapshot_id, existing: session };
    serverSession = { ...session, event_version: session.event_version + 1,
      view: { ...view, request_sequence: view.request_sequence + 1 } };
    assert.equal((await openAxSession(target, true)).event_version, serverSession.event_version);
    serverSession = { ...serverSession, view: { ...serverSession.view, request: {
      ...view.request, budget: { ...view.request.budget, scope_note: '변경된 비용 조건' },
    } } };
    await assert.rejects(openAxSession(target, true), { kind: 'binding_mismatch', status: 409 });
  } finally {
    axFetch = originalFetch;
    Reflect.deleteProperty(globalThis, 'window');
  }
});

test('the structured cash-deficit series plots calendar months and returned values', () => {
  const html = renderToStaticMarkup(<AxReportChart chart={{
    id: 'current_cash_deficit', title: '기준안 월별 자금부족액', table_id: 'current_economics',
    kind: 'line', x_unit: 'month', y_unit: 'KRW', points: [{ x: '2027-04', y: '123456789' }],
  }} />);
  assert.match(html, /산정 월/);
  assert.match(html, /2027-04 · 1.2억 원/);
});

test('session Extension results keep the Standard report and accept an unbound blocked document', async () => {
  const store = await import('../src/features/ax-review/ax-session-store');
  const { view } = session;
  const id = store.startAxReview({ id: 'extension', name: '사업지', subtitle: '', isDemo: false }, '', 'extension', async () => ({
    siteId: view.mapping.site_id, snapshot: view.snapshot_id, existing: session,
  }));
  const report = { title: '통합 검토', tables: [], sections: [], charts: [] };
  const review = { report, snapshot: { snapshot_hash: hash, binding: { ...binding, site_id: view.mapping.plan_site_id }, sections: {} } };
  const draft = { schema_version: 'ax-working-document-1', title: '조합 면담 자료', draft: true, reference_date: '2026-12-14', note: '검토용' };
  const table = (name: string) => ({ id: name, title: name, rows: [{ value: 1 }], display_columns: [{ key: 'value', label: '값' }] });
  const returned = ['cohort_statistics', 'economic_search_candidates', 'precedent_cases', 'exception_obligations', 'document_design'];
  try {
    axFetch = async (path, options) => {
      if (!String(path).endsWith('/execute')) return Response.json(session);
      assert.equal(String(path), `/api/ax/sessions/${session.session_id}/execute`);
      const request = JSON.parse(String(options?.body));
      assert.equal(request.query_mode, 'composite');
      const base = { ...result(request.operation_id), review, status: 'supported', results: [] };
      if (request.message === '문서 먼저') return Response.json({ ...base, review: null, context_ref: null,
        status: 'blocked', results: [question('q1', 'blocked')] });
      if (request.message === '통합 검토') return Response.json(base);
      assert.equal(request.context_ref, context);
      return Response.json({ ...base, status: 'partial', results: [
        ...returned.map((key, i) => ({ query_id: `q${i + 1}`, query: key, status: 'partial',
          result: key.startsWith('document_') ? { document: draft } : {}, tables: [table(key)] })),
        { query_id: 'q6', query: '미지원 요청', status: 'unsupported' },
        { query_id: 'q7', query: '실패한 요청', status: 'failed' },
      ] });
    };
    await store.executeAxTurn(id, '문서 먼저');
    assert.equal(store.liveAxReview(id)?.execution?.context_ref, null);
    assert.equal(store.liveAxReview(id)?.problem, undefined);
    await store.executeAxTurn(id, '통합 검토');
    await store.executeAxTurn(id, '추가 검토');
    const state = store.liveAxReview(id)!;
    assert.deepEqual(state.execution?.review?.report, report);
    assert.deepEqual(state.standalone?.flatMap(item => item.tables.map(t => t.id)), returned);
    assert.deepEqual(state.standalone?.at(-1)?.document, draft);
    assert.deepEqual(state.turns.at(-1)?.progress?.slice(-2).map(item => item.note), ['지원 범위 외', '실행 실패']);
    axFetch = async (path, options) => {
      assert.equal(String(path), '/api/ax/execute');
      const { operation_id } = JSON.parse(String(options?.body));
      return Response.json({ operation_id, path: 'compare_projects', status: 'partial', tables: [table('comparison')] });
    };
    await store.executeGlobalAxTurn(id, '선택한 사업지 비교', {
      intent: { path: 'compare_projects', projects: [{ catalog_id: 'catalog:1' }, { catalog_id: 'catalog:2' }] },
    });
    assert.equal(store.liveAxReview(id)?.execution, state.execution);
    assert.equal(store.liveAxReview(id)?.standalone?.at(-1)?.tables[0].id, 'comparison');
  } finally {
    axFetch = originalFetch;
  }
});

test('global AX discovery, explicit candidate selection and reassessment send only global requests', async () => {
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  const store = await import('../src/features/ax-review/ax-session-store');
  const selectedIds = ['catalog:1', 'catalog:2'];
  const table = { id: 'discovery_candidates', title: '탐색 후보', rows:
    selectedIds.map((catalog_id, i) => ({ catalog_id, project_name: `사업지 ${i + 1}` })),
    display_columns: [{ key: 'project_name', label: '사업명' }] };
  const calls: unknown[] = [];
  let renderer: ReactTestRenderer | undefined;
  try {
    axFetch = async (path, options) => {
      assert.equal(String(path), '/api/ax/execute');
      const { operation_id, ...query } = JSON.parse(String(options?.body));
      calls.push(query);
      return Response.json({ operation_id, path: query.intent?.path ?? 'discover', status: 'partial', reason: 'partial_test_evidence', tables: [table] });
    };
    const message = '서울 재건축 탐색';
    const id = store.startGlobalAxReview(null, message, { message });
    await store.executeAxTurn(id, message);
    assert.equal(store.liveAxReview(id)?.session, undefined);
    assert.equal(store.liveAxReview(id)?.execution, undefined);
    assert.deepEqual(store.liveAxReview(id)?.standalone?.[0].tables, [table]);
    assert.match(store.liveAxReview(id)?.turns.at(-1)?.boundaryNote ?? '', /partial_test_evidence/);
    let comparison: Promise<void> | undefined;
    await act(async () => {
      renderer = create(<DiscoveryTable table={table} busy={false} onCompare={ids => {
        comparison = store.executeGlobalAxTurn(id, '후보 비교', {
          intent: { path: 'compare_projects', projects: ids.map(catalog_id => ({ catalog_id })) },
        });
      }} />);
    });
    const compare = renderer!.root.findByType('button');
    assert.equal(compare.props.disabled, true);
    for (const checkbox of renderer!.root.findAllByType('input')) await act(async () => checkbox.props.onChange());
    assert.equal(compare.props.disabled, false);
    await act(async () => { compare.props.onClick(); await comparison; });
    const intent = { path: 'reassess', project_id: '5'.repeat(32) } as const;
    const reassessId = store.startGlobalAxReview(null, '등록 사업 재검토', { intent });
    await store.executeGlobalAxTurn(reassessId, '등록 사업 재검토', { intent });
    await store.executeAxTurn(reassessId, '공사비 변경 근거를 알려줘');
    assert.equal(store.liveAxReview(reassessId)?.globalMode, 'reassess');
    assert.deepEqual(calls, [{ message }, { intent: { path: 'compare_projects', projects: selectedIds.map(catalog_id => ({ catalog_id })) } }, { intent }]);
  } finally {
    axFetch = originalFetch;
    if (renderer) await act(async () => renderer!.unmount());
  }
});

test('document workspace renders and copies draft metadata, evidence and values', async () => {
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  const navigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  let copied = '';
  let renderer: ReactTestRenderer | undefined;
  try {
    Object.defineProperty(globalThis, 'navigator', { configurable: true, value: {
      clipboard: { writeText: async (value: string) => { copied = value; } },
    } });
    const props = { document: { title: '수주 검토서', project_name: '사업지', reference_date: '2026-12-14', note: '검토용' },
      tables: [{ id: 'evidence', title: '확인 자료', rows: [{ value: 700, source_url: 'https://example.com/evidence' }],
        display_columns: [{ key: 'value', label: '관측값' }, { key: 'source_url', label: '근거' }] }] };
    const markup = renderToStaticMarkup(<WorkingDocument {...props} />);
    assert.match(markup, /수주 검토서 · 초안 · 사업지 · 2026-12-14/);
    assert.match(markup, /href="https:\/\/example.com\/evidence"/);
    await act(async () => { renderer = create(<WorkingDocument {...props} />); });
    await act(async () => renderer!.root.findByType('button').props.onClick());
    assert.match(copied, /관측값\t근거\n700\thttps:\/\/example.com\/evidence/);
  } finally {
    if (navigator) Object.defineProperty(globalThis, 'navigator', navigator);
    else Reflect.deleteProperty(globalThis, 'navigator');
    if (renderer) await act(async () => renderer!.unmount());
  }
});


test('integrated presentation preserves missing indicators, zero values and source sample metadata', () => {
  const report = reportSchema.parse({
    title: '테스트', charts: [],
    sections: [
      { id: 'profile', title: '사업 규모 및 현황', table_ids: ['project_profile'] },
      { id: 'market', title: '분양시장', table_ids: ['market_transactions'] },
    ],
    tables: [
      { id: 'project_profile', title: '사업지', rows: [{ field: 'project_name', value: '검토 사업지' },
        { field: '현 사업추진단계', value: '7)착공' }] },
      { id: 'current_economics', title: '사업수지', rows: [
        { metric: 'maximum_cash_deficit', value: '0', unit: 'KRW', status: 'supported' },
      ] },
      { id: 'market_transactions', title: '실거래 사례', period: ['2026-01-01', '2026-12-01'],
        sample: { transaction_weighted_krw_per_exclusive_m2: { q1: 500, median: 600, q3: 900 }, transaction_count: 277 },
        rows: Array.from({ length: 8 }, (_, index) => ({ price_krw: index })),
      },
    ],
  });
  const render = (section: typeof report.sections[number]) => renderToStaticMarkup(<IntegratedReportSection
    report={report} section={section} stale={id => id === 'economics'}
    renderTable={table => <span>{table.rows.length}행</span>} />);
  assert.match(render(report.sections[0]), /검토 사업지/);
  assert.match(render(report.sections[0]), /7\)착공/);
  assert.match(render(report.sections[0]), /0원/);
  assert.match(render(report.sections[0]), /미산정/);
  assert.match(render(report.sections[0]), /재확인 필요/);
  const market = render(report.sections[1]);
  assert.match(market, /277건/);
  assert.match(market, /left:30%/);
  assert.match(market, /5행/);
  assert.match(market, /<details>.*8행/);
  assert.equal(indicator('표시', { value: 0, unit: 'KRW', status: 'not_applicable' }).value, '해당 없음');
  assert.equal(indicator('표시', { value: '3.25', unit: 'annual_percent', status: 'reference_only' }).value, '3.25% · 참고');
});

test('integrated presentation retains PF evidence and limits available area-price comparisons', () => {
  const report = reportSchema.parse({
    title: '테스트', charts: [], sections: [
      { id: 'market', title: '분양시장', table_ids: ['market_age_area', 'market_area_supply'] },
      { id: 'financing', title: '외부 경제환경 및 PF', table_ids: ['pf_rates'] },
    ], tables: [
      { id: 'market_age_area', title: '면적별 가격', rows: [
        { old_median_krw: null, new_median_krw: null },
        ...Array.from({ length: 6 }, (_, i) => ({ old_median_krw: i + 100 })),
      ] },
      { id: 'market_area_supply', title: '면적별 공급', rows: [{ public_sale_units: 10 }] },
      { id: 'pf_rates', title: 'PF 근거', rows: [
        { observation: { unit: 'percent', value: '3.25' }, validation: { state: 'reference' } },
        { conflicting: true, observation: { unit: 'percent', value: null, conflicting_value: '4.5' } },
        { superseded: true, observation: { unit: 'percent', value: '5' } },
      ] },
    ],
  });
  const render = (section: typeof report.sections[number]) => renderToStaticMarkup(<IntegratedReportSection
    report={report} section={section} stale={() => false}
    renderTable={table => <span>{table.id}:{table.rows.length}:{table.rows.map(row => row.display_status ?? '').join(',')}</span>} />);
  const market = render(report.sections[0]);
  assert.match(market, /market_age_area:5:/);
  assert.match(market, /market_area_supply:1:/);
  assert.match(market, /<details>.*market_age_area:7:/);
  const pf = render(report.sections[1]);
  assert.match(pf, /pf_rate_references:1:참고/);
  assert.match(pf, /<details>.*pf_rates:3:참고,상충 자료,정정 공시 확인 필요/);
  assert.match(renderToStaticMarkup(<IntegratedReportSection report={report} section={report.sections[1]} stale={() => false}
    renderTable={table => <span>{table.rows.map(row => String(row.original_evidence ?? '')).join('')}</span>} />), /conflicting_value/);
});

test('primary report columns and comparison groups preserve returned scope and details', () => {
  const report = reportSchema.parse({
    title: '테스트', charts: [], sections: [
      { id: 'market', title: '분양시장', table_ids: ['market_transactions'] },
      { id: 'economics', title: '경제조건', table_ids: ['bilateral_economics'] },
    ], tables: [
      { id: 'market_transactions', title: '거래 사례', rows: [
        { name: '단지 A', price_krw: 100000000, display_reason: '일부 표본', revision: 2 },
      ], display_columns: [{ key: 'price_krw', label: '가격' }, { key: 'revision', label: '판본' },
        { key: 'display_reason', label: '산정 제한' }] },
      { id: 'bilateral_economics', title: '대안 비교', note: '시공사 이익 아님', rows: [
        { alternative_id: 'a', alternative_title: '개발 대안', metric: 'revenue', display_label: '일반분양 수입', baseline: '100000000', alternative: '200000000', delta: '100000000', unit: 'KRW' },
        { alternative_id: 'b', alternative_title: '비용 변동', metric: 'finance_cost', display_label: '금융비용', baseline: '100000000', alternative: null, delta: null, unit: 'KRW', display_reason: '자료 부족' },
      ] },
    ],
  });
  const render = (section: typeof report.sections[number]) => renderToStaticMarkup(<IntegratedReportSection
    report={report} section={section} stale={() => false}
    renderTable={table => <span>{table.display_columns?.map(column => column.key).join(',')}</span>} />);
  const market = render(report.sections[0]);
  assert.match(market, /name,price_krw,display_reason/);
  assert.match(market, /<details>.*revision/);
  const economics = render(report.sections[1]);
  assert.match(economics, /개발 대안 · 미채택/);
  assert.match(economics, /비용 변동 · 미채택/);
  assert.match(economics, /\+1억 원/);
  assert.match(economics, /미산정/);
  assert.match(economics, /자료 부족/);
  assert.match(economics, /시공사 이익 아님/);
});

test('interpretation renders in integrated summary, respects stale state, and preserves deterministic fallback', () => {
  const report = reportSchema.parse({
    title: '테스트', charts: [], sections: [
      { id: 'economics', title: '경제조건', table_ids: ['current_economics'] },
      { id: 'summary', title: '검토 요약', table_ids: ['review_highlights'] },
    ], tables: [
      { id: 'current_economics', title: '기준안 경제성', rows: [{ metric: 'revenue', value: '500000000000', unit: 'KRW', status: 'supported' }] },
      { id: 'review_highlights', title: '핵심 요약', rows: [{ field: 'revenue', display_label: '일반분양 수입', value: '500000000000', unit: 'KRW', status: 'supported' }] },
    ],
  });
  const interp = {
    conclusion: { text: '기준안 일반분양 수입이 확보되었으나 추가 확인이 필요합니다.', evidence_refs: ['E01'] },
    insights: [{ text: '공사비 변동 민감도가 핵심 변수입니다.', evidence_refs: ['E01'] }],
    risks: [{ text: '토지비·간접비는 제외된 부분 사업성입니다.', evidence_refs: ['E01'] }],
    follow_up: [{ text: '도급계약 원문을 대조하세요.', evidence_refs: ['E01'] }],
    evidence_map: { E01: { section_id: 'economics', table_id: 'current_economics', label: '일반분양 수입' } },
    scope: 'integrated_review' as const,
    operation_id: 'op-1',
    snapshot_hash: 'a'.repeat(64),
    stale: false,
    stale_sections: [],
  };

  // Valid AI interpretation renders conclusion, insights, risks, follow_up, and evidence section link
  const withAi = renderToStaticMarkup(<IntegratedReportSection
    report={report} section={report.sections[1]} stale={() => false}
    interpretation={interp} onFocusSection={() => undefined}
    renderTable={table => <span>{table.id}</span>} />);
  assert.match(withAi, /기준안 일반분양 수입이 확보되었으나/);
  assert.match(withAi, /공사비 변동 민감도가 핵심 변수입니다/);
  assert.match(withAi, /토지비·간접비는 제외된 부분 사업성입니다/);
  assert.match(withAi, /도급계약 원문을 대조하세요/);
  assert.match(withAi, /<button[^>]+>경제조건<\/button>/);
  assert.match(withAi, /summary_facts/);

  // Stale interpretation shows deterministic 재확인 필요 notice
  const staleAi = renderToStaticMarkup(<IntegratedReportSection
    report={report} section={report.sections[1]} stale={() => false}
    interpretation={{ ...interp, stale: true, stale_sections: ['economics'] }}
    renderTable={table => <span>{table.id}</span>} />);
  assert.match(staleAi, /재확인 필요/);

  // Missing interpretation falls back cleanly to deterministic summary without AI text
  const fallback = renderToStaticMarkup(<IntegratedReportSection
    report={report} section={report.sections[1]} stale={() => false}
    renderTable={table => <span>{table.id}</span>} />);
  assert.doesNotMatch(fallback, /기준안 일반분양 수입이 확보되었으나/);
  assert.match(fallback, /공사비·금융비용 미산정/);
});


test('unchanged integrated review preset uses the structured executor; edits and clarification stay natural-language', async () => {
  const requests: Record<string, unknown>[] = [];
  try {
    axFetch = async (path, options) => {
      if (String(path).endsWith('/execute')) {
        const request = JSON.parse(String(options?.body));
        requests.push(request);
        return Response.json(result(request.operation_id));
      }
      return Response.json(session);
    };
    const store = await import('../src/features/ax-review/ax-session-store');
    const { integratedReviewPrompt } = await import('../src/features/ax-review/demo-fixtures');
    const prompt = integratedReviewPrompt('후암1');
    const id = store.startAxReview({ id: 'preset-review', name: '후암1', subtitle: '', isDemo: false },
      prompt, 'preset-review', async () => ({
        siteId: session.view.mapping.site_id, snapshot: session.view.snapshot_id, existing: session,
      }));
    await store.executeAxTurn(id, prompt);
    assert.deepEqual(requests[0].tasks, [{ query: prompt, depends_on: [], intent: { path: 'review' } }]);
    assert.equal(requests[0].message, undefined);
    assert.equal(store.liveAxReview(id)?.turns[0].text, prompt);
    const edited = prompt + ' 공사비를 10% 높여서 비교해 줘.';
    await store.executeAxTurn(id, edited);
    assert.equal(requests[1].message, edited);
    assert.equal(requests[1].tasks, undefined);
    await store.executeAxTurn(id, prompt, 'q1');
    assert.equal(requests[2].message, prompt);
    assert.equal(requests[2].answer_to, 'q1');
    assert.equal(requests[2].tasks, undefined);
  } finally {
    axFetch = originalFetch;
  }
});

test('blocked tasks do not overwrite prior standalone results and internal diagnostic tokens are sanitized', async () => {
  const { humanToken, indicator } = await import('../src/features/ax-review/report-presentation');
  assert.equal(humanToken('urf-r3-consolidated-lookup-rules-v1:cost:seoul:new_2024_2026'), '도급 벤치마크 기준');
  assert.equal(humanToken('ax_default_scenario'), '기본 민감도 시나리오');
  assert.equal(humanToken('bounded_exhaustive_grid'), '제한 범위 격자 탐색');
  assert.equal(humanToken('missing_baseline_inputs'), '기준 사업수지 입력 부족');
  assert.equal(humanToken('risk_baseline_not_calculable'), '기준 사업수지 산정 불가');
  const item = indicator('대표 공사비 단가', {
    value: '2667401', unit: 'KRW/m2', status: 'reference_only',
    source_ref: 'urf-r3-consolidated-lookup-rules-v1:cost:seoul:new_2024_2026',
  }, true);
  assert.doesNotMatch(item.note, /urf-r3-/);
  assert.match(item.note, /도급 벤치마크 기준/);

  let call = 0;
  try {
    axFetch = async (path, options) => {
      if (String(path).endsWith('/execute')) {
        const request = JSON.parse(String(options?.body));
        call += 1;
        if (call === 1) {
          return Response.json({
            ...result(request.operation_id),
            status: 'supported',
            results: [{
              query_id: 'q1', query: '유사 도급 사례 비교', path: 'comparables', status: 'supported',
              tables: [{ id: 'contract_benchmarks', title: '도급·공사기간 비교 근거', rows: [{ label: '대표 공사비 단가', value: '2667401', unit: 'KRW/m2', status: 'supported_benchmark' }] }],
            }],
          });
        }
        return Response.json({
          ...result(request.operation_id),
          status: 'blocked',
          results: [{
            query_id: 'q2', query: '개발·경제조건 검토', path: 'diagnose', status: 'blocked',
            reason: 'risk_baseline_not_calculable',
            tables: [{ id: 'economic_search_summary', title: '탐색 요약', rows: [{ label: '탐색 방식', value: 'bounded_exhaustive_grid' }] }],
          }],
        });
      }
      return Response.json(session);
    };
    const store = await import('../src/features/ax-review/ax-session-store');
    const id = store.startAxReview({ id: 'preserve-test', name: '후암1', subtitle: '', isDemo: false },
      '유사 도급 사례 비교', 'preserve-test', async () => ({
        siteId: session.view.mapping.site_id, snapshot: session.view.snapshot_id, existing: session,
      }));
    await store.executeAxTurn(id, '유사 도급 사례 비교');
    assert.equal(store.liveAxReview(id)?.standalone?.length, 1);
    assert.equal(store.liveAxReview(id)?.standalone?.[0].tables[0].id, 'contract_benchmarks');

    await store.executeAxTurn(id, '개발·경제조건 검토');
    // Blocked task table must NOT appear in standalone, and prior valid standalone must remain intact.
    assert.equal(store.liveAxReview(id)?.standalone?.length, 1);
    assert.equal(store.liveAxReview(id)?.standalone?.[0].tables[0].id, 'contract_benchmarks');
    assert.equal(store.liveAxReview(id)?.standalone?.[0].prior, false);
    const lastTurn = store.liveAxReview(id)?.turns.at(-1);
    assert.match(lastTurn?.boundaryNote ?? '', /기준 사업수지 산정 불가/);
  } finally {
    axFetch = originalFetch;
  }
});

test('AX turns warn only about current retained results and show current AI conclusions', async () => {
  let call = 0;
  const table = (id: string) => ({ id, title: id, rows: [{ value: 1 }] });
  try {
    axFetch = async (path, options) => {
      if (!String(path).endsWith('/execute')) return Response.json(session);
      const op = JSON.parse(String(options?.body)).operation_id;
      call += 1;
      const failed = call === 3 || call === 5;
      const integrated = call === 1 || call === 5;
      const item = { text: '현재 요청의 AI 결론', evidence_refs: ['E01'] };
      const report = { title: '검토', sections: [
        { id: 'contracts', title: '도급', table_ids: ['contract_benchmark'] },
        { id: 'economics', title: '경제성', table_ids: ['current_economics'] },
      ], tables: [table('current_economics')], charts: [] };
      return Response.json({
        ...result(op), status: failed ? 'partial' : 'supported',
        results: [{ query_id: 'q1', query: '후속 검토', path: integrated ? 'review' : 'diagnose',
          status: call === 5 ? 'blocked' : 'supported', tables: integrated ? [] : [table('standalone')] }],
        review: { report, snapshot: { snapshot_hash: hash, sections: {},
          binding: { ...binding, site_id: session.view.mapping.plan_site_id } },
          ...(call > 1 ? { section_updates: {
            contracts: { stale: call !== 4, status: call === 4 ? 'updated' : 'retained',
              query_id: 'q1', operation_id: failed || call === 4 ? op : 'previous-op' },
            ...(call === 5 ? { economics: { stale: true, status: 'retained',
              query_id: 'q1', operation_id: op } } : {}),
          } } : {}) },
        ...(call === 5 ? {} : { interpretation: {
          scope: integrated ? 'integrated_review' : 'standalone_task', operation_id: op,
          ...(integrated ? { snapshot_hash: hash } : {}),
          conclusion: item, insights: [], risks: [], follow_up: [], stale: false,
        } }),
      });
    };
    const store = await import('../src/features/ax-review/ax-session-store');
    const id = store.startAxReview({ id: 'scoped-stale', name: '고척4', subtitle: '', isDemo: false },
      '검토', 'scoped-stale', async () => ({
        siteId: session.view.mapping.site_id, snapshot: session.view.snapshot_id, existing: session,
      }));
    for (const warning of [undefined, undefined, /재확인 필요 · 도급/, undefined, /재확인 필요$/]) {
      await store.executeAxTurn(id, '검토');
      const last = store.liveAxReview(id)?.turns.at(-1);
      if (call < 5) assert.equal(last?.text, '현재 요청의 AI 결론');
      if (warning) assert.match(last?.boundaryNote ?? '', warning);
      else assert.equal(last?.boundaryNote, undefined);
    }
  } finally {
    axFetch = originalFetch;
  }
});


test('AX expected values retain the qualification with lower visual emphasis', () => {
  const items = [{ label: '총연면적', value: '568,849㎡ (예상)' },
    { label: '공사비', value: '15,173.5억 원 (예상)' },
    { label: '법정 대지면적', value: '미산정' }];
  for (const markup of [renderToStaticMarkup(<FactGrid items={items} />),
    renderToStaticMarkup(<KpiGrid items={items} />)]) {
    assert.match(markup, /568,849㎡ <span class="ax-expected-suffix">\(예상\)<\/span>/);
    assert.match(markup, /15,173\.5억 원 <span class="ax-expected-suffix">\(예상\)<\/span>/);
    assert.equal((markup.match(/class="ax-expected-suffix"/g) ?? []).length, 2);
    assert.match(markup, /미산정/);
  }
  assert.equal(renderToStaticMarkup(<AxDisplayValue value="1,000세대" />), '1,000세대');
  assert.equal(renderToStaticMarkup(<AxDisplayValue value="예상 개발계획" />), '예상 개발계획');
});


test('association report tables collapse duplicate changes regardless of table ID', () => {
  const columns = [
    { key: 'display_label', label: '항목' }, { key: 'value', label: '값' },
    { key: 'display_unit', label: '단위' }, { key: 'display_definition', label: '의미' },
    { key: 'baseline', label: '기준안' }, { key: 'alternative', label: '대안' },
    { key: 'delta', label: '증감' },
  ];
  const amount = { numerator: '300000001', denominator: '2' };
  const row = { metric: 'association_burden_change', display_label: '조합 측 부담 변화',
    display_definition: '실제 분담금은 아닙니다.', unit: 'KRW', display_unit: '원',
    value: amount, delta: amount, baseline: '0', alternative: amount };
  for (const id of ['association', 'association_1', 'economic_search_association', 'association_burden']) {
    const html = renderToStaticMarkup(<ReportTable table={{ id, title: '조합 부담', rows: [row], display_columns: columns }} />);
    assert.doesNotMatch(html, />값<|>단위<|>의미</);
    assert.match(html, />증감</);
    assert.match(html, /regulation-tooltip-trigger/);
    assert.match(html, /1\.5억 원/);
    assert.match(html, /ax-label-cell/);
  }
  const distinct = renderToStaticMarkup(<ReportTable table={{ id: 'association', title: '조합 부담',
    rows: [{ ...row, value: '1' }], display_columns: columns }} />);
  assert.match(distinct, />값</);
  const named = renderToStaticMarkup(<ReportTable table={{ id: 'association_burden', title: '조합 부담',
    rows: [{ ...row, alternative_title: '공사비 변동' }], display_columns: columns }} />);
  assert.match(named, />변경 조건</);
  assert.match(named, /공사비 변동/);
});

test('rational monetary and ratio values use the same report formatter', () => {
  assert.equal(displayNumber({ numerator: '300000001', denominator: '2' }, 'KRW'), '1.5억 원');
  assert.equal(comparisonNumber({ numerator: '-300000001', denominator: '2' }, 'KRW'), '-1.5억 원');
  assert.equal(displayNumber({ numerator: '5', denominator: '4' }, 'ratio'), '125%');
  assert.equal(displayNumber({ numerator: '200001', denominator: '2' }, 'KRW_per_member'), '100,001원/인');
  assert.equal(reportNumeric({ numerator: '1', denominator: '0' }), undefined);
  assert.equal(comparisonNumber({ numerator: '1', denominator: '0' }, 'KRW'), '미산정');
});

test('report tables without definitions still receive readable layout and numeric column classes', () => {
  const html = renderToStaticMarkup(<ReportTable table={{ id: 'other', title: '결과',
    rows: [{ label: '긴 항목명', value: 100, unit: 'KRW' }],
    display_columns: [{ key: 'label', label: '항목' }, { key: 'value', label: '값' }] }} />);
  assert.match(html, /ax-readable-table/);
  assert.match(html, /ax-label-cell/);
  assert.match(html, /ax-number-cell/);
  assert.doesNotMatch(html, /regulation-tooltip-trigger/);
});


test('AX profile uses a valid duplicate address and financing shows the applied expected rate', () => {
  const profile = { id: 'profile', title: '사업 현황', table_ids: ['project_profile'] };
  const financing = { id: 'financing', title: '금융', table_ids: ['expected_financing_rate'] };
  const report = reportSchema.parse({ title: '검토', sections: [profile, financing], charts: [], tables: [
    { id: 'project_profile', title: '사업 현황', rows: [
      { field: 'address', value: null }, { field: 'address', value: '서울특별시 용산구' },
    ] },
    { id: 'expected_financing_rate', title: '예상 금리', rows: [
      { field: 'applied_financing_rate', value: '6.31', unit: 'annual_percent', status: 'available',
        scope: 'expected_report', value_origin: 'assumed', rate_basis: 'CD 91일 + 표준 가산금리' },
    ] },
  ] });
  const markup = (section: typeof profile) => renderToStaticMarkup(
    <IntegratedReportSection report={report} section={section} stale={() => false} renderTable={() => null} />);
  assert.match(markup(profile), /서울특별시 용산구/);
  assert.match(markup(financing), /6\.31%/);
  assert.match(markup(financing), /CD 91일 \+ 표준 가산금리/);
});


test('expected contract cost note preserves area and source without inventing evidence', () => {
  const row = { field: 'total_construction_cost_krw', value: '13000000000',
    total_gfa_m2: '13000', area_evidence: { basis: 'reference_median' },
    expected_cost_proxy: { basis: 'national_residential_construction_proxy' } };
  assert.equal(constructionAreaNote(row), '총연면적 13,000㎡ 기준 · 유사사업 세대당 연면적 중앙값 · 전국 주거용 공사비 참고');
  assert.equal(constructionAreaNote({ ...row, area_evidence: undefined, expected_cost_proxy: undefined }),
    '총연면적 13,000㎡ 기준');
  assert.equal(constructionAreaNote({ ...row, value: null }), undefined);
  assert.equal(constructionAreaNote({ field: 'unit_rate_p50_krw_m2', value: 100 }), undefined);
});
