import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { SpatialAnalysisPanel } from '../src/features/spatial-studio/SpatialAnalysisPanel';
import { BuildingHubPanel } from '../src/features/site-selection/BuildingHubPanel';

test('selection is analyzed on demand and external failure does not hide the spatial result', async () => {
  const oldFetch = globalThis.fetch;
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  const calls: string[] = [];
  globalThis.fetch = async (input) => {
    const url = String(input); calls.push(url);
    if (url.endsWith('spatial-summary')) return new Response(JSON.stringify({ parcel_count: 2,
      parcel_area_m2: 300, missing_pnus: [], mapped_building_count: 1, geometry_footprint_m2: 25,
      building_use_distribution: [{ category: 'multifamily', count: 1 }] }));
    return new Response(JSON.stringify({ results: [{ pnu: '1111010100100010000', outcomes: ['quota_failure'],
      complete: false, conflicting_records: false, cache: 'miss', records: [] }],
      recorded_evidence: [], recorded_evidence_state: 'unavailable', age_as_of: '2026-12-02' }));
  };
  let renderer: ReactTestRenderer;
  const selection = '1111010100100010000,1111010100100020000';
  try {
    await act(async () => { renderer = create(<><SpatialAnalysisPanel selection={selection} /><BuildingHubPanel selection={selection} /></>); });
    assert.deepEqual(calls, []);
    const buttons = renderer!.root.findAllByType('button');
    await act(async () => { await buttons[0].props.onClick(); });
    assert.match(JSON.stringify(renderer!.toJSON()), /지도 건물 도형/);
    await act(async () => { await buttons[1].props.onClick(); });
    const view = JSON.stringify(renderer!.toJSON());
    assert.match(view, /quota_failure/);
    assert.match(view, /지도 건물 도형/);
    assert.deepEqual(calls, ['/api/atlas/spatial-summary', '/api/atlas/buildinghub']);
    await act(async () => { renderer!.unmount(); });
  } finally {
    globalThis.fetch = oldFetch;
    Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: false });
  }
});
