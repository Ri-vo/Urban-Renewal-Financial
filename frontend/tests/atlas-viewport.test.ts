import assert from 'node:assert/strict';
import test from 'node:test';
import { mergeParcels, officialParcelIds, parcelCacheScale, ViewportRequests, viewportStatus } from '../src/features/site-selection/atlas-viewport';
import { SpatialCache, SPATIAL_REQUEST_DEBOUNCE_MS } from '../src/features/site-selection/atlas-spatial-cache';
import { parcelGeoJSON } from '../src/features/site-selection/atlas-map-geometry';
import type { ParcelFeature } from '../src/features/site-selection/parcel-data';
import type { AtlasViewport } from '../src/features/site-selection/AtlasMapCanvas';

const feature = (pnu: string, edition = 'v1') => ({
  type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[0, 0], [1, 0], [1, 1], [0, 0]]] },
  properties: { pnu, source_edition: edition },
}) as ParcelFeature;
const view: AtlasViewport = { bounds: [126, 37, 127, 38], zoom: 17.2 };
const reply: Awaited<ReturnType<typeof import('../src/features/site-selection/parcel-data').loadViewportParcels>> = { type: 'FeatureCollection', state: 'ok', coverage: 'full', features: [] };

test('viewport requests pass exact bounds and zoom, deduplicate, abort and reject stale results', async () => {
  const pending: Array<{ signal: AbortSignal; resolve: (value: typeof reply) => void }> = [];
  const received: unknown[] = [];
  const requests = new ViewportRequests(async (bounds, zoom, signal) => {
    received.push([bounds, zoom]);
    return new Promise(resolve => pending.push({ signal, resolve }));
  });
  const published: unknown[] = [];
  const wait = () => new Promise<void>(resolve => setTimeout(resolve, SPATIAL_REQUEST_DEBOUNCE_MS + 20));
  const superseded = requests.request({ ...view, zoom: 16 }, value => published.push(value));
  const first = requests.request(view, value => published.push(value));
  await superseded;
  await requests.request(view, value => published.push(value));
  assert.equal(pending.length, 0);
  await wait();
  assert.equal(pending.length, 1);
  const next = { ...view, zoom: 18 };
  const second = requests.request(next, value => published.push(value));
  assert.equal(pending[0].signal.aborted, true);
  pending[0].resolve(reply);
  await wait();
  pending[1].resolve({ ...reply, coverage: 'partial' });
  await Promise.all([first, second]);
  assert.deepEqual(received, [[view.bounds, 17.2], [view.bounds, 18]]);
  assert.equal(published.length, 1);
  assert.equal((published[0] as { coverage: string }).coverage, 'partial');
  requests.invalidate();
  const third = requests.request(next, () => {});
  await wait();
  assert.equal(pending.length, 3);
  pending[2].resolve(reply);
  await third;
});

test('spatial cache retains complete entries only within the configured TTL and edition', () => {
  const cache = new SpatialCache<string>(60_000);
  cache.put(view, 'v1', 'v1', 4, 0);
  assert.equal(cache.get(view, parcelCacheScale, 59_999)?.data, 'v1');
  assert.equal(cache.get(view, parcelCacheScale, 60_000), undefined);
  cache.put(view, 'v1', 'v1', 4, 60_000);
  cache.observeEdition('v2');
  assert.equal(cache.get(view, parcelCacheScale, 60_001), undefined);
});

test('candidate merge rejects edition conflicts and preserves independent selected and membership styling', () => {
  const reference = feature('a');
  const visible = feature('a');
  const general = feature('b');
  assert.deepEqual(mergeParcels([reference], [visible, general]).features, [visible, general]);
  const conflict = mergeParcels([reference], [feature('a', 'v2'), general]);
  assert.deepEqual(conflict.features, [general]);
  assert.deepEqual([...conflict.conflicts], ['a']);
  const result = parcelGeoJSON([reference], new Set(['a']), new Set(['a']), new Set(['a']));
  assert.deepEqual(result.features[0].properties, { pnu: 'a', selected: true, reference: true, official: true, search: false });
});

test('viewport statuses distinguish limits, coverage, empty results and failures', () => {
  assert.match(viewportStatus(null), /失敗|실패/);
  assert.match(viewportStatus({ ...reply, features: [], coverage: 'outside' }), /지원 범위 밖/);
  assert.match(viewportStatus(reply), /0건/);
  assert.match(viewportStatus({ ...reply, state: 'partial', coverage: 'partial', reason: 'feature_limit', features: [feature('a')] }), /일부 필지/);
  assert.match(viewportStatus({ ...reply, state: 'zoom_in_required', reason: 'insufficient_zoom' }), /확대가 필요/);
  assert.match(viewportStatus({ ...reply, state: 'zoom_in_required', reason: 'feature_limit' }), /건수 한도/);
});

test('official classification uses parcel-edition-bound recorded evidence', () => {
  const row = { pnu: 'a', site_id: 'site', site_name: 'Site', source_version: 'v1',
    pnu_identity: { status: 'success' as const }, official_membership: { status: 'success' as const } };
  const evidence = { mode: 'recorded' as const, state: 'incomplete', relationships: [row] };
  const parcel = { ...feature('a'), properties: { ...feature('a').properties, membership: evidence } };
  assert.deepEqual([...officialParcelIds([parcel], 'site', 'v1', new Set(['a']))], ['a']);
  assert.equal(officialParcelIds([parcel], 'other', 'v1', new Set(['a'])).size, 0);
  assert.equal(officialParcelIds([parcel], 'site', 'v2', new Set(['a'])).size, 0);
  assert.equal(officialParcelIds([parcel], 'site', 'v1', new Set()).size, 0);
  const blocked = { ...parcel, properties: { ...parcel.properties, membership: { ...evidence,
    relationships: [{ ...row, official_membership: { status: 'blocked' as const } }] } } };
  assert.equal(officialParcelIds([blocked], 'site', 'v1', new Set(['a'])).size, 0);
});


