import assert from 'node:assert/strict';
import test from 'node:test';
import { atlasPosition } from '../src/features/site-selection/atlas-candidate';
import type { SiteSource } from '../src/contracts';

const feature = (value: unknown) => ({
  value,
  evidence: {
    status: 'assumed', source_id: 'b1-synthetic', source_version: 'b1-synthetic-v1',
    spatial_scope: 'synthetic_project',
  },
});

function sample(mode: 'mock' | 'recorded', value: unknown) {
  const site = {
    site_id: mode === 'mock' ? 'mock:test' : 'seoul:OA-22856:1081',
    version: 'sample-v1',
    fields: { geometry: feature(value) },
  };
  const source: SiteSource = {
    contract_version: 'b1-data-v1', source: 'sites', mode, state: 'ready',
    source_version: 'b1-synthetic-v1', snapshot_id: '0'.repeat(64),
    freshness: { retrieval: 'fresh', reference: 'unknown' }, records: [site],
  };
  return { source, site };
}

test('a validated mock Point is explicitly marked synthetic', () => {
  const { source, site } = sample('mock', { type: 'Point', coordinates: [126.85, 37.49] });
  assert.deepEqual(atlasPosition(source, site), {
    state: 'synthetic', description: '합성 위치 · 실사업 위치가 아닙니다.', allowMarker: true,
  });
});

test('recorded real Site with null geometry remains unknown and list-usable', () => {
  const { source, site } = sample('recorded', null);
  const result = atlasPosition(source, site);
  assert.equal(result.state, 'unknown');
  assert.equal(result.allowMarker, false);
  assert.match(result.description, /목록/);
});

test('an unverified point never becomes a real-site marker', () => {
  const { source, site } = sample('recorded', { type: 'Point', coordinates: [126.85, 37.49] });
  const result = atlasPosition(source, site);
  assert.equal(result.state, 'unverified');
  assert.equal(result.allowMarker, false);
});

test('stale and missing geometry cannot be promoted by the presentation layer', () => {
  const point = { type: 'Point', coordinates: [126.85, 37.49] };
  const { source, site } = sample('mock', point);
  assert.equal(atlasPosition({ ...source, freshness: { retrieval: 'stale', reference: 'unknown' } }, site).allowMarker, false);
  assert.equal(atlasPosition(source, { ...site, fields: {} }).state, 'unknown');
});
