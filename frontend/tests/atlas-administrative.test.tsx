import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { useAtlasLayers } from '../src/features/site-selection/atlas-layers';
import type { AtlasViewport } from '../src/features/site-selection/AtlasMapCanvas';

test('administrative layer rejects stale viewport results and can recover independently', async () => {
  const oldFetch = globalThis.fetch;
  const oldWindow = globalThis.window;
  Object.assign(globalThis, { window: globalThis, IS_REACT_ACT_ENVIRONMENT: true });
  const requests: Array<{ signal: AbortSignal; url: URL; resolve: (response: Response) => void }> = [];
  globalThis.fetch = (input, init) => new Promise(resolve => {
    requests.push({ signal: init!.signal as AbortSignal, url: new URL(String(input), 'http://local'), resolve });
  });
  const wait = () => new Promise<void>(resolve => setTimeout(resolve, 230));
  const response = (state: string) => new Response(JSON.stringify({
    type: 'FeatureCollection', state, coverage: 'unknown', level: 'sigungu', source: null, features: [],
  }));
  let renderer: ReactTestRenderer;
  let latest: ReturnType<typeof useAtlasLayers>;
  const view: AtlasViewport = { bounds: [126, 37, 127, 38], zoom: 10 };
  function Harness({ viewport }: { viewport: AtlasViewport }) {
    latest = useAtlasLayers(true, viewport, 'site', '', false);
    return <>{latest.primaryControls}{latest.controls}</>;
  }
  const togglePrimary = (label: string) =>
    renderer!.root.findAllByType('button').find(button => button.children.includes(label))!.props.onClick();
  try {
    await act(async () => { renderer = create(<Harness viewport={view} />); });
    await act(async () => {
      renderer!.root.findAllByType('input')[0].props.onChange({ currentTarget: { checked: false } });
      togglePrimary('용도지역');
    });
    await act(wait);
    assert.equal(requests.length, 0);
    const admin = renderer!.root.findAllByType('input')[0];
    await act(async () => { admin.props.onChange({ currentTarget: { checked: true } }); });
    await act(wait);
    assert.equal(requests[0].url.pathname, '/api/atlas/administrative-boundaries');
    assert.equal(requests[0].url.searchParams.get('zoom'), '10');
    await act(async () => { renderer!.update(<Harness viewport={{ bounds: [125, 34, 128, 38], zoom: 6 }} />); });
    await act(wait);
    assert.equal(requests.length, 1);
    assert.equal(requests[0].signal.aborted, false);
    const moved: AtlasViewport = { bounds: [126.1, 37, 127, 38], zoom: 13 };
    await act(async () => { renderer!.update(<Harness viewport={moved} />); });
    assert.equal(requests[0].signal.aborted, true);
    await act(wait);
    await act(async () => {
      requests[0].resolve(response('ok'));
      requests[1].resolve(response('unavailable'));
      await Promise.resolve();
    });
    assert.equal(latest!.administrative, undefined);
    const retry = renderer!.root.findAllByType('button').find(button => button.children.includes('행정경계 다시 조회'));
    assert.ok(retry);
    await act(async () => { retry!.props.onClick(); });
    await act(wait);
    await act(async () => { requests[2].resolve(response('empty')); await Promise.resolve(); });
    assert.equal((latest! as ReturnType<typeof useAtlasLayers>).administrative?.features.length, 0);
    await act(async () => { admin.props.onChange({ currentTarget: { checked: false } }); });
    await act(wait);
    assert.equal(requests.length, 3);
    await act(async () => { renderer!.unmount(); });
  } finally {
    globalThis.fetch = oldFetch;
    Object.assign(globalThis, { window: oldWindow, IS_REACT_ACT_ENVIRONMENT: false });
  }
});

test('stale conflict updates selection highlight without changing geometry or selection', async () => {
  const { useSelectedParcelIds, mergeParcels } = await import('../src/features/site-selection/atlas-viewport');
  const row = { type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[0, 0], [1, 0], [1, 1], [0, 0]]] },
    properties: { pnu: 'a', source_edition: 'v1' } } as import('../src/features/site-selection/parcel-data').ParcelFeature;
  const selection = { a: row };
  const merged = mergeParcels([row]);
  let value = new Set<string>();
  let renderer: ReactTestRenderer;
  function Selection({ stale }: { stale: Set<string> }) {
    value = useSelectedParcelIds(selection, merged, stale);
    return null;
  }
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  try {
    await act(async () => { renderer = create(<Selection stale={new Set()} />); });
    assert.deepEqual([...value], ['a']);
    await act(async () => { renderer!.update(<Selection stale={new Set(['a'])} />); });
    assert.equal(value.size, 0);
    await act(async () => { renderer!.unmount(); });
  } finally {
    Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: false });
  }
});
