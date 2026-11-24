import { selectable } from '../../contracts';
import type { SiteSource } from '../../contracts';

// FM1 accepts only explicitly synthetic B1 geometry. Real display rights are unverified.
export function syntheticPoint(source: SiteSource, site: NonNullable<SiteSource['records']>[number]) {
  if (source.mode !== 'mock' || source.source_version !== 'b1-synthetic-v1' ||
      source.freshness.retrieval === 'stale' || source.freshness.reference === 'stale' ||
      !selectable(source) || !site.site_id.startsWith('mock:')) return null;

  const geometry = site.fields.geometry;
  if (geometry?.evidence.status !== 'assumed' ||
      geometry.evidence.source_id !== 'b1-synthetic' ||
      geometry.evidence.source_version !== source.source_version ||
      geometry.evidence.spatial_scope !== 'synthetic_project') return null;

  const point = geometry.value;
  if (!point || typeof point !== 'object' || !('type' in point) || point.type !== 'Point' ||
      'crs' in point || !('coordinates' in point) || !Array.isArray(point.coordinates) ||
      point.coordinates.length !== 2) return null;

  const [longitude, latitude] = point.coordinates;
  if (typeof longitude !== 'number' || !Number.isFinite(longitude) || Math.abs(longitude) > 180 ||
      typeof latitude !== 'number' || !Number.isFinite(latitude) || Math.abs(latitude) > 85.05112878) return null;

  return { longitude, latitude };
}
