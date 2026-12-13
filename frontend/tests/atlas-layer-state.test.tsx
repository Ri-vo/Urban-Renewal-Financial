import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { layerEligible, useAtlasLayers } from '../src/features/site-selection/atlas-layers';
import type { AtlasViewport } from '../src/features/site-selection/AtlasMapCanvas';

test('zoom policy independently gates administrative, zoning, districts and buildings', () => {
  assert.equal(layerEligible('administrative', 7), true);
  assert.equal(layerEligible('administrative', 15.9), true);
  assert.equal(layerEligible('administrative', 16), false);
  assert.equal(layerEligible('LT_C_UQ111', 6.9), false);
  assert.equal(layerEligible('LT_C_UQ111', 7), true);
  assert.equal(layerEligible('LT_C_UQ121', 12.9), false);
  assert.equal(layerEligible('LT_C_UQ121', 13), true);
  assert.equal(layerEligible('buildings', 14.9), false);
  assert.equal(layerEligible('buildings', 15), true);
});

test('planning remains visible across overlapping scale transitions', async () => {
  const oldFetch = globalThis.fetch;
  const oldWindow = globalThis.window;
  Object.assign(globalThis, { window: globalThis, IS_REACT_ACT_ENVIRONMENT: true });
  const calls: Array<{ url: URL; resolve: (response: Response) => void }> = [];
  globalThis.fetch = input => new Promise(resolve => calls.push({ url: new URL(String(input), 'http://local'), resolve }));
  const wait = () => new Promise<void>(resolve => setTimeout(resolve, 230));
  const base: AtlasViewport = { bounds: [126, 37, 126.02, 37.02], zoom: 17 };
  let latest: ReturnType<typeof useAtlasLayers>;
  let renderer: ReactTestRenderer;
  function Harness({ view, site }: { view: AtlasViewport; site: string }) {
    latest = useAtlasLayers(true, view, site, '', false); return <>{latest.primaryControls}{latest.controls}{latest.legend}</>;
  }
  const primaryBtn = (label: string) =>
    renderer!.root.findAllByType('button').find(button => button.children.includes(label))!;
  try {
    await act(async () => { renderer = create(<Harness view={base} site="a" />); });
    await act(async () => {
      renderer!.root.findAllByType('input')[0].props.onChange({ currentTarget: { checked: false } });
      primaryBtn('건물').props.onClick();
    });
    await act(wait);
    const resolveZoning = (i: number) => calls[i].resolve(new Response(JSON.stringify({ type: 'FeatureCollection',
      coverage: 'unknown', state: 'ok', layer: 'LT_C_UQ111', extent: calls[i].url.searchParams.get('bbox')!.split(',').map(Number),
      source: 'fixture', observed_at: null, reference_date: null, features: [{ type: 'Feature', properties: { label: '준공업지역' },
        geometry: { type: 'Polygon', coordinates: [[[126,37],[127,37],[127,38],[126,37]]] } }] })));
    await act(async () => { resolveZoning(0); await Promise.resolve(); });
    assert.equal(latest!.planning.features.length, 1);
    const unchanged = latest!.planning;
    await act(async () => { renderer!.update(<Harness view={base} site="b" />); });
    assert.equal(latest!.planning, unchanged);
    const moved = { ...base, bounds: [126.01, 37, 126.03, 37.02] as AtlasViewport['bounds'] };
    await act(async () => { renderer!.update(<Harness view={moved} site="b" />); });
    assert.equal(latest!.planning.features.length, 1);
    const beyondLoaded: AtlasViewport = { ...base, bounds: [126.025, 37, 126.045, 37.02] };
    await act(async () => { renderer!.update(<Harness view={beyondLoaded} site="b" />); });
    assert.equal(latest!.planning.features.length, 0);
    await act(async () => { renderer!.update(<Harness view={moved} site="b" />); });
    await act(wait);
    await act(async () => { resolveZoning(1); await Promise.resolve(); });
    const wide: AtlasViewport = { bounds: [126, 37, 126.1, 37.1], zoom: 14 };
    await act(async () => { renderer!.update(<Harness view={wide} site="b" />); });
    await act(wait);
    assert.equal(latest!.planning.features.length, 1);
    assert.equal(calls[2].url.searchParams.get('zoom'), '13');
    await act(async () => { resolveZoning(2); await Promise.resolve(); });
    const far = { ...wide, zoom: 10 };
    await act(async () => { renderer!.update(<Harness view={far} site="b" />); });
    await act(wait);
    assert.equal(latest!.planning.features.length, 1);
    assert.equal(calls[3].url.searchParams.get('zoom'), '7');
    assert.equal(primaryBtn('용도지역').props['aria-pressed'], true);
    await act(async () => { resolveZoning(3); await Promise.resolve(); });
    await act(async () => { renderer!.update(<Harness view={{ ...wide, zoom: 6 }} site="b" />); });
    assert.equal(latest!.planning.features.length, 0);
    await act(async () => { renderer!.unmount(); });
  } finally { globalThis.fetch = oldFetch; Object.assign(globalThis, { window: oldWindow, IS_REACT_ACT_ENVIRONMENT: false }); }
});

