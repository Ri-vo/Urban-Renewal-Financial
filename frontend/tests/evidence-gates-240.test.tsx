// #240 T4·T5: 제한·stale·실패·불일치 근거가 Screening·EvidenceReader·후보 상세에서 열리지 않는지 확인한다.
// 모든 fixture는 sessionSchema(zod 계약)를 통과한다. 값·URL·기준일은 표시 여부만 보는 합성 표식이다.
import assert from 'node:assert/strict';
import test from 'node:test';
import * as nodeModule from 'node:module';
import { renderToStaticMarkup } from 'react-dom/server';
import { act, create, type ReactTestInstance, type ReactTestRenderer } from 'react-test-renderer';
import { sessionSchema, type Session } from '../src/contracts';
import { ClaimBoundary } from '../src/features/screening/ClaimBoundary';
import { EvidenceReader } from '../src/features/evidence/EvidenceReader';
import { sourceProblem } from '../src/features/site-selection/candidate-copy';
import { reasonLabel } from '../src/features/screening/evidence-copy';

// 후보 화면은 지도 스타일시트를 import한다. node에는 CSS 로더가 없어 빈 모듈로 읽는다(market-request.test.tsx와 같은 방식).
type Load = (url: string, context: unknown, next: (url: string, context: unknown) => unknown) => unknown;
const cssLoader = `export function load(url, context, next) {
  if (url.endsWith('.css')) return { format: 'module', source: '', shortCircuit: true };
  return next(url, context);
}`;
if (typeof (nodeModule as unknown as { registerHooks?: unknown }).registerHooks === 'function') {
  (nodeModule as unknown as { registerHooks(hooks: { load: Load }): void }).registerHooks({
    load: (url, context, next) => url.endsWith('.css') ? { format: 'module', source: '', shortCircuit: true } : next(url, context),
  });
} else if (typeof nodeModule.register === 'function') {
  nodeModule.register('data:text/javascript,' + encodeURIComponent(cssLoader));
}
// maplibre 작업자 번들은 import 시점에 전역 self를 읽는다. 지도는 그리지 않으므로 전역 객체로 대신한다.
if (!('self' in globalThis)) Object.assign(globalThis, { self: globalThis });
const { CandidateSummary } = await import('../src/features/screening/ScreeningSummary');
const { CandidateEvidenceDetails, registeredCandidateEvidence } = await import('../src/features/site-selection/CandidateSelection');
const { GatedFinanceEvidence } = await import('../src/features/finance/GatedFinanceEvidence');

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

const hash = 'a'.repeat(64);
const url = {
  field: 'https://example.org/gate/field', axis: 'https://example.org/gate/axis', identity: 'https://example.org/gate/identity',
  spatial: 'https://example.org/gate/spatial', regional: 'https://example.org/gate/regional', assessment: 'https://example.org/gate/assessment',
};
// 게이트가 지워야 하는 출처 레코드·URL·기준일·공식 사업번호·필드 값
const leaks = ['OFFICIAL-77', 'AXIS-REC', '2026-02-02', '2026-04-04', 'REG-REC', 'ASSESS-REC', '관리처분', ...Object.values(url)];

type Row = { site_id: string; version: string; usage_rights?: string;
  fields: Record<string, { value: unknown; evidence: Record<string, unknown> }> };
