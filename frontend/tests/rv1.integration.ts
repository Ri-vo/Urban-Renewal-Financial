import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { test } from 'node:test';
import { CandidateSummary } from '../src/features/screening/ScreeningSummary';
import { comparisonAmount } from '../src/features/scenario-comparison/ScenarioComparison';
import { DecisionBrief } from '../src/features/decision-brief/DecisionBrief';
import { Finance } from '../src/features/finance/FinanceResults';
import { createApiClient, LatestRequest } from '../src/api';
import { comparisonBindingFields, comparisonSchema, sessionSchema } from '../src/contracts';
import type { Session, SourceCase } from '../src/contracts';
import { hideResult, reviewState as state } from '../src/state';

const fixtures = JSON.parse(readFileSync(0, 'utf8'));
const [, , current, alternative] = fixtures.sessions.map((value: unknown) => sessionSchema.parse(value));
const origin = process.argv[2];
const api = createApiClient({ fetch: (path, options) => fetch(new URL(String(path), origin), options) });
const replay = (reply: unknown) => createApiClient({ fetch: async () => Response.json(reply) });

test('React data preserves empty, failed, stale, mock and recorded evidence', async () => {
  const cases: [SourceCase, string, boolean][] = [
    ['recorded', 'ready', true], ['mock', 'ready', true], ['empty', 'empty', false],
    ['auth_error', 'auth_error', false], ['stale', 'stale', false],
  ];
  for (const [key, status, selectable] of cases) {
    const fixture = fixtures.sources.find((source: { fixture_case: string }) => source.fixture_case === key);
    const reply = await replay(fixture).source(key);
    assert.equal(reply.response.state, status);
    assert.equal(reply.view.can_select, selectable);
    assert.equal(reply.response.mode, key === 'recorded' ? 'recorded' : 'mock');
    if (key === 'empty') {
      assert.deepEqual(reply.response.records, []);
      assert.equal(reply.response.total_count, 0);
    }
    if (key === 'auth_error') {
      assert.equal(reply.response.records, null);
      assert.equal(reply.response.fallback?.mode, 'recorded');
    }
    if (key === 'stale') assert.equal(reply.response.freshness.retrieval, 'stale');
  }
  const recorded = await api.source('recorded');
  const selected = await api.select({
    source_case: 'recorded', site_id: recorded.response.records![0].site_id,
    source_snapshot: recorded.response.snapshot_id, use_fallback: false, confirm_assumptions: true,
  });
  try {
    const source = renderToStaticMarkup(createElement(CandidateSummary, { session: selected }));
    assert.match(source, /기록 총세대<\/dt><dd>983/);
    assert.match(source, /자료에 나온 값 · 자료 기준일 2026-06-30/);
    assert.match(source, /공식 경계 미확인/);
    assert.doesNotMatch(source, /geometry: Unknown|housing_total:/);
    assert.equal(selected.view.source.records![0].fields.housing_total.evidence.status, 'observed');
    const brief = renderToStaticMarkup(createElement(DecisionBrief, {
      session: selected, baseline: null, comparison: null, review: { decision: '', note: '' },
      storageUnavailable: false, onRetrySave() {},
      busy: false, editable: true, onChange() {},
    }));
    for (const label of ['공식 사업 연결 미확인', '공간 범위', '전문가 검토 필요', '금융 입력']) {
      assert.match(brief, new RegExp(label));
    }
    assert.doesNotMatch(brief, /공식 사업 식별 미확인/);
    assert.deepEqual(selected.view.source.records![0].fields.geometry,
      (recorded.response.records![0].fields.geometry));
    assert.equal(selected.view.request.plan.evidence_status, 'assumed');
    const products = selected.view.request.plan.products as { units: number }[];
    assert.equal(products[0].units, 100);
    assert.equal(state.claim(selected)?.legal_rule_active, false);
    assert.equal(state.claim(selected)?.legal_threshold, null);
    assert.equal(selected.view.legal_status, 'needs_expert');
    for (const [axis, label] of Object.entries({
      catalog: '후보 목록', official_identity: '공식 사업 식별', spatial: '공간 범위',
      administrative_edition: '적용 인가판본', legal_applicability: '법적 적용성',
      finance_input: '금융 입력', scenario: '가정 시나리오',
    })) {
      assert.match(source, new RegExp(label));
      const malformed = structuredClone(selected);
      Reflect.deleteProperty(malformed.view.claim_boundary.axes, axis);
      assert.equal(sessionSchema.safeParse(malformed).success, false);
    }
  } finally {
    await api.delete(selected);
  }
});

test('Brief uses the selected B Run and keeps A when B is stale or different', () => {
  const pair = comparisonSchema.parse(fixtures.comparisons[0]);
  const render = (session: Session) => renderToStaticMarkup(createElement(DecisionBrief, {
    session, baseline: current, comparison: state.currentComparison(pair, current, session),
    review: { decision: 'hold', note: '보존할 메모' }, busy: false, editable: true, onChange() {},
    storageUnavailable: true, onRetrySave() {},
  }));
  const valid = render(alternative);
  assert.match(valid, /<th scope="row">최종 현금<\/th><td>[\d,]+<\/td><td>[\d,]+<\/td><td>0<\/td>/);
  for (const session of [hideResult(alternative), current]) {
    const brief = render(session);
    assert.match(brief, /<th scope="row">최종 현금<\/th><td>[\d,]+<\/td><td>미산정<\/td><td>미산정<\/td>/);
    assert.match(brief, /보존할 메모/);
    assert.match(brief, /판단·메모 다시 저장/);
  }
});

