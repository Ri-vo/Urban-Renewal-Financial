// #244 E2-03: market evidence requests follow the actual binding, not the Session object identity.
import assert from 'node:assert/strict';
import test from 'node:test';
import * as nodeModule from 'node:module';
import React from 'react';
import { act, create, type ReactTestInstance } from 'react-test-renderer';

// The dialog imports its stylesheet; node has no CSS loader, so stylesheets load as empty modules here.
type Load = (url: string, context: unknown, next: (url: string, context: unknown) => unknown) => unknown;
(nodeModule as unknown as { registerHooks(hooks: { load: Load }): void }).registerHooks({
  load: (url, context, next) => url.endsWith('.css') ? { format: 'module', source: '', shortCircuit: true } : next(url, context) });
const { MarketDialog } = await import('../src/features/market/MarketDialog');
Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

const session = (event: number, site = 'site-a') => ({ session_id: 'a'.repeat(32), event_version: event,
  view: { revision: event, snapshot_id: 'b'.repeat(64), mapping: { site_id: site, site_version: 'v1' },
    request: { scenario: { scenario_id: 'scenario', price_rows: [] }, plan: { products: [] } } } }) as never;
const evidence = (name: string) => ({ schema_version: 1, site: { key: 'fixture', names: [name], sources: [] },
  binding: { scope: 'site' }, finance: { automatic_application: false, status: 'evidence_only' },
  indicators: { resale_market: { state: 'available', exploratory_housing_prices: { models: { '84A': { target_exclusive_m2: '84.9' } } } } },
  analysis: { state: 'partial_coverage', evidence_version: 'e-' + name, sample_version: 's-' + name, filters: {}, summary: null, complexes: [] } });
function deferred<T>() {
  let resolve!: (value: T) => void;
  return { promise: new Promise<T>(done => { resolve = done; }), resolve };
}
type Call = { params: URLSearchParams; signal: AbortSignal; reply: ReturnType<typeof deferred<unknown>> };
function api() {
  const calls: Call[] = [];
  const apply = deferred<unknown>();
  return { calls, apply, client: {
    marketEvidence: (params: URLSearchParams, _session: unknown, signal: AbortSignal) => {
      const reply = deferred<unknown>();
      calls.push({ params, signal, reply });
      return reply.promise;
    },
    marketPricePreview: async () => ({ state: 'eligible', candidate: { row_id: 'row', price_krw: 1, approval_ref: 'approval' }, confirmation_token: 'token' }),
    applyMarketPrice: () => apply.promise,
  } };
}
const opener = { isConnected: false, focus() {} } as unknown as HTMLElement;
const flush = async () => { for (let i = 0; i < 4; i += 1) await new Promise(resolve => setTimeout(resolve, 0)); };
type Extra = { onAdopted?: () => void; onAdoptionError?: () => void; projectReference?: 'gocheok4' };
const dialog = (mock: ReturnType<typeof api>, value: unknown, extra: Extra = {}) => <MarketDialog inline api={mock.client as never}
  session={value as never} entry="Screening" opener={opener} onClose={() => {}} adoptionBlocked={false}
  onAdopted={extra.onAdopted ?? (() => {})} onAdoptionError={extra.onAdoptionError ?? (() => {})} projectReference={extra.projectReference} />;
const text = (node: ReactTestInstance): string => node.children.map(child => typeof child === 'string' ? child : text(child)).join('');

test('a replaced Session object with the same binding keeps the single in-flight request', async () => {
  const mock = api();
  let renderer!: ReturnType<typeof create>;
  await act(async () => { renderer = create(dialog(mock, session(1))); await flush(); });
  await act(async () => { renderer.update(dialog(mock, structuredClone(session(1)))); await flush(); });
  // Before #244: 2 requests, and the first was cancelled.
  assert.equal(mock.calls.length, 1);
  assert.equal(mock.calls[0].signal.aborted, false);
  await act(async () => renderer.unmount());
});

test('reference mode does not re-request when only the review Session changes', async () => {
  const mock = api();
  let renderer!: ReturnType<typeof create>;
  await act(async () => { renderer = create(dialog(mock, session(1), { projectReference: 'gocheok4' })); await flush(); });
  assert.equal(mock.calls[0].params.get('site'), 'gocheok4');
  await act(async () => { renderer.update(dialog(mock, session(2), { projectReference: 'gocheok4' })); await flush(); });
  assert.equal(mock.calls.length, 1);
  await act(async () => renderer.unmount());
});

