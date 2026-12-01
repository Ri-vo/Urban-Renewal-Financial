import assert from 'node:assert/strict';
import test from 'node:test';
import { loadLayer, planningViewportSupported } from '../src/features/site-selection/atlas-layers';

test('layer clients use actual viewport and their own API parameters', async () => {
  const previous = globalThis.fetch;
  const urls: URL[] = [];
  globalThis.fetch = async input => {
    const url = new URL(String(input), 'http://local');
    urls.push(url);
    const common = { type: 'FeatureCollection', features: [], coverage: 'unknown' };
    const body = url.pathname.endsWith('buildings')
      ? { ...common, state: 'zoom_in_required', source_editions: [], partial_reasons: [] }
      : { ...common, state: 'no_result', layer: 'LT_C_UQ111', extent: [126.1, 37.1, 126.2, 37.2],
        source: 'fixture', observed_at: null, reference_date: null };
    return new Response(JSON.stringify(body), { status: 200 });
  };
  try {
    const view = { bounds: [126.1, 37.1, 126.2, 37.2] as [number, number, number, number], zoom: 15.75 };
    const building = await loadLayer('buildings', view, new AbortController().signal);
    const planning = await loadLayer('LT_C_UQ111', view, new AbortController().signal);
    assert.equal(urls[0].searchParams.get('bbox'), '126.1,37.1,126.2,37.2');
    assert.equal(urls[0].searchParams.get('zoom'), '15.75');
    assert.equal(urls[1].searchParams.get('layer'), 'LT_C_UQ111');
    assert.equal(urls[1].searchParams.has('zoom'), false);
    assert.equal(urls[1].searchParams.get('bbox'), urls[0].searchParams.get('bbox'));
    assert.match(building.status, /제한/);
    assert.match(planning.status, /0건/);
  } finally {
    globalThis.fetch = previous;
  }
});

test('planning does not request a viewport outside the provider extent or area limit', () => {
  assert.equal(planningViewportSupported({ bounds: [126.8, 37.48, 126.83, 37.51], zoom: 15 }), true);
  assert.equal(planningViewportSupported({ bounds: [126.8, 37.48, 126.84, 37.52], zoom: 15 }), false);
  assert.equal(planningViewportSupported({ bounds: [123.99, 37.48, 124.01, 37.5], zoom: 17 }), false);
});