type Raw = ReturnType<typeof raw>;
function raw() {
  const axis = (state: string, reason: string, source: object[] = [], as_of: string[] = []) =>
    ({ state, reason, source, as_of, scope: 'synthetic', next_action: 'inspect' });
  const evidence = (extra: object = {}) => ({ status: 'observed', source_id: 'gate-source', source_url: url.field,
    source_version: 'gate-v1', reference_date: '2026-03-03', ...extra });
  return { session_id: 'gate', event_version: 0, view: {
    contract_version: 'x1-session-candidate-1', revision: 1, request_sequence: 1, snapshot_id: hash,
    mode: 'recorded', source_state: 'ready', freshness: { retrieval: 'current', reference: 'current' },
    mapping: { site_id: 'a', site_version: '1', snapshot_id: hash, plan_site_id: 'a' },
    source: { contract_version: 'b1-data-v1', source: 'sites', source_version: 'src-1', snapshot_id: hash,
      mode: 'recorded', state: 'ready', freshness: { retrieval: 'current', reference: 'current' },
      records: [{ site_id: 'a', version: '1', fields: {
        site_name: { value: '게이트 사업지', evidence: evidence() },
        housing_total: { value: 777, evidence: evidence() },
        project_stage: { value: '관리처분', evidence: evidence() },
      } }] as Row[] | null,
      project_review: {
        catalog_id: 'cat:1', key: 'k1', official_project_id: 'OFFICIAL-77', identity_url: url.identity,
        catalog_date: '2026-04-04', status: 'partial',
        spatial: [{ label: '공고', value: 1, unit: '건', version: '입주자모집공고 1', date: '2026-05-05', url: url.spatial,
          sha256: null, applied: true, status: 'observed' }],
        finance: [],
        assessment: { identity: { status: 'verified', reason: 'verified_registry_identity', coverage: 'record_scope', use: 'site',
          count: 1, sources: [{ source_url: url.assessment, source_record_id: 'ASSESS-REC', reference_date: '2026-06-06' }] } },
        regional_evidence: { catalog_id: 'cat:1', record_id: 'r1',
          source: { source_url: url.regional, edition: 'ed-1', reference_date: '2026-07-07', source_record: 'REG-REC' },
          fields: { households: { value: '555', raw: '555', status: 'observed', semantic: null, unit: 'households', compatibility: 'ok' } },
          assumptions: {}, address: { location: { location: null } }, development: {}, identity: {}, identity_relationship: {} },
      } } as Record<string, unknown> & { state: string; usage_rights?: string; records: Row[] | null;
        freshness: { retrieval: string; reference: string } },
    request: { contract_version: 'test', model_version: 'model-1',
      plan: { site_id: 'a', plan_id: 'p', version: 1, source_version: 'src-1' },
      scenario: { site_id: 'a', plan_id: 'p', scenario_id: 's', version: 1, plan_version: 1 }, budget: {}, finance: {} },
    result: null, calculation_state: 'stale', calculation_error: null, screening_state: 'needs_data',
    screening: null, screening_mapping: null, screening_input: null, rule_id: null,
    legal_status: 'needs_expert', mapping_verified: false, finance_is_legal_approval: false, actual_project_verified: false,
    claim_boundary: { version: 'x1-claim-boundary-1', source_snapshot: hash, plan_version: 1,
      legal_rule_active: false, legal_threshold: null, source_state: 'ready', mode: 'recorded', usage_rights: 'unverified',
      axes: {
        catalog: axis('limited', 'catalogued_snapshot',
          [{ source_record_id: 'AXIS-REC', source_url: url.axis, source_version: 'axis-v', reference_date: '2026-02-02' }], ['2026-02-02']),
        official_identity: axis('eligible', 'verified_selected_site', [{ source_url: url.identity }]),
        spatial: axis('unknown', 'official_boundary_unverified'),
        administrative_edition: axis('eligible', 'verified_selected_site'),
        legal_applicability: axis('unknown', 'needs_expert'),
        finance_input: axis('unknown', 'stale'), scenario: axis('unknown', 'stale'),
      } as Record<string, ReturnType<typeof axis>> },
    finance_safety: { version: 'x1-finance-safety-1', support: 'not_calculable', reason: 'stale', semantic_validation: 'not_assessed',
      unsupported: [], warnings: [], distribution_eligibility: 'not_assessed', actual_pf_eligibility: 'not_assessed', next_action: 'refresh' },
  } };
}

function session(change: (value: Raw) => void = () => {}): Session {
  const value = raw();
  change(value);
  return sessionSchema.parse(value);
}

const restricted = {
  claim: (value: Raw) => { value.view.claim_boundary.usage_rights = 'restricted'; },
  source: (value: Raw) => { value.view.source.usage_rights = 'denied'; },
  row: (value: Raw) => { value.view.source.records![0].usage_rights = 'revoked'; },
};

// claims.py와 같은 catalog 사유: empty는 filter_empty, 나머지 비정상 상태는 상태 코드 그대로.
function sourceState(state: string) {
  return (value: Raw) => {
    value.view.source_state = value.view.source.state = value.view.claim_boundary.source_state = state;
    if (state === 'empty') value.view.source.records = [];
    value.view.claim_boundary.axes.catalog.state = 'unknown';
    value.view.claim_boundary.axes.catalog.reason = state === 'empty' ? 'filter_empty' : state;
  };
}
const freshnessStale = (value: Raw) => { value.view.source.freshness.reference = 'stale'; value.view.freshness.reference = 'stale'; };
const failures = ['empty', 'auth_error', 'timeout', 'source_failure', 'stale', 'version_changed', 'unsupported'];

