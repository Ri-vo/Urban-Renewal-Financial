import assert from 'node:assert/strict';
import test from 'node:test';
import { syntheticPoint } from '../src/features/site-selection/atlas-geometry';
import type { SiteSource } from '../src/contracts';

function synthetic(value: unknown) {
  const site = {
    site_id: 'mock:fm1-test', version: 'test-v1',
    fields: {
      geometry: {
        value,
        evidence: {
          status: 'assumed', source_id: 'b1-synthetic',
          source_version: 'b1-synthetic-v1', spatial_scope: 'synthetic_project',
        },
      },
    },
  };
  const source: SiteSource = {
    contract_version: 'b1-data-v1', source: 'sites', mode: 'mock', state: 'ready',
    source_version: 'b1-synthetic-v1', snapshot_id: '0'.repeat(64),
    freshness: { retrieval: 'fresh', reference: 'unknown' }, records: [site],
  };
  return { site, source };
}

const point = { type: 'Point', coordinates: [0, -10] };

test('Atlas accepts a synthetic B1 Point in longitude, latitude order, including zero', () => {
  const { source, site } = synthetic(point);
  assert.deepEqual(syntheticPoint(source, site), { longitude: 0, latitude: -10 });
});

test('Atlas skips missing, malformed, non-Point, out-of-range and non-WGS84 geometry', () => {
  const { source, site } = synthetic(point);
  assert.equal(syntheticPoint(source, { ...site, fields: {} }), null);
  for (const value of [
    null, [], 'POINT(0 -10)', { type: 'Polygon', coordinates: [] },
    { ...point, crs: { properties: { name: 'EPSG:5179' } } },
    ...[[0], ['0', 10], [181, 10], [0, 86], [0, NaN], [Infinity, 0]].map(coordinates => ({ ...point, coordinates })),
  ]) {
    const invalid = synthetic(value);
    assert.equal(syntheticPoint(invalid.source, invalid.site), null);
  }
});

test('Atlas rejects real, stale, failed and unverified candidates even with valid coordinates', () => {
  const { source, site } = synthetic(point);
  for (const update of [
    { mode: 'recorded' }, { mode: 'live' }, { state: 'stale' }, { state: 'source_failure' },
    { freshness: { retrieval: 'stale', reference: 'unknown' } }, { source_version: 'other' },
  ] as const) {
    assert.equal(syntheticPoint({ ...source, ...update }, site), null);
  }
  assert.equal(syntheticPoint(source, { ...site, site_id: 'seoul:OA-22856:1081' }), null);
  for (const update of [
    { status: 'observed' }, { source_id: 'unverified' },
    { source_version: 'other' }, { spatial_scope: 'project_statistics_row' },
  ]) {
    const geometry = { ...site.fields.geometry, evidence: { ...site.fields.geometry.evidence, ...update } };
    assert.equal(syntheticPoint(source, { ...site, fields: { geometry } }), null);
  }
});
