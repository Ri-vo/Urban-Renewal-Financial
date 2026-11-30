import type { FeatureCollection, Polygon, MultiPolygon } from 'geojson';
import type { ParcelFeature } from './parcel-data';
import type { Bounds, Position } from './parcel-projection';

export type AtlasPolygons = FeatureCollection<Polygon | MultiPolygon>;
type PolygonPart = Position[][];

export function validMapRing(points: Position[]) {
  if (points.length < 4) return false;
  const [x, y] = points[0];
  const [lastX, lastY] = points[points.length - 1];
  if (lastX !== x || lastY !== y) return false;
  let area = 0;
  for (let i = 1; i < points.length; i++) {
    const [a, b] = points[i - 1];
    const [c, d] = points[i];
    if (!Number.isFinite(c) || !Number.isFinite(d) || Math.abs(c) > 180 || Math.abs(d) > 85.051129) return false;
    area += (a - x) * (d - y) - (c - x) * (b - y);
  }
  return area !== 0;
}

export function drawableParcels(features: ParcelFeature[]) {
  return features.filter(({ geometry }) => {
    const parts = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
    return parts.every(part => part.every(validMapRing));
  });
}

export function parcelBounds(features: ParcelFeature[]): Bounds | null {
  const bounds: Bounds = [Infinity, Infinity, -Infinity, -Infinity];
  for (const { geometry } of features) {
    const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
    for (const [exterior] of polygons) {
      for (const [x, y] of exterior) {
        bounds[0] = Math.min(bounds[0], x);
        bounds[1] = Math.min(bounds[1], y);
        bounds[2] = Math.max(bounds[2], x);
        bounds[3] = Math.max(bounds[3], y);
      }
    }
  }
  return bounds[2] > bounds[0] && bounds[3] > bounds[1] ? bounds : null;
}

export function parcelGeoJSON(features: ParcelFeature[], selected: ReadonlySet<string>, reference: ReadonlySet<string> = new Set(), official: ReadonlySet<string> = new Set(), search: ReadonlySet<string> = new Set()): AtlasPolygons {
  return {
    type: 'FeatureCollection',
    features: features.map(({ geometry, properties: { pnu } }) => ({
      type: 'Feature', id: pnu, geometry, properties: { pnu, selected: selected.has(pnu), reference: reference.has(pnu), official: official.has(pnu), search: search.has(pnu) },
    })),
  };
}

export function polygonFeature(id: string, parts: PolygonPart[]): AtlasPolygons['features'][number] {
  return {
    type: 'Feature', id, properties: {},
    geometry: parts.length === 1 ? { type: 'Polygon', coordinates: parts[0] }
      : { type: 'MultiPolygon', coordinates: parts },
  };
}