test('a changed binding re-requests, and a late response for the old event version is ignored', async () => {
  const mock = api();
  let renderer!: ReturnType<typeof create>;
  await act(async () => { renderer = create(dialog(mock, session(1))); await flush(); });
  await act(async () => { renderer.update(dialog(mock, session(2))); await flush(); });
  assert.equal(mock.calls.length, 2);
  assert.equal(mock.calls[0].signal.aborted, true);
  assert.equal(mock.calls[1].params.get('event_version'), '2');
  await act(async () => { mock.calls[1].reply.resolve(evidence('new')); await flush(); });
  await act(async () => { mock.calls[0].reply.resolve(evidence('old')); await flush(); });
  const sources = text(renderer.root);
  assert.match(sources, /new/);
  assert.doesNotMatch(sources, /old/);
  // A site mapping change is also part of the binding the reply is checked against.
  await act(async () => { renderer.update(dialog(mock, session(2, 'site-b'))); await flush(); });
  assert.equal(mock.calls.length, 3);
  await act(async () => renderer.unmount());
});

test('an adoption that succeeds after the dialog binding moved on still forces a refresh', async () => {
  const mock = api();
  let adopted = 0, errors = 0;
  const extra = { onAdopted: () => { adopted += 1; }, onAdoptionError: () => { errors += 1; } };
  let renderer!: ReturnType<typeof create>;
  await act(async () => { renderer = create(dialog(mock, session(1), extra)); await flush(); });
  await act(async () => { mock.calls[0].reply.resolve(evidence('new')); await flush(); });
  const housing = renderer.root.findAll(node => node.type === 'select' && node.props.value === '' &&
    node.findAll(option => option.type === 'option' && option.children.includes('84A')).length > 0)[0];
  await act(async () => { housing.props.onChange({ target: { value: '84A' } }); await flush(); });
  await act(async () => { renderer.root.findByProps({ 'data-testid': 'market-adoption' }).props.onClick(); await flush(); });
  await act(async () => { renderer.root.findAll(node => node.type === 'button' && node.children.includes('확인하여 채택'))[0].props.onClick(); await flush(); });
  // The review Session moves on while the server applies the price.
  await act(async () => { renderer.update(dialog(mock, session(2), extra)); await flush(); });
  await act(async () => { mock.apply.resolve(session(3)); await flush(); });
  assert.equal(adopted, 0);
  assert.equal(errors, 1, 'an unconsumed server change must mark the review for refresh');
  await act(async () => renderer.unmount());
});

test('Atlas comparison switches geographic targets while retaining applied lookup filters', async () => {
  const { GeographicMarket } = await import('../src/features/market/GeographicMarket');
  const calls: { query: URLSearchParams; signal: AbortSignal }[] = [];
  const client = { geographicMarket: (query: URLSearchParams, signal: AbortSignal) => {
    calls.push({ query, signal });
    return new Promise(() => {});
  } };
  let renderer!: ReturnType<typeof create>;
  await act(async () => {
    renderer = create(<GeographicMarket
      api={client as never} session={null} lockLocation adoptionBlocked
      onBusy={() => {}} onAdopted={() => {}} onAdoptionError={() => {}}
      comparisonTargets={[
        { id: 'b', location: { label: '신당10구역', region: '서울특별시 중구', point: [127.01, 37.56] } },
        { id: 'a', location: { label: '고척4구역', region: '서울특별시 구로구', point: [126.86, 37.50] } },
      ]}
    />);
  });
  assert.equal(calls[0].query.get('region'), '서울특별시 구로구');
  await act(async () => {
    renderer.root.findAllByType('select').find(select =>
      select.findAllByType('option').some(option => option.props.value === 'direct'))!
      .props.onChange({ target: { value: 'direct' } });
  });
  await act(async () => { renderer.root.findByType('form').props.onSubmit({ preventDefault() {} }); });
  assert.equal(calls[1].query.get('deal'), 'direct');
  await act(async () => {
    renderer.root.findByProps({ 'aria-label': '비교 사업지 시장 분석' }).findAllByType('button')[0].props.onClick();
  });
  assert.equal(calls[1].signal.aborted, true);
  assert.equal(calls[2].query.get('region'), '서울특별시 중구');
  assert.equal(calls[2].query.get('point'), '127.01,37.56');
  const filters = (query: URLSearchParams) => Array.from(query).filter(([key]) => !['point', 'region'].includes(key));
  assert.deepEqual(filters(calls[2].query), filters(calls[1].query));
  await act(async () => renderer.unmount());
});