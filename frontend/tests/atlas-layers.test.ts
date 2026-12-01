import assert from 'node:assert/strict';
import test from 'node:test';
import { parcelProjection } from '../src/features/site-selection/parcel-projection';
import { drawableParcels, parcelBounds, parcelGeoJSON } from '../src/features/site-selection/atlas-map-geometry';
import type { ParcelFeature } from '../src/features/site-selection/parcel-data';
import { renderLayerFeatures, zoningColor } from '../src/features/site-selection/atlas-layers';

test('fixed overlay padding and scale determine the requested window', () => {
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
  const result = renderLayerFeatures([feature, feature, null]);
  assert.equal(result.geometry.features.length, 1);
  assert.deepEqual(result.geometry.features[0].geometry, {
    type: 'MultiPolygon', coordinates: [[exterior, hole], [two]],
  });
  assert.equal(result.partial, 1);
  assert.equal(result.omitted, 1);
  assert.equal(result.duplicates, 1);
});

test('generalized zoning keeps disconnected polygons, classification and repair status', () => {
  const west = [[126, 37], [126.1, 37], [126.1, 37.1], [126, 37]];
  const east = [[127, 37], [127.1, 37], [127.1, 37.1], [127, 37]];
  const result = renderLayerFeatures([{
    type: 'Feature',
    properties: { provider_id: 'group', label: '준공업지역', code: 'UQ', dataset_edition: 'fixture',
      geometry_quality: 'repaired_reference' },
    geometry: { type: 'GeometryCollection', geometries: [
      { type: 'Polygon', coordinates: [west] },
      { type: 'MultiPolygon', coordinates: [[east]] },
    ] },
  }]);
  assert.equal(result.omitted, 0);
  assert.deepEqual(result.geometry.features[0].geometry, { type: 'MultiPolygon', coordinates: [[west], [east]] });
  assert.equal(result.geometry.features[0].properties?.geometry_quality, 'repaired_reference');
  assert.equal(result.geometry.features[0].properties?.dataset_edition, 'fixture');
  assert.equal(zoningColor(result.geometry.features[0].properties?.label), '#ad91b7');
});

test('parcel GeoJSON retains interior rings, stable PNU and independent selection', () => {
  const exterior = [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]];
  const hole = [[1, 1], [2, 1], [2, 2], [1, 2], [1, 1]];
  const feature = { type: 'Feature', geometry: { type: 'Polygon', coordinates: [exterior, hole] },
    properties: { pnu: '1153010600101480001', source_edition: 'fixture' },
  } as ParcelFeature;
  const other = { ...feature, properties: { pnu: '1153010600101480002' },
    geometry: { type: 'MultiPolygon', coordinates: [[exterior, hole], [exterior]] },
  } as ParcelFeature;
  const invalid = { ...feature, geometry: { type: 'Polygon', coordinates: [exterior.slice(1)] } } as ParcelFeature;
  const zeroArea = { ...feature, geometry: { type: 'Polygon', coordinates: [[[0, 0], [1, 1], [2, 2], [0, 0]]] } } as ParcelFeature;
  const parcels = drawableParcels([feature, other, invalid, zeroArea]);
  assert.deepEqual(parcels, [feature, other]);
  assert.deepEqual(parcelBounds(parcels), [0, 0, 4, 4]);
  const data = parcelGeoJSON(parcels, new Set([other.properties.pnu]));
  assert.deepEqual(data.features.map(row => [row.id, row.properties?.selected, row.geometry]), [
    [feature.properties.pnu, false, feature.geometry],
    [other.properties.pnu, true, other.geometry],
  ]);
});


test('retained zoning names survive conversion and receive explicit color families', () => {
  const ring = [[126, 37], [127, 37], [127, 38], [126, 37]];
  const names = ['제1종일반주거지역', '제2종일반주거지역', '제3종일반주거지역', '준공업지역', '자연녹지지역', '생산녹지지역', '일반상업지역', '미확인'];
  const features = names.map((label, index) => ({ type: 'Feature', properties: { label, code: String(index) }, geometry: { type: 'Polygon', coordinates: [ring] } }));
  const result = renderLayerFeatures(features);
  assert.deepEqual(result.geometry.features.map(feature => feature.properties?.label), names);
  assert.equal(result.geometry.features[3].properties?.code, '3');
  assert.equal(zoningColor('제1종일반주거지역'), '#e4ca73');
  assert.equal(zoningColor('준공업지역'), '#ad91b7');
  assert.equal(zoningColor('자연녹지지역'), '#a1b996');
  assert.equal(zoningColor('일반상업지역'), '#c87c77');
  assert.equal(zoningColor('미확인'), '#a4a7a5');
});
