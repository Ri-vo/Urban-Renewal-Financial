import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { cutHeight, directions, previewContext } from '../src/building-viewer/model';
import type { BuildingAsset } from '../src/building-viewer/model';

const asset: BuildingAsset = { id: 'sample', title: 'sample', url: '/sample.glb', attribution: 'BSI', sourceUrl: 'https://example.com',
  floors: [{ id: 'one', label: '1층', cutHeight: 1.2 }, { id: 'two', label: '2층', cutHeight: 4.3 }] };

test('floor cuts retain metres and unknown selection falls back to full model', () => {
  assert.equal(cutHeight(asset, 'one', 8), 1.2);
  assert.equal(cutHeight(asset, 'two', 8), 4.3);
  assert.equal(cutHeight(asset, null, 8), 8);
  assert.equal(cutHeight(asset, 'old-floor', 8), 8);
});
test('Site, Plan and source changes invalidate display identity', () => {
  const plan = { site_id: 'a', plan_id: 'p', version: 1, source_version: 'v1' };
  const key = previewContext(plan, 'snapshot1');
  for (const next of [{...plan, site_id:'b'}, {...plan, plan_id:'q'}, {...plan, version:2}, {...plan, source_version:'v2'}]) {
    assert.notEqual(previewContext(next, 'snapshot1'), key);
  }
  assert.notEqual(previewContext(plan, 'snapshot2'), key);
  assert.equal(previewContext({...plan}, 'snapshot1'), key);
});
test('only four camera positions; sample coordinate north is -Z', () => {
  assert.deepEqual(directions.map(row => row.vector), [[1,.75,-1], [1,.75,1], [-1,.75,1], [-1,.75,-1]]);
});
test('licensed sample GLB matches provenance and contains detailed IFC geometry with floor metadata', () => {
  const base = new URL('../src/building-viewer/assets/', import.meta.url);
  const bytes = readFileSync(new URL('duplex.glb', base));
  const metadata = JSON.parse(readFileSync(new URL('metadata.json', base), 'utf8'));
  assert.equal(bytes.toString('ascii', 0, 4), 'glTF');
  assert.equal(bytes.readUInt32LE(4), 2);
  assert.equal(bytes.readUInt32LE(8), bytes.length);
  assert.equal(createHash('sha256').update(bytes).digest('hex'), metadata.glbSha256);
  const json = JSON.parse(bytes.toString('utf8', 20, 20 + bytes.readUInt32LE(12)).trim());
  assert.ok(json.meshes.length > 200, 'not a synthetic two-box model');
  assert.ok(json.meshes.some((mesh: {extras?: {ifcType?: string;storey?: string}}) => mesh.extras?.ifcType === 'IfcWindow' && mesh.extras?.storey === 'Level 1'));
  assert.deepEqual(metadata.skipped, []);
  assert.equal(metadata.storeys.find((row: {name: string}) => row.name === 'Level 1').elevation, 0);
  assert.ok(Math.abs(metadata.storeys.find((row: {name: string}) => row.name === 'Level 2').elevation - 3.1) < 1e-9);
});