test('layer controls suppress disabled requests, cancel old views and isolate failure recovery', async () => {
  const previousFetch = globalThis.fetch;
  const previousWindow = globalThis.window;
  Object.assign(globalThis, { window: globalThis, IS_REACT_ACT_ENVIRONMENT: true });
  const calls: Array<{ url: URL; signal: AbortSignal; resolve: (response: Response) => void }> = [];
  globalThis.fetch = (input, init) => new Promise(resolve => {
    calls.push({ url: new URL(String(input), 'http://local'), signal: init!.signal as AbortSignal, resolve });
  });
  const makeReply = (url: URL) => {
    const common = { type: 'FeatureCollection', features: [], coverage: 'unknown' };
    return new Response(JSON.stringify(url.pathname.endsWith('buildings')
      ? { ...common, state: 'ok', source_editions: [], partial_reasons: [] }
      : { ...common, state: 'no_result', layer: url.searchParams.get('layer'),
        extent: url.searchParams.get('bbox')!.split(',').map(Number), source: 'test', observed_at: null, reference_date: null }));
  };
  const wait = () => new Promise<void>(resolve => setTimeout(resolve, 250));
  const view: AtlasViewport = { bounds: [126.1, 37.1, 126.12, 37.12], zoom: 17 };
  let renderer: ReactTestRenderer;
  let latest: ReturnType<typeof useAtlasLayers>;
  function Harness({ viewport }: { viewport: AtlasViewport }) {
    latest = useAtlasLayers(true, viewport, 'site', '', false);
    return <>{latest.primaryControls}{latest.controls}</>;
  }
  const primaryBtn = (label: string) =>
    renderer!.root.findAllByType('button').find(button => button.children.includes(label))!;
  try {
    await act(async () => { renderer = create(<Harness viewport={view} />); });
    await act(async () => {
      renderer!.root.findAllByType('input')[0].props.onChange({ currentTarget: { checked: false } });
      primaryBtn('건물').props.onClick();
    });
    await act(wait);
    assert.equal(calls.length, 1);
    await act(async () => {
      primaryBtn('건물').props.onClick();
    });
    await act(wait);
    assert.equal(calls.length, 2);
    const moved: AtlasViewport = { bounds: [126.12, 37.1, 126.14, 37.12], zoom: 18 };
    await act(async () => { renderer!.update(<Harness viewport={moved} />); });
    assert.ok(calls[0].signal.aborted && calls[1].signal.aborted);
    await act(wait);
    assert.equal(calls.length, 4);
    await act(async () => {
      calls[0].resolve(makeReply(calls[0].url));
      calls[1].resolve(makeReply(calls[1].url));
      calls[2].resolve(new Response('', { status: 503 }));
      calls[3].resolve(makeReply(calls[3].url));
      await Promise.resolve();
    });
    assert.equal(latest!.buildings, undefined);
    assert.equal(latest!.planning?.features.length, 0);
    assert.equal(calls[2].url.searchParams.get('zoom'), '18');
    const retry = renderer!.root.findAllByType('button').find(button => button.children.includes('건물 다시 조회'));
    assert.ok(retry);
    await act(async () => { retry!.props.onClick(); });
    await act(wait);
    assert.equal(calls.length, 5);
    await act(async () => { calls[4].resolve(makeReply(calls[4].url)); await Promise.resolve(); });
    assert.equal((latest! as ReturnType<typeof useAtlasLayers>).buildings?.features.length, 0);
    await act(async () => { renderer!.update(<Harness viewport={moved} />); });
    await act(wait);
    assert.equal(calls.length, 5);
    await act(async () => { primaryBtn('건물').props.onClick(); });
    await act(wait);
    assert.equal(calls.length, 5);
    await act(async () => { renderer!.unmount(); });
  } finally {
    globalThis.fetch = previousFetch;
    Object.assign(globalThis, { window: previousWindow, IS_REACT_ACT_ENVIRONMENT: false });
  }
});


