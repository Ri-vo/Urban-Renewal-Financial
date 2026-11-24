import { selectable } from '../../contracts';
import type { SiteSource } from '../../contracts';

// Read-only projection of the existing B1 response. No new provider permission fields.
export function matrixCandidates(source: SiteSource) {
  if (!selectable(source)) return [];
  const rows = source.records ?? [];
  return rows.filter(row => rows.filter(other => other.site_id === row.site_id).length === 1);
}

export function matrixSelection(source: SiteSource, ids: readonly string[]) {
  if (ids.length < 2 || ids.length > 3 || new Set(ids).size !== ids.length) return [];
  const available = matrixCandidates(source);
  const rows = ids.map(id => available.find(row => row.site_id === id));
  return rows.every(row => row !== undefined) ? rows as typeof available : [];
}

export function matrixQuantitativeCell(source: SiteSource, siteId: string) {
  if (!matrixCandidates(source).some(row => row.site_id === siteId)) {
    return { value: null, sourceUrl: null, reason: '현재 원천에서 후보를 확인할 수 없음', next: '자료를 재조회하고 다시 선택하세요.' } as const;
  }
  // B1's observation status/unit/scope cannot establish permission or metric equivalence.
  return { value: null, sourceUrl: null, reason: '표시·비교 권리와 지표 정의·시점·coverage 계약 미확인',
    next: '원천별 비교 권한·동일 지표 정의·기준일·공간 범위 근거가 필요합니다.' } as const;
}