test('finance display and adapters suppress guarded runs and preserve zero on a current run', async () => {
  assert.equal(comparisonAmount(null), '미산정');
  assert.equal(comparisonAmount(0), '0');
  assert.equal(state.currentResult(current)?.periods[0].cash_deficit, 0);
  assert.match(renderToStaticMarkup(createElement(Finance, { session: current })), /월말 현금/);

  const initial = await api.create('synthetic');
  let latest = initial;
  try {
    for (const [section, key, value, reason, label] of [
      ['revenue_kinds', 'rental', 'refundable', 'refundable_amount_unsupported', /환급성 금액 미지원/],
      ['cost_finance', 'construction', true, 'finance_inclusive_cost_unsupported', /금융비 포함 비용 구조 미지원/],
    ] as const) {
      const request = structuredClone(initial.view.request);
      const scope = request.semantic_scope!;
      if (section === 'revenue_kinds') {
        (scope[section] as Record<string, string>)[key] = value;
      } else {
        (scope[section] as Record<string, { includes_finance: boolean }>)[key].includes_finance = value;
      }
      latest = await api.command(latest, { operation: 'edit', request });
      latest = await api.command(latest, {
        operation: 'attach_screening', input: initial.view.screening_input!,
        rule_id: initial.view.rule_id!,
        mapping: { ...initial.view.screening_mapping, plan_version: latest.view.request.plan.version },
      });
      latest = await api.command(latest, { operation: 'calculate' });
      assert.equal(state.financeSupport(latest)?.support, 'not_calculable');
      assert.equal(state.financeSupport(latest)?.reason, reason);
      assert.equal(latest.view.result?.economics ?? null, null);
      assert.equal(latest.view.result?.periods ?? null, null);
      assert.equal(state.currentResult(latest), null);
      const finance = renderToStaticMarkup(createElement(Finance, { session: latest }));
      assert.match(finance, label);
      assert.doesNotMatch(finance, /월말 현금/);
      assert.equal(state.currentComparison(comparisonSchema.parse(fixtures.comparisons[0]), latest, alternative), null);
      latest = await api.command(latest, { operation: 'undo' });
      assert.equal(latest.view.calculation_state, 'stale');
      assert.equal(state.currentResult(latest), null);
      assert.match(renderToStaticMarkup(createElement(Finance, { session: latest })), /미산정/);
    }
  } finally {
    await api.delete(initial);
  }
});

test('dependency invalidation drops late data and stale-version storage restores only inputs', async () => {
  const slot = new LatestRequest();
  const published: unknown[] = [];
  let resolve!: (session: Session) => void;
  const pending = slot.run(() => new Promise<Session>(done => { resolve = done; }), x => published.push(x));
  const hidden = hideResult(current);
  slot.invalidate();
  resolve(current);
  await pending;
  assert.deepEqual(published, []);
  assert.equal(state.currentResult(hidden), null);
  assert.equal(state.currentResult(current)?.closing_cash, 192);

  const storage = JSON.parse(state.saveInputs({ case: 'synthetic', restoreA: current.view.request, restoreB: alternative.view.request, decision: 'hold', note: 'review' }));
  const raw = JSON.stringify({ ...storage, version: 'old-ui', a: current, comparison: fixtures.comparisons[0] });
  const restored = state.restoreInputs(raw);
  assert.equal(restored?.note, 'review');
  assert.deepEqual(restored?.restoreA, current.view.request);
  assert.deepEqual(Object.keys(restored!).sort(),
    ['case', 'decision', 'note', 'restoreA', 'restoreB', 'sourceSelection']);
});

test('RV1-01 nonselectable sources cannot advertise selection', async () => {
  for (const fixture of ['stale', 'empty', 'auth_error', 'timeout', 'source_failure', 'version_changed'] as const) {
    const reply = structuredClone(fixtures.sources.find((source: { fixture_case: string }) => source.fixture_case === fixture));
    reply.view.can_select = true;
    await assert.rejects(replay(reply).source(fixture), { kind: 'invalid_response' });
  }
});

test('RV1-02 mismatched comparison binding suppresses numbers on both sides', async () => {
  const reply = comparisonSchema.parse(fixtures.comparisons[0]);
  assert.equal(reply.comparison.state, 'comparable');
  assert.deepEqual(await replay(reply).compare(current, alternative), reply);
  assert.deepEqual(state.currentComparison(reply, current, alternative), reply.comparison);
  for (const side of [0, 1] as const) {
    for (const key of comparisonBindingFields) {
      const invalid = structuredClone(reply);
      assert.equal(invalid.comparison.state, 'comparable');
      const binding = invalid.comparison.identities[side].binding;
      Object.assign(binding, { [key]: typeof binding[key] === 'number' ? binding[key] + 1
        : key.endsWith('_hash') ? 'f'.repeat(64) : 'mismatched' });
      await assert.rejects(replay(invalid).compare(current, alternative), { kind: 'binding_mismatch' });
      assert.equal(state.currentComparison(invalid, current, alternative), null);
    }
  }
  assert.equal(state.currentComparison(reply, current, hideResult(alternative)), null);
});