function textOf(node: ReactTestInstance | string): string {
  return typeof node === 'string' ? node : node.children.map(textOf).join('');
}
const json = (renderer: ReactTestRenderer) => JSON.stringify(renderer.toJSON());
function absent(markup: string, label: string) {
  for (const leak of leaks) assert.equal(markup.includes(leak), false, `${label}: ${leak} 노출`);
}

async function screening(current: Session) {
  let renderer!: ReactTestRenderer;
  await act(async () => { renderer = create(<ClaimBoundary session={current} />); });
  const axis = async (name: string) => {
    const button = renderer.root.findAll(node => node.type === 'button' && node.props['aria-pressed'] !== undefined && textOf(node).includes(name))[0];
    await act(async () => { button.props.onClick(); });
    return json(renderer);
  };
  const table = async () => {
    const button = renderer.root.findAll(node => node.type === 'button' && textOf(node) === '자료별 확인 현황')[0];
    await act(async () => { button.props.onClick(); });
    return json(renderer);
  };
  return { renderer, axis, table };
}

test('#240 T5-a·T5-c Screening 항목: 이용 제한이면 공식 사업 기록·출처 레코드·URL·기준일을 숨기고 사유는 남긴다', async () => {
  const open = await screening(session());
  assert.match(await open.axis('공식 사업 식별'), /OFFICIAL-77/, '대조군: 제한 없으면 공식 사업 기록 연결');
  const catalog = await open.axis('후보 목록');
  assert.match(catalog, /AXIS-REC/);
  assert.ok(catalog.includes(url.axis));
  await act(async () => open.renderer.unmount());
  for (const [level, change] of Object.entries(restricted)) {
    const view = await screening(session(change));
    absent(await view.axis('공식 사업 식별'), `${level} 공식 사업 식별`);
    const panel = await view.axis('후보 목록');
    absent(panel, `${level} 후보 목록`);
    assert.match(panel, /조회한 판본 기준 목록/, '상태 사유 라벨 유지');
    assert.match(panel, /이용 제한으로 원문을 표시할 수 없습니다/);
    absent(await view.table(), `${level} 자료별 확인 현황 표`);
    await act(async () => view.renderer.unmount());
  }
});

test('#240 T5-c Screening 항목: 원천 실패·0건·stale은 근거를 숨기되 상태별 사유가 각각 남는다', async () => {
  const labels = new Set<string>();
  for (const state of failures) {
    const view = await screening(session(sourceState(state)));
    const panel = await view.axis('후보 목록');
    absent(panel, state);
    const label = reasonLabel(state === 'empty' ? 'filter_empty' : state);
    assert.ok(panel.includes(label), `${state}: 사유 ${label}`);
    assert.ok(panel.includes(sourceProblem(state)), `${state}: 원문 안내가 상태별 문구`);
    assert.equal(panel.includes('이용 제한으로'), false, `${state}: 실패를 이용 제한으로 표시`);
    labels.add(label);
    absent(await view.table(), `${state} 표`);
    await act(async () => view.renderer.unmount());
  }
  assert.equal(labels.size, failures.length, '상태별 사유가 하나로 뭉개짐');
  const stale = await screening(session(freshnessStale));
  const panel = await stale.axis('후보 목록');
  absent(panel, 'freshness stale');
  assert.ok(panel.includes(sourceProblem('stale')));
  await act(async () => stale.renderer.unmount());
  // document_access 회귀 확인(수정 전에도 통과): 접근 거부 원문은 주소만 빼고 출처 레코드는 Reader처럼 남는다.
  const denied = await screening(session(value => {
    Object.assign(value.view.claim_boundary.axes.catalog.source[0], { document_access: 'access_denied' }); }));
  const deniedPanel = await denied.axis('후보 목록');
  assert.equal(deniedPanel.includes(url.axis), false);
  assert.match(deniedPanel, /AXIS-REC/);
  await act(async () => denied.renderer.unmount());
});