test('planning layers can overlap and preferences survive site changes', async () => {
  const oldFetch = globalThis.fetch;
  const oldWindow = globalThis.window;
  Object.assign(globalThis, { window: globalThis, IS_REACT_ACT_ENVIRONMENT: true });
  const calls: string[] = [];
  globalThis.fetch = async input => {
    const url = new URL(String(input), 'http://local');
    const layer = url.searchParams.get('layer')!;
    calls.push(layer);
    return new Response(JSON.stringify({ type: 'FeatureCollection', coverage: 'unknown', state: 'ok', layer,
      extent: url.searchParams.get('bbox')!.split(',').map(Number), source: 'fixture', observed_at: null,
      reference_date: null, features: [{type: 'Feature', properties: { label: layer === 'LT_C_UQ111' ? '준공업지역' : '경관지구' },
        geometry: {type: 'Polygon', coordinates: [[[126,37],[127,37],[127,38],[126,37]]]}}] }));
  };
  const view: AtlasViewport = { bounds: [126.1, 37.1, 126.12, 37.12], zoom: 17 };
  let latest: ReturnType<typeof useAtlasLayers>;
  let renderer: ReactTestRenderer;
  function Harness({ site }: {site: string}) { latest = useAtlasLayers(true, view, site, '', false); return <>{latest.primaryControls}{latest.controls}</>; }
  const primaryBtn = (label: string) =>
    renderer!.root.findAllByType('button').find(button => button.children.includes(label))!;
  const wait = () => new Promise<void>(resolve => setTimeout(resolve, 250));
  try {
    await act(async () => { renderer = create(<Harness site="one" />); });
    await act(async () => {
      renderer!.root.findAllByType('input')[0].props.onChange({ currentTarget: { checked: false } });
      primaryBtn('건물').props.onClick();
    });
    await act(wait);
    const landscape = renderer!.root.findAllByType('input')[1];
    await act(async () => { landscape.props.onChange({ currentTarget: { checked: true } }); });
    await act(wait);
    assert.deepEqual(calls, ['LT_C_UQ111', 'LT_C_UQ121']);
    assert.deepEqual(latest!.planning.features.map(f => f.properties?.layer), ['LT_C_UQ111', 'LT_C_UQ121']);
    await act(async () => { renderer!.update(<Harness site="two" />); });
    await act(wait);
    assert.equal(primaryBtn('용도지역').props['aria-pressed'], true);
    assert.equal(renderer!.root.findAllByType('input')[1].props.checked, true);
    assert.equal(calls.length, 2);
    await act(async () => { renderer!.unmount(); });
  } finally { globalThis.fetch = oldFetch; Object.assign(globalThis, {window: oldWindow, IS_REACT_ACT_ENVIRONMENT: false}); }
});
