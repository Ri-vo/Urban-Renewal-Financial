import assert from 'node:assert/strict';
import test from 'node:test';
import { ParcelDetailRequests } from '../src/features/site-selection/parcel-details-requests';
import { mergeParcels, recordSelectionConflicts, selectedMapArea } from '../src/features/site-selection/atlas-viewport';
import type { ParcelDetails, ParcelFeature } from '../src/features/site-selection/parcel-data';

const feature = (pnu: string, edition = 'v1') => ({
  type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[0, 0], [1, 0], [1, 1], [0, 0]]] },
  properties: { pnu, source_edition: edition, map_area_m2: 10 },
}) as ParcelFeature;
const detail = (pnu: string, edition = 'v1') => ({ pnu, source_edition: edition } as ParcelDetails);

test('search geometry survives empty view and conflicts remain until explicitly reselected', () => {
  const a = feature('a');
  const b = feature('b');
  assert.deepEqual(mergeParcels([], [a], []).features, [a]);
  const conflict = mergeParcels([a], [feature('a', 'v2')], []);
  assert.deepEqual(conflict.features, []);
  assert.deepEqual([...conflict.conflicts], ['a']);
  const selected = { a, b };
  const stale = recordSelectionConflicts(new Set(), selected, [], conflict.conflicts);
  assert.deepEqual([...stale], ['a']);
  assert.equal(selectedMapArea(a, stale), null);
  assert.equal(selectedMapArea(b, stale), 10);
  assert.deepEqual([...recordSelectionConflicts(stale, selected, [])], ['a']);
  assert.deepEqual([...recordSelectionConflicts(stale, { b }, [])], []);
  assert.deepEqual([...recordSelectionConflicts(new Set(), selected, [feature('a', 'v2')])], ['a']);
});

test('detail requests share in-flight work, cache search results, selectively cancel and invalidate', async () => {
  const calls: Array<{ signal: AbortSignal; resolve: (value: ParcelDetails | null) => void }> = [];
  const requests = new ParcelDetailRequests((_feature, signal) => new Promise(resolve => calls.push({ signal, resolve })), 2);
  const search = new AbortController();
  const selection = new AbortController();
  const first = requests.get(feature('a'), search.signal);
  const second = requests.get(feature('a'), selection.signal);
  assert.equal(calls.length, 1);
  search.abort();
  await assert.rejects(first, { name: 'AbortError' });
  assert.equal(calls[0].signal.aborted, false);
  calls[0].resolve(detail('a'));
  assert.deepEqual(await second, detail('a'));
  await requests.get(feature('a'), new AbortController().signal);
  assert.equal(calls.length, 1);
  requests.invalidate('a', 'v2');
  const next = requests.get(feature('a', 'v2'), new AbortController().signal);
  assert.equal(calls.length, 2);
  requests.invalidate('a');
  assert.equal(calls[1].signal.aborted, true);
  calls[1].resolve(detail('a', 'v2'));
  await assert.rejects(next, { name: 'AbortError' });
  const retry = requests.get(feature('a', 'v2'), new AbortController().signal);
  assert.equal(calls.length, 3);
  calls[2].resolve(detail('a', 'v2'));
  await retry;
  requests.clear();
});

test('detail cache stays bounded and evicts oldest verified entries', async () => {
  let count = 0;
  const requests = new ParcelDetailRequests(async row => { count++; return detail(row.properties.pnu); }, 2);
  for (const id of ['a', 'b', 'c', 'a']) await requests.get(feature(id), new AbortController().signal);
  assert.equal(count, 4);
});