test('#240 T5-b 판단 보고서: 공식 식별이 eligible이고 근거가 열릴 때만 공식 사업 기록을 보인다', () => {
  const brief = (current: Session) => renderToStaticMarkup(<ClaimBoundary session={current} readerEntry="brief" />);
  assert.match(brief(session()), /OFFICIAL-77/, '대조군');
  const unknown = brief(session(value => { value.view.claim_boundary.axes.official_identity.state = 'unknown';
    value.view.claim_boundary.axes.official_identity.reason = 'official_crosswalk_unverified'; }));
  for (const leak of ['OFFICIAL-77', url.identity]) assert.equal(unknown.includes(leak), false, `식별 unknown: ${leak} 노출`);
  assert.match(unknown, /2026-02-02/, '근거가 열린 세션의 다른 축 기준일은 유지');
  assert.match(unknown, /공식 사업 연결 미확인/);
  for (const [label, change] of [...Object.entries(restricted), ['freshness', freshnessStale] as const, ['timeout', sourceState('timeout')] as const]) {
    const markup = brief(session(change));
    absent(markup, `brief ${label}`);
    assert.match(markup, /법적 적용 미판정/);
  }
});

test('#240 T5-d 후보 상세: 필드 이용 제한이면 값·출처 링크·기준일을 숨긴다', () => {
  const site = session().view.source.records![0];
  const open = renderToStaticMarkup(<CandidateEvidenceDetails site={site} />);
  assert.match(open, /777/);
  assert.ok(open.includes(url.field));
  const hidden = structuredClone(site);
  hidden.fields.housing_total.evidence.usage_rights = 'restricted';
  hidden.fields.project_stage.evidence.usage_rights = 'expired';
  const markup = renderToStaticMarkup(<CandidateEvidenceDetails site={hidden} />);
  assert.equal(markup.includes('777'), false);
  assert.equal(markup.includes('관리처분'), false);
  assert.match(markup, /이용 제한으로 이 항목의 근거를 표시할 수 없습니다/);
  assert.match(markup, /게이트 사업지/, '제한 없는 필드는 유지');
});

test('#240 N2·T5-d Screening 요약: 제한·stale·실패면 열람 자료·사업지 기록·후보 값 링크를 열지 않는다', () => {
  const summary = (current: Session) => renderToStaticMarkup(<CandidateSummary session={current} />);
  const open = summary(session());
  for (const value of [url.identity, '관리처분']) assert.ok(open.includes(value), `대조군 ${value}`);
  assert.doesNotMatch(open, /https:\/\/example\.org\/gate\/spatial/);
  for (const [label, change] of [...Object.entries(restricted), ['freshness', freshnessStale] as const,
    ...failures.map(state => [state, sourceState(state)] as const)]) {
    const markup = summary(session(change));
    absent(markup, `summary ${label}`);
    assert.match(markup, /사업지 근거 열람 제한/);
    assert.match(markup, /추가 확인 필요/);
  }
  // 정상 원천에서 선택 행이 없으면 '없음'으로 남고 조회 실패처럼 보이지 않는다.
  const unbound = summary(session(value => { value.view.source.records![0].site_id = 'other'; }));
  assert.match(unbound, /선택 사업지의 연결된 근거가 없습니다/);
  assert.equal(unbound.includes('불러올 수 없습니다'), false);
  const field = summary(session(value => { value.view.source.records![0].fields.project_stage.evidence.usage_rights = 'restricted'; }));
  assert.equal(field.includes('관리처분'), false, '필드 제한 값이 후보 사실 목록에 노출');
});

async function reader(current: Session) {
  let renderer!: ReactTestRenderer;
  await act(async () => { renderer = create(<EvidenceReader session={current} entry="screening" />); });
  const trigger = renderer.root.findAll(node => node.type === 'button' && textOf(node) === '검토 자료 열람')[0];
  await act(async () => { trigger.props.onClick(); });
  return renderer;
}

test('#240 N1 근거 열람: 이용 제한이면 지역 근거 링크·기록을 열지 않는다', async () => {
  const open = await reader(session());
  assert.ok(json(open).includes(url.regional), '대조군');
  await act(async () => open.unmount());
  for (const [level, change] of Object.entries(restricted)) {
    const view = await reader(session(change));
    absent(json(view), `reader ${level}`);
    assert.match(json(view), /이용 제한으로 이 항목의 근거를 표시할 수 없습니다/);
    await act(async () => view.unmount());
  }
  const field = await reader(session(value => { value.view.source.records![0].fields.site_name.evidence.usage_rights = 'restricted'; }));
  assert.ok(json(field).includes(url.regional), '필드 하나의 제한이 사업지 지역 근거 전체를 가리지 않음');
  await act(async () => field.unmount());
});

