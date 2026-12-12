import assert from 'node:assert/strict';
import { test } from 'node:test';
import React from 'react';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { ProjectSpatialFacts } from '../src/features/spatial-studio/ProjectSpatialFacts';

test('project spatial facts show the sources used and ignore unrelated project responses', async () => {
  const originalFetch = globalThis.fetch;
  const env = globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean };
  const originalAct = env.IS_REACT_ACT_ENVIRONMENT;
  env.IS_REACT_ACT_ENVIRONMENT = true;
  const urls: string[] = [];
  globalThis.fetch = async input => {
    const url = String(input);
    urls.push(url);
    const id = new URL(url, 'http://localhost').searchParams.get('catalog_id');
    return new Response(JSON.stringify({
      catalog_id: 'project:1', catalog_edition: 'project', state: 'ready',
      boundary: { area_m2: 1000, source_id: 'vworld-ned:targeted' },
      parcels: { state: 'partial', observed_count: 2, parcel_sources: [{ source_edition: 'parcel-v1' }] },
      zoning: id === 'project:1' ? {
        state: 'ok', scope: 'reference_boundary', classifications: ['준주거지역'],
        source_url: 'https://www.vworld.kr/',
      } : undefined,
    }));
  };
  let renderer: ReactTestRenderer | undefined;
  try {
    await act(async () => { renderer = create(<ProjectSpatialFacts catalogId="project:1" hasMarker={false} />); });
    const json = JSON.stringify(renderer!.toJSON());
    assert.match(json, /VWorld NED/);
    assert.match(json, /연속지적도/);
    assert.match(json, /용도지역도/);
    assert.match(json, /준주거지역/);
    assert.equal(renderer!.root.findByType('a').props.href, 'https://www.vworld.kr/');
    assert.equal(urls.length, 1);
    assert.match(urls[0], /^\/api\/atlas\/project-spatial-evidence\?catalog_id=project%3A1$/);

    await act(async () => {
      renderer!.update(<ProjectSpatialFacts key="project:2" catalogId="project:2" hasMarker={false} />);
    });
    assert.equal(urls.length, 2);
    assert.doesNotMatch(JSON.stringify(renderer!.toJSON()), /VWorld NED/);
  } finally {
    if (renderer) await act(async () => { renderer!.unmount(); });
    globalThis.fetch = originalFetch;
    env.IS_REACT_ACT_ENVIRONMENT = originalAct;
  }
});
