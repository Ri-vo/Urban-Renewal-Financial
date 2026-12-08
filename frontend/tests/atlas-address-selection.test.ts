import assert from 'node:assert/strict';
import test from 'node:test';
import { isExactAddress, loadCandidateParcels, loadParcelDetails, parcelFailure, resolvePnu, searchParcels } from '../src/features/site-selection/parcel-data';
import { LatestRequest } from '../src/api';

const A = '4121010200102220001';
const B = '4121010200102290002';
const road = '경기도 광명시 시청로 20';
const row = (pnu: string | null, road_address = road, different_road = false) =>
  ({ road_address, lot_address: '경기도 광명시 철산동 222-1', pnu, different_road });
const collection = (state: string, candidates: unknown[] = []) => ({ type: 'FeatureCollection', state, features: [], candidates });
const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });
const signal = () => new AbortController().signal;

// Synthetic provider payloads. These are regression fixtures, never Live evidence.
test('unique exact address resolves only its PNU; lot address and 19 digit string survive parsing', async t => {
  const calls: string[] = [];
  t.mock.method(globalThis, 'fetch', async (url: string) => {
    calls.push(url);
    return json(url.includes('pnu=') ? collection('unmatched') : collection('candidates', [row(A), row(B, '시청로28번길 20', true)]));
  });
  assert.equal((await searchParcels('경기 광명시 시청로 20', signal())).state, 'unmatched');
  assert.equal(new URL(calls[1], 'http://fixture').searchParams.get('pnu'), A);
  assert.equal(calls.length, 2);
});

test('multi-page address results require explicit navigation and selection', async t => {
  const calls: URL[] = [];
  t.mock.method(globalThis, 'fetch', async (url: string) => {
    const request = new URL(url, 'http://fixture');
    calls.push(request);
    if (request.searchParams.has('pnu')) return json(collection('unmatched'));
    const page = Number(request.searchParams.get('page') ?? '1');
    return json({ ...collection('candidates', [row(page === 1 ? A : B)]),
      pagination: { page, page_size: 20, total_count: 21, has_next: page === 1 } });
  });
  const first = await searchParcels(road, signal());
  assert.equal(first.pagination?.has_next, true);
  assert.equal(calls.length, 1);
  const next = await searchParcels(road, signal(), 2);
  assert.equal(next.pagination?.page, 2);
  assert.equal(next.candidates[0].pnu, B);
  assert.equal(calls.length, 2);
  await resolvePnu(B, signal());
  assert.equal(calls[2].searchParams.get('pnu'), B);
});

test('multiple exact candidates require explicit choice; non-exact and invalid PNU are not selectable', async t => {
  let calls = 0;
  t.mock.method(globalThis, 'fetch', async () => { calls++; return json(collection('candidates', [row(A), row(B), row('invalid'), row(null), row(A, '다른로 20', true)])); });
  const reply = await searchParcels(road, signal());
  assert.equal(reply.state, 'candidates');
  assert.equal(calls, 1);
  assert.equal(reply.candidates[0].lot_address, '경기도 광명시 철산동 222-1');
  assert.equal(reply.candidates[2].pnu, null);
  assert.deepEqual(reply.candidates.filter(c => isExactAddress(c, road) && c.pnu).map(c => c.pnu), [A, B]);
  assert.equal(isExactAddress(row(A), ''), false);
});

for (const [state, reason] of [['unmatched', undefined], ['address_retryable', 'rate_limited'], ['address_retryable', 'provider_http_failure'], ['address_service_unavailable', 'missing_credentials'], ['address_service_unavailable', 'access_denied']] as const) {
  test(`preserves ${state}/${reason ?? 'zero'} without fallback`, async t => {
    t.mock.method(globalThis, 'fetch', async () => json({ ...collection(state), reason }));
    const reply = await searchParcels(road, signal());
    assert.equal(reply.state, state);
    assert.equal(reply.reason, reason);
    assert.deepEqual(reply.features, []);
  });
}

test('PNU response identity mismatch, inventory 503 and stale edition 409 fail closed', async t => {
  const feature = { type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[126,37],[126.1,37],[126.1,37.1],[126,37]]] }, properties: { pnu: B, source_edition: 'fixture-v1' } };
  const mock = t.mock.method(globalThis, 'fetch', async () => json({ ...collection('matched'), features: [feature] }));
  await assert.rejects(resolvePnu(A, signal()), /atlas_address_identity_mismatch/);
  mock.mock.mockImplementation(async () => json({ error: 'inventory_unconfigured' }, 503));
  await assert.rejects(resolvePnu(A, signal()), /inventory_unconfigured/);
  mock.mock.mockImplementation(async () => json({ error: 'edition_conflict' }, 409));
  await assert.rejects(loadParcelDetails(feature as never, signal()), /atlas_http_409/);
  assert.match(parcelFailure(Error('atlas_http_409')), /판본 불일치/);
});

test('cancel and re-search discard late responses even when transport ignores abort', async () => {
  const request = new LatestRequest();
  let release!: (value: string) => void;
  const published: unknown[] = [];
  const slow = request.run(() => new Promise<string>(resolve => { release = resolve; }), value => published.push(value));
  request.invalidate();
  await request.run(async () => 'new', value => published.push(value));
  release('old');
  await slow;
  assert.deepEqual(published, [{ value: 'new' }]);
});


test('candidate geometry preserves edition-bound official evidence without requiring a complete parcel set', async t => {
  const { officialParcelIds } = await import('../src/features/site-selection/atlas-viewport');
  const site = 'fixture:site';
  const row = { pnu: A, site_id: site, site_name: 'Synthetic site', source_version: 'v1',
    pnu_identity: { status: 'success' }, official_membership: { status: 'success' } };
  const evidence = { mode: 'recorded', state: 'incomplete', relationships: [row] };
  const parcel = { type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[126,37],[126.1,37],[126.1,37.1],[126,37]]] },
    properties: { pnu: A, source_edition: 'fixture', membership: evidence } };
  t.mock.method(globalThis, 'fetch', async () => json({ ...collection('ok'), queried_site_id: site,
    membership: evidence, features: [parcel] }));
  const result = await loadCandidateParcels(site, signal());
  assert.deepEqual([...officialParcelIds(result, site, 'v1', new Set([A]))], [A]);
  assert.equal(officialParcelIds(result, site, 'other', new Set([A])).size, 0);
});
