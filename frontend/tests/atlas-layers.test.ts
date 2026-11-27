import assert from 'node:assert/strict';
import test from 'node:test';
import { parcelProjection } from '../src/features/site-selection/parcel-projection';
import { renderLayerFeatures } from '../src/features/site-selection/atlas-layers';

test('fixed SVG padding and scale determine the requested viewport', () => {
  assert.equal(parcelProjection([0, 0, 0, 0]), null);
  const scale = parcelProjection([126.859, 37.499, 126.86, 37.5])!;
  const [west, south, east, north] = scale.bbox;
  assert.ok(west < 126.859 && east > 126.86 && south < 37.499 && north > 37.5);
  for (const [actual, expected] of scale.project([west, north]).map((v, i) => [v, [0, 0][i]])) {
    assert.ok(Math.abs(actual - expected) < 1e-7);
  }
  assert.equal(scale.zoom(1), 17);
  assert.equal(scale.zoom(.5), 16);
  assert.equal(scale.zoom(.25), 15);
  assert.ok(parcelProjection([126.85, 37.49, 126.87, 37.51])!.zoom(1) < 16);
});

test('interior rings and valid multipolygon parts survive while duplicates and omissions are counted', () => {
  const exterior = [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]];
  const hole = [[1, 1], [2, 1], [2, 2], [1, 2], [1, 1]];
  const two = [[5, 5], [6, 5], [6, 6], [5, 6], [5, 5]];
  const feature = { type: 'Feature', properties: { building_id: 'a' },
    geometry: { type: 'MultiPolygon', coordinates: [[exterior, hole], [two], [hole.slice(1)]] } };
  const result = renderLayerFeatures([feature, feature, null], point => point);
  assert.equal(result.paths.length, 1);
  assert.equal(result.paths[0].d.match(/M/g)?.length, 3);
  assert.equal(result.partial, 1);
  assert.equal(result.omitted, 1);
  assert.equal(result.duplicates, 1);
});
