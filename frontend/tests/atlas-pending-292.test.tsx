import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { useAtlasLayers } from '../src/features/site-selection/atlas-layers';
import { bufferedViewport, SPATIAL_REQUEST_DEBOUNCE_MS } from '../src/features/site-selection/atlas-spatial-cache';
import type { AtlasViewport } from '../src/features/site-selection/AtlasMapCanvas';

test('same buffered in-flight layer is shared; superseded views and unmount abort', async () => {
  const oldFetch = globalThis.fetch, oldWindow = globalThis.window;
  Object.assign(globalThis, { window: globalThis, IS_REACT_ACT_ENVIRONMENT: true });
  const calls: { url: URL; signal: AbortSignal; resolve: (value: Response) => void }[] = [];
  globalThis.fetch = (input, init) => new Promise(resolve => calls.push({ url: new URL(String(input), 'http://local'), signal: init!.signal!, resolve }));
  const base: AtlasViewport = { bounds: [126.9, 37.5, 126.91, 37.51], zoom: 15 };
  const moved: AtlasViewport = { ...base, bounds: base.bounds.map(v => v + 0.000001) as AtlasViewport['bounds'] };
  assert.deepEqual(bufferedViewport(base).bounds, bufferedViewport(moved).bounds);
  let latest: ReturnType<typeof useAtlasLayers>, renderer: ReactTestRenderer;
  function Harness({ view, version = '' }: { view: AtlasViewport; version?: string }) {
    latest = useAtlasLayers(true, view, 'site', version, false);
    return <>{latest.primaryControls}{latest.controls}</>;
  }
  const wait = () => new Promise<void>(resolve => setTimeout(resolve, SPATIAL_REQUEST_DEBOUNCE_MS + 25));
  const reply = (i: number) => new Response(JSON.stringify({ type: 'FeatureCollection', features: i === 0 ? [{ type: 'Feature', properties: { label: 'old' }, geometry: { type: 'Polygon', coordinates: [[[126,37],[127,37],[127,38],[126,37]]] } }] : [], coverage: 'full', state: i === 0 ? 'ok' : 'no_result', layer: 'LT_C_UQ111', extent: calls[i].url.searchParams.get('bbox')!.split(',').map(Number), source: 'fixture', observed_at: null, reference_date: null, dataset_edition: 'v1' }));
  try {
    await act(async () => { renderer = create(<Harness view={base} />); });
    await act(async () => {
      renderer!.root.findAllByType('input')[0].props.onChange({ currentTarget: { checked: false } });
      renderer!.root.findAllByType('button').find(button => button.children.includes('건물'))!.props.onClick();
    });
    await act(wait);
    assert.equal(calls.length, 1);
    await act(async () => { renderer!.update(<Harness view={moved} />); });
    await act(wait);
    assert.equal(calls.length, 1, 'small move should reuse the in-flight buffer');
    assert.equal(calls[0].signal.aborted, false);
    const far: AtlasViewport = { ...base, bounds: [127, 37.5, 127.01, 37.51] };
    await act(async () => { renderer!.update(<Harness view={far} />); });
    assert.equal(calls[0].signal.aborted, true);
    await act(wait);
    await act(async () => { calls[0].resolve(reply(0)); await Promise.resolve(); });
    assert.equal(latest!.planning.features.length, 0);
    await act(async () => { calls[1].resolve(reply(1)); await Promise.resolve(); });
    await act(async () => { renderer!.update(<Harness view={far} version="new" />); });
    await act(wait);
    assert.equal(calls.length, 3, 'version invalidates completed cache');
    await act(async () => { renderer!.unmount(); });
    assert.equal(calls[2].signal.aborted, true);
  } finally { globalThis.fetch = oldFetch; Object.assign(globalThis, { window: oldWindow, IS_REACT_ACT_ENVIRONMENT: false }); }
});

test('shared clipped buffer retries latest exact extent and cancels its obsolete fallback', async () => {
  const oldFetch = globalThis.fetch, oldWindow = globalThis.window;
  Object.assign(globalThis, { window: globalThis, IS_REACT_ACT_ENVIRONMENT: true });
  const calls: { url: URL; signal: AbortSignal; resolve: (value: Response) => void }[] = [];
  globalThis.fetch = (input, init) => new Promise(resolve => calls.push({ url: new URL(String(input), 'http://local'), signal: init!.signal!, resolve }));
  const base: AtlasViewport = { bounds: [126.9, 37.5, 126.91, 37.51], zoom: 15 };
  const move = (delta: number): AtlasViewport => ({ ...base, bounds: base.bounds.map(v => v + delta) as AtlasViewport['bounds'] });
  let renderer: ReactTestRenderer;
  let latest: ReturnType<typeof useAtlasLayers>;
  function Harness({ view }: { view: AtlasViewport }) {
    latest = useAtlasLayers(true, view, 'site', '', false);
    return <>{latest.primaryControls}{latest.controls}</>;
  }
  const wait = () => new Promise<void>(resolve => setTimeout(resolve, SPATIAL_REQUEST_DEBOUNCE_MS + 25));
  const reply = (i: number, clipped = false) => new Response(JSON.stringify({ type: 'FeatureCollection', features: [], coverage: 'full',
    state: clipped ? 'feature_limit' : 'no_result', partial_reasons: clipped ? ['feature_limit'] : [],
    layer: 'LT_C_UQ111', extent: calls[i].url.searchParams.get('bbox')!.split(',').map(Number), source: 'fixture',
    observed_at: null, reference_date: null, dataset_edition: 'v1' }));
  try {
    await act(async () => { renderer = create(<Harness view={base} />); });
    await act(async () => {
      renderer!.root.findAllByType('input')[0].props.onChange({ currentTarget: { checked: false } });
      renderer!.root.findAllByType('button').find(button => button.children.includes('건물'))!.props.onClick();
    });
    await act(wait);
    await act(async () => { renderer!.update(<Harness view={move(.000001)} />); });
    await act(wait);
    assert.equal(calls.length, 1);
    await act(async () => { calls[0].resolve(reply(0, true)); await Promise.resolve(); });
    assert.equal(calls.length, 2);
    assert.equal(calls[1].url.searchParams.get('bbox'), move(.000001).bounds.join(','));
    await act(async () => { renderer!.update(<Harness view={move(.000002)} />); });
    assert.equal(calls[1].signal.aborted, true);
    await act(wait);
    assert.equal(calls.length, 3, 'completed clipped buffer is reused only to retry the new exact extent');
    assert.equal(calls[2].url.searchParams.get('bbox'), move(.000002).bounds.join(','));
    await act(async () => { calls[1].resolve(reply(1)); calls[2].resolve(reply(2)); await Promise.resolve(); });
    assert.equal(latest!.planning.features.length, 0);
    // A validated empty result is cached under its edition and exact acquisition.
    await act(async () => { renderer!.update(<Harness view={move(.000002)} />); });
    await act(wait);
    assert.equal(calls.length, 3);
  } finally {
    if (renderer!) await act(async () => renderer.unmount());
    globalThis.fetch = oldFetch;
    Object.assign(globalThis, { window: oldWindow, IS_REACT_ACT_ENVIRONMENT: false });
  }
});