test('#240 T4 근거 열람: 원천 실패·0건·제공 범위 밖을 근거 없음과 구분한다', () => {
  const markup = (current: Session) => renderToStaticMarkup(<EvidenceReader session={current} entry="screening" />);
  for (const state of ['source_failure', 'auth_error', 'timeout', 'empty', 'unsupported']) {
    const text = markup(session(value => { sourceState(state)(value); if (state !== 'empty') value.view.source.records = null; }));
    assert.ok(text.includes(sourceProblem(state)), `${state}: ${text}`);
    assert.equal(text.includes('선택 사업지의 연결된 근거가 없습니다'), false, state);
  }
  const other = markup(session(value => { value.view.source.records![0].site_id = 'other'; }));
  assert.match(other, /선택 사업지의 연결된 근거가 없습니다/);
});

test('#240 T4 근거 열람: 열린 뒤 원천 상태가 나빠지면 상태별 문구를 유지한다', async () => {
  const cases: [string, (value: Raw) => void, string][] = [
    ['timeout', sourceState('timeout'), sourceProblem('timeout')],
    ['source_failure', sourceState('source_failure'), sourceProblem('source_failure')],
    ['version_changed', sourceState('version_changed'), sourceProblem('version_changed')],
    ['freshness', freshnessStale, sourceProblem('stale')],
    ['event', value => { value.event_version = 1; }, '열람 중 후보·판본·입력 또는 자료 상태가 바뀌었습니다'],
  ];
  for (const [label, change, expected] of cases) {
    const view = await reader(session());
    await act(async () => { view.update(<EvidenceReader session={session(change)} entry="screening" />); });
    const text = json(view);
    assert.ok(text.includes(expected), `${label}: ${text.slice(0, 400)}`);
    absent(text, `reader after ${label}`);
    await act(async () => view.unmount());
  }
});

test('#240 T4 상태 라벨: malformed_response·disabled는 미분류로 남지 않는다', () => {
  for (const state of ['malformed_response', 'disabled']) assert.notEqual(reasonLabel(state), '분류되지 않은 상태');
});

test('#240 T4 ClaimBoundary session && !claim: 계약을 통과한 세션에서는 도달하지 않는다', () => {
  for (const change of [
    (value: Raw) => { value.view.claim_boundary.source_state = 'timeout'; },
    (value: Raw) => { value.view.claim_boundary.mode = 'live'; },
    (value: Raw) => { value.view.claim_boundary.plan_version = 2; },
    (value: Raw) => { value.view.claim_boundary.source_snapshot = 'b'.repeat(64); },
  ]) {
    const value = raw();
    change(value);
    assert.equal(sessionSchema.safeParse(value).success, false);
  }
});

// #240 ② 금융 화면(main.tsx의 사업지 금융 근거): 게이트가 닫히면 출처·판본·기준일·문서 수치·URL과 공고 가격표를 닫는다.
const financeUrl = { row: 'https://example.org/gate/finance-row', pf: 'https://example.org/gate/finance-pf' };
const financeLeaks = ['FIN-ROW-V', '2026-08-08', 'PF-REC', 'PF-SRC-V', '2026-09-09', '424,242', '9,876,543', 'REG-REC',
  url.regional, '2026-07-07', ...Object.values(financeUrl)];
function withFinance(value: Raw) {
  const project = value.view.source.project_review as Record<string, unknown> & { assessment: Record<string, unknown> };
  project.finance = [{ label: '일반분양 공고가', value: 424242, unit: '원', version: 'FIN-ROW-V', date: '2026-08-08',
    url: financeUrl.row, sha256: null, applied: true, status: 'observed' }];
  project.assessment.pf = { status: 'reference', reason: 'dated_pf_evidence', coverage: 'reference_records', use: 'finance',
    count: 2, sources: [{ source_url: financeUrl.pf, source_record_id: 'PF-REC', source_version: 'PF-SRC-V', reference_date: '2026-09-09' }] };
  (value.view.request.scenario as Record<string, unknown>).price_rows = [
    { row_id: 'r1', type_id: '84A', floor: '10', units: 3, price_krw: 9876543 }];
}
const finance = (current: Session) => renderToStaticMarkup(<GatedFinanceEvidence project={current.view.source.project_review!} session={current} />);
function financeAbsent(markup: string, label: string) {
  for (const leak of financeLeaks) assert.equal(markup.includes(leak), false, `${label}: ${leak} 노출`);
}

