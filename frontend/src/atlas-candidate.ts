import { syntheticPoint } from './atlas-geometry';
import type { SiteSource } from './contracts';

// FM2 presentation metadata only. A reference district Polygon never supplies a Site point.
type SiteRow = NonNullable<SiteSource['records']>[number];

export type AtlasPositionState = 'synthetic' | 'unknown' | 'unverified';

export function atlasPosition(source: SiteSource, site: SiteRow): {
  state: AtlasPositionState;
  description: string;
  allowMarker: boolean;
} {
  if (syntheticPoint(source, site)) {
    return {
      state: 'synthetic',
      description: '합성 위치 · 실사업 위치가 아닙니다.',
      allowMarker: true,
    };
  }
  const geometry = site.fields.geometry;
  if (!geometry || geometry.value === null || geometry.value === undefined) {
    return {
      state: 'unknown',
      description: '사업지 위치 미확인 · 후보 목록과 근거 검토는 계속할 수 있습니다.',
      allowMarker: false,
    };
  }
  return {
    state: 'unverified',
    description: '표시 가능한 위치 근거 미검증 · 지도 핀을 표시하지 않습니다.',
    allowMarker: false,
  };
}