test('display endpoint accepts partial zoom-15 features without membership', async () => {
  const { loadViewportParcels } = await import('../src/features/site-selection/parcel-data');
  const original = globalThis.fetch;
  const pnu = '1153010600101480001';
  try {
    globalThis.fetch = async (input) => {
      assert.match(String(input), /display-parcels\?bbox=.*zoom=15/);
      return new Response(JSON.stringify({ ...reply, state: 'partial', coverage: 'partial',
        reason: 'feature_limit', features: [feature(pnu)] }), { status: 200 });
    };
    const data = await loadViewportParcels([126.8, 37.4, 126.81, 37.41], 15, new AbortController().signal);
    assert.equal(data.state, 'partial');
    assert.equal(data.features[0].properties.pnu, pnu);
    assert.equal(data.features[0].properties.source_edition, 'v1');
    assert.equal(data.features[0].properties.membership, undefined);
    assert.equal(parcelGeoJSON(data.features, new Set([pnu])).features.length, 1);
  } finally { globalThis.fetch = original; }
});


test('buffered parcel acquisitions reuse geometry on small pans and revisits', async () => {
  const view: AtlasViewport = { bounds: [126.8, 37.48, 126.81, 37.49], zoom: 17 };
  const nearby: AtlasViewport = { bounds: [126.801, 37.48, 126.811, 37.49], zoom: 17 };
  const far: AtlasViewport = { bounds: [126.9, 37.48, 126.91, 37.49], zoom: 17 };
  const fetched: AtlasViewport['bounds'][] = [];
  let edition = 'v1';
  const requests = new ViewportRequests(async bounds => {
    fetched.push(bounds);
    return { ...reply, features: [feature('a', edition)] };
  });
  const received: Array<typeof reply | null> = [];
  const receive = (data: typeof reply | null) => received.push(data);
  for (const next of [view, nearby, far, view]) await requests.request(next, receive);
  assert.equal(fetched.length, 2);
  assert.ok(fetched[0][0] < view.bounds[0] && fetched[0][2] > nearby.bounds[2]);
  assert.equal(received[0], received[1]);
  assert.equal(received[0], received[3]);
  edition = 'v2';
  await requests.request({ ...far, zoom: 16 }, receive);
  await requests.request(view, receive);
  assert.equal(fetched.length, 4);
  assert.equal(received.at(-1)?.features[0].properties.source_edition, 'v2');
});

test('truncated buffered parcels retry the visible bounds and cannot satisfy a nearby pan', async () => {
  const view: AtlasViewport = { bounds: [126.8, 37.48, 126.81, 37.49], zoom: 17 };
  const fetched: AtlasViewport['bounds'][] = [];
  const requests = new ViewportRequests(async bounds => {
    fetched.push(bounds);
    return { ...reply, state: 'partial', coverage: 'partial', reason: 'feature_limit', features: [feature('a')] };
  });
  await requests.request(view, () => {});
  assert.deepEqual(fetched[1], view.bounds);
  await requests.request({ ...view, bounds: [126.801, 37.48, 126.811, 37.49] }, () => {});
  assert.equal(fetched.length, 4);
});

test('C1 parcelCacheScale isolates zoom 14 simplified, zoom 15-16 interactive, and zoom 17+ original tiers', async () => {
  assert.equal(parcelCacheScale(14), 0);
  assert.equal(parcelCacheScale(14.9), 0);
  assert.equal(parcelCacheScale(15), 1);
  assert.equal(parcelCacheScale(16.9), 1);
  assert.equal(parcelCacheScale(17), 2);
  const fetchedZooms: number[] = [];
  const requests = new ViewportRequests(async (_bounds, zoom) => {
    fetchedZooms.push(zoom);
    return { ...reply, features: [feature('a')] };
  });
  const baseBounds: AtlasViewport['bounds'] = [126.8, 37.48, 126.805, 37.485];
  await requests.request({ bounds: baseBounds, zoom: 14.5 }, () => {});
  await requests.request({ bounds: baseBounds, zoom: 15.2 }, () => {});
  await requests.request({ bounds: baseBounds, zoom: 16.4 }, () => {});
  await requests.request({ bounds: baseBounds, zoom: 17.1 }, () => {});
  assert.deepEqual(fetchedZooms, [14.5, 15.2, 17.1]);
});


test('failed viewport does not automatically retry identical resize reports; explicit retry and movement work', async () => {
  let calls = 0;
  const published: unknown[] = [];
  const requests = new ViewportRequests(async () => {
    calls++;
    if (calls === 1 || calls === 3) throw new Error('HTTP 502');
    return reply;
  });
  const receive = (value: typeof reply | null) => published.push(value);
  await requests.request(view, receive);
  await requests.request({ ...view, bounds: [...view.bounds] }, receive);
  assert.equal(calls, 1);
  assert.deepEqual(published, [null]);
  requests.invalidate();
  await requests.request(view, receive);
  assert.equal(calls, 2);
  assert.equal(published.at(-1), reply);
  const moved = { ...view, zoom: 18 };
  await requests.request(moved, receive);
  await requests.request(moved, receive);
  assert.equal(calls, 3);
  await requests.request(view, receive);
  assert.equal(calls, 4);
});