test('#240 ② 금융 화면 근거: 이용 제한·stale·원천 실패·결속 불일치면 출처·기준일·문서 수치·가격표를 닫고 상태·사유는 남긴다', () => {
  const open = finance(session(withFinance));
  // 가격행은 이제 닫힌 모달 안에 있으며 별도 #404 모달·필터 테스트에서 검증한다.
  for (const value of financeLeaks.filter(value => value !== '9,876,543')) assert.ok(open.includes(value), `대조군: 정상 세션에서 ${value} 표시`);
  const cases = [
    ...Object.entries(restricted).map(([level, change]) => [level, change, '이용 제한으로 원문을 표시할 수 없습니다'] as const),
    ['freshness', freshnessStale, sourceProblem('stale')] as const,
    ...failures.map(state => [state, sourceState(state), sourceProblem(state)] as const),
    ['unbound', (value: Raw) => { value.view.source.records![0].site_id = 'other'; }, '선택 사업지의 연결된 근거가 없습니다'] as const,
  ];
  for (const [label, change, notice] of cases) {
    const markup = finance(session(value => { withFinance(value); change(value); }));
    financeAbsent(markup, `finance ${label}`);
    assert.ok(markup.includes(notice), `${label}: 상태별 안내 ${notice}`);
    assert.ok(markup.includes(reasonLabel('dated_pf_evidence')), `${label}: 항목별 상태 사유 유지`);
    assert.match(markup, /사업지 금융 근거/);
  }
});

// #240 ③ Atlas 등록 후보 상세: 카탈로그 원천·행 이용 제한과 원천 stale·실패면 사실 목록·등록 기록 출처의 값·링크·기준일을 닫는다.
const atlasLeaks = ['777', '관리처분', '게이트 사업지', url.field, '2026-03-03'];
const atlas = (change: (value: Raw) => void = () => {}) => {
  const source = session(change).view.source;
  const { facts, provenance } = registeredCandidateEvidence(source, source.records?.[0] ?? session().view.source.records![0]);
  return renderToStaticMarkup(<>{facts}{provenance}</>);
};

test('#240 ③ Atlas 후보 상세: 원천·행 이용 제한, 원천 stale·실패면 값·출처 링크·기준일을 닫고 상태별 사유를 보인다', () => {
  const open = atlas();
  for (const value of atlasLeaks) assert.ok(open.includes(value), `대조군: 정상 카탈로그에서 ${value} 표시`);
  const cases = [
    ['source', restricted.source, '이용 제한으로 원문을 표시할 수 없습니다'] as const,
    ['row', restricted.row, '이용 제한으로 원문을 표시할 수 없습니다'] as const,
    ['freshness', freshnessStale, sourceProblem('stale')] as const,
    ...failures.filter(state => state !== 'empty').map(state => [state, sourceState(state), sourceProblem(state)] as const),
  ];
  for (const [label, change, notice] of cases) {
    const markup = atlas(change);
    for (const leak of atlasLeaks) assert.equal(markup.includes(leak), false, `atlas ${label}: ${leak} 노출`);
    assert.ok(markup.includes(notice), `${label}: 상태별 안내 ${notice}`);
  }
});

test('#240 ③ Atlas 후보 사실 목록: 필드 이용 제한 값은 숨기고 제한으로 표시한다', () => {
  const current = session(value => { value.view.source.records![0].fields.project_stage.evidence.usage_rights = 'restricted'; });
  const { facts, provenance } = registeredCandidateEvidence(current.view.source, current.view.source.records![0]);
  const factMarkup = renderToStaticMarkup(<>{facts}</>);
  assert.equal(factMarkup.includes('관리처분'), false, '필드 제한 값이 사실 목록에 노출');
  assert.match(factMarkup, /이용 제한/);
  assert.equal(renderToStaticMarkup(<>{provenance}</>).includes('관리처분'), false);
  assert.match(renderToStaticMarkup(<>{provenance}</>), /게이트 사업지/, '제한 없는 필드는 유지');
});
