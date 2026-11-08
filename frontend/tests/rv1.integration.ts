import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { test } from 'node:test';
import { createContext, runInContext } from 'node:vm';
import { createApiClient, LatestRequest } from '../src/api';
import { comparisonBindingFields, comparisonSchema, sessionSchema } from '../src/contracts';
import type { Session, SourceCase } from '../src/contracts';
import { createStateAdapters, hideResult } from '../src/state';
import type { LegacyState } from '../src/state';

const legacy = createRequire(import.meta.url)('../../services/review_ui/state.js') as LegacyState;
const state = createStateAdapters(legacy);
const fixtures = JSON.parse(readFileSync(0, 'utf8'));
const [, , current, alternative] = fixtures.sessions.map((value: unknown) => sessionSchema.parse(value));
const origin = process.argv[2];
const api = createApiClient({ fetch: (path, options) => fetch(new URL(String(path), origin), options) });
const replay = (reply: unknown) => createApiClient({ fetch: async () => Response.json(reply) });

class Element {
  private text = '';
  private children: Element[] = [];
  hidden = false;
  value = '';
  get textContent(): string { return this.text + this.children.map(child => child.textContent).join(' '); }
  set textContent(value: string) { this.text = value; this.children = []; }
  append(...children: Element[]) { this.children.push(...children); }
  replaceChildren(...children: Element[]) { this.text = ''; this.children = children; }
}

const elements = new Map<string, Element>();
function get(id: string) {
  let element = elements.get(id);
  if (!element) elements.set(id, element = new Element());
  return element;
}
const vm = createContext({
  window: { ReviewState: legacy, addEventListener() {} },
  document: { getElementById: get, createElement: () => new Element() },
  sessionStorage: { getItem: () => null },
});
runInContext(readFileSync(new URL('../../services/review_ui/app.js', import.meta.url), 'utf8'), vm);

function render(session: Session) {
  vm.envelope = structuredClone(session);
  runInContext('state.b = envelope; render()', vm);
}

test('source preview and React data preserve empty, failed, stale, mock and recorded evidence', async () => {
  const cases: [SourceCase, string, boolean, RegExp][] = [
    ['recorded', 'ready', true, /recorded\/ready.*housing_total: 983 · observed/s],
    ['mock', 'ready', true, /mock\/ready/],
    ['empty', 'empty', false, /정상 조회 0건/],
    ['auth_error', 'auth_error', false, /조회 실패\/미확인 · 건수 미산정/],
    ['stale', 'stale', false, /조회 freshness stale/],
  ];
  for (const [key, status, selectable, label] of cases) {
    vm.reply = fixtures.sources.find((source: { fixture_case: string }) => source.fixture_case === key);
    runInContext('inspected = reply; showSource()', vm);
    assert.match(get('sourcePreview').textContent, label);
    assert.equal(!get('selectSourcePlan').hidden, selectable);
    const reply = await replay(vm.reply).source(key);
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
    render(selected);
    assert.match(get('source').textContent, /housing_total: 983 · observed/);
    assert.match(get('source').textContent, /geometry: Unknown/);
    assert.match(get('brief').textContent, /Assumed:.*Observed:/s);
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
      assert.match(get('source').textContent, new RegExp(label));
      const malformed = structuredClone(selected);
      Reflect.deleteProperty(malformed.view.claim_boundary.axes, axis);
      assert.equal(sessionSchema.safeParse(malformed).success, false);
    }
  } finally {
    await api.delete(selected);
  }
});

test('finance display and adapters suppress guarded runs and preserve zero on a current run', async () => {
  render(current);
  assert.equal(runInContext('num(null)', vm), '미산정');
  assert.equal(runInContext('num(0)', vm), '0');
  assert.equal(state.currentResult(current)?.periods[0].cash_deficit, 0);
  assert.match(get('finance').textContent, /월말 현금/);

  const initial = await api.create('synthetic');
  let latest = initial;
  try {
    vm.baseline = alternative;
    vm.comparison = fixtures.comparisons[0].comparison;
    runInContext('state.a = baseline; state.comparison = comparison', vm);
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
      render(latest);
      assert.match(get('brief').textContent, label);
      assert.doesNotMatch(get('finance').textContent, /월말 현금/);
      assert.match(get('comparison').textContent, /비교 불가/);
      assert.equal(state.currentComparison(comparisonSchema.parse(fixtures.comparisons[0]), latest, alternative), null);
      assert.doesNotMatch(get('brief').textContent, /최종 현금 변화/);
      latest = await api.command(latest, { operation: 'undo' });
      assert.equal(latest.view.calculation_state, 'stale');
      assert.equal(state.currentResult(latest), null);
      render(latest);
      assert.match(get('finance').textContent, /미산정/);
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

  const storage = JSON.parse(state.saveInputs({ case: 'synthetic', a: current, b: alternative, decision: 'hold', note: 'review' }));
  const raw = JSON.stringify({ ...storage, version: 'old-ui', a: current, comparison: fixtures.comparisons[0] });
  const restored = state.restoreInputs(raw);
  assert.deepEqual(restored, legacy.restore(raw));
  assert.equal(restored?.versionChanged, true);
  assert.deepEqual(Object.keys(restored!).sort(),
    ['case', 'decision', 'note', 'restoreA', 'restoreB', 'sourceSelection', 'versionChanged']);
});

test('RV1-01 nonselectable sources cannot advertise selection', async () => {
  for (const fixture of ['stale', 'empty', 'auth_error', 'timeout', 'source_failure', 'version_changed'] as const) {
    const reply = structuredClone(fixtures.sources.find((source: { fixture_case: string }) => source.fixture_case === fixture));
    reply.view.can_select = true;
    vm.reply = reply;
    runInContext('inspected = reply; showSource()', vm);
    assert.equal(get('selectSourcePlan').hidden, true);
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
