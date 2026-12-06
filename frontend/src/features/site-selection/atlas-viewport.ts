import { useMemo } from 'react';
import { loadViewportParcels, type ParcelFeature } from './parcel-data';
import type { AtlasViewport } from './AtlasMapCanvas';

import { boundedDisplay, bufferedViewport, geometryWeight, SpatialCache } from './atlas-spatial-cache';

type ViewportReply = Awaited<ReturnType<typeof loadViewportParcels>>;

export function viewportOverlaps(a: AtlasViewport, b: AtlasViewport) {
  return a.bounds[0] < b.bounds[2] && a.bounds[2] > b.bounds[0] &&
    a.bounds[1] < b.bounds[3] && a.bounds[3] > b.bounds[1];
}

export class ViewportRequests {
  private controller?: AbortController;
  private key = '';
  private readonly cache = new SpatialCache<ViewportReply>();

  constructor(private readonly load = loadViewportParcels) {}

  invalidate(clear = true) {
    this.controller?.abort();
    this.controller = undefined;
    this.key = '';
    if (clear) this.cache.clear();
  }

  async request(view: AtlasViewport, publish: (result: ViewportReply | null, acquired?: AtlasViewport) => void, start?: () => void) {
    const scale = (zoom: number) => zoom < 17 ? 0 : 1;
    const hit = this.cache.get(view, scale);
    if (hit) {
      this.invalidate(false);
      publish(hit.data, hit.view);
      return;
    }
    const key = JSON.stringify([view.bounds.map(value => value.toFixed(5)), view.zoom.toFixed(1)]);
    if (key === this.key) return;
    this.controller?.abort();
    const controller = new AbortController();
    this.controller = controller;
    this.key = key;
    let acquired = bufferedViewport(view, boundedDisplay);
    start?.();
    try {
      let result = await this.load(acquired.bounds, view.zoom, controller.signal);
      if (this.controller !== controller || controller.signal.aborted) return;
      if (acquired !== view && (result.state === 'partial' || result.state === 'zoom_in_required')) {
        acquired = view;
        result = await this.load(view.bounds, view.zoom, controller.signal);
      }
      if (this.controller !== controller || controller.signal.aborted) return;
      const editions = [...new Set(result.features.map(feature => feature.properties.source_edition))];
      const edition = editions.length && editions.every(Boolean) ? editions.sort().join('|') : undefined;
      this.cache.observeEdition(edition);
      if (edition && result.state === 'ok' && ['full', 'unknown'].includes(result.coverage)) {
        this.cache.put(acquired, result, edition, result.features.reduce((sum, f) => sum + geometryWeight(f.geometry.coordinates), 0));
      }
      publish(result, acquired);
    } catch {
      if (this.controller === controller && !controller.signal.aborted) {
        this.key = '';
        publish(null);
      }
    }
  }
}

export function mergeParcels(...collections: ParcelFeature[][]) {
  const merged = new Map<string, ParcelFeature>();
  const conflicts = new Set<string>();
  for (const collection of collections) {
    for (const feature of collection) {
      const id = feature.properties.pnu;
      if (conflicts.has(id)) continue;
      const existing = merged.get(id);
      if (existing && (!existing.properties.source_edition || !feature.properties.source_edition ||
        existing.properties.source_edition !== feature.properties.source_edition)) {
        merged.delete(id);
        conflicts.add(id);
      } else {
        merged.set(id, feature);
      }
    }
  }
  return { features: [...merged.values()], conflicts };
}

export function changedSelections(selected: Record<string, ParcelFeature>, incoming: ParcelFeature[]) {
  return incoming.flatMap(feature => {
    const previous = selected[feature.properties.pnu];
    return previous && (!previous.properties.source_edition ||
      previous.properties.source_edition !== feature.properties.source_edition) ? [feature.properties.pnu] : [];
  });
}

export function recordSelectionConflicts(
  previous: ReadonlySet<string>, selected: Record<string, ParcelFeature>,
  incoming: ParcelFeature[], conflicts: ReadonlySet<string> = new Set(),
) {
  const next = new Set([...previous].filter(id => selected[id]));
  for (const id of [...changedSelections(selected, incoming), ...conflicts]) {
    if (selected[id]) next.add(id);
  }
  return next;
}

export function useSelectedParcelIds(
  selected: Record<string, ParcelFeature>,
  merged: ReturnType<typeof mergeParcels>,
  stale: ReadonlySet<string>,
) {
  return useMemo(() => new Set(Object.values(selected).filter(item => {
    const current = merged.features.find(feature => feature.properties.pnu === item.properties.pnu);
    return current && !stale.has(item.properties.pnu) && !merged.conflicts.has(item.properties.pnu) &&
      item.properties.source_edition && current.properties.source_edition === item.properties.source_edition;
  }).map(item => item.properties.pnu)), [selected, merged, stale]);
}

export function selectedMapArea(feature: ParcelFeature, stale: ReadonlySet<string>) {
  return stale.has(feature.properties.pnu) ? null : feature.properties.map_area_m2 ?? null;
}

export function viewportStatus(reply: ViewportReply | null) {
  if (!reply) return '현재 범위 조회 실패 · 후보 참고 필지는 유지됩니다';
  if (reply.state === 'zoom_in_required') {
    if (reply.reason === 'insufficient_zoom') return '확대가 필요합니다';
    if (reply.reason === 'feature_limit') return '조회 건수 한도를 초과했습니다';
    return '확대가 필요하거나 조회 건수 한도를 초과했습니다';
  }
  if (reply.state === 'partial') return reply.reason === 'identity_conflict'
    ? '필지 식별 정보 충돌 · 일부 필지 제외' : '일부 필지만 표시 · 조회 한도 초과 · 더 확대하세요';
  if (reply.state !== 'ok') return '현재 범위 자료를 사용할 수 없습니다';
  if (reply.coverage === 'outside') return '현재 범위는 지원 범위 밖입니다';
  const coverage = { full: '제공 범위 전체', partial: '제공 범위 일부', unknown: '제공 범위 미확인', outside: '지원 범위 밖' }[reply.coverage];
  return reply.features.length ? `현재 범위 조회 완료 · ${coverage}` : `반환된 필지 0건 · ${coverage} · 필지 존재 여부 미확인`;
}

export function officialParcelIds(
  reference: ParcelFeature[],
  site: string | undefined,
  sourceVersion: string,
  compatible: ReadonlySet<string>,
) {
  if (!site) return new Set<string>();
  return new Set(reference.filter(feature => {
    const membership = feature.properties.membership;
    return compatible.has(feature.properties.pnu) && membership?.mode === 'recorded' &&
      (membership.state === 'available' || membership.state === 'incomplete') &&
      membership.relationships.some(row => row.pnu === feature.properties.pnu && row.site_id === site &&
        row.source_version === sourceVersion && row.pnu_identity.status === 'success' &&
        row.official_membership.status === 'success');
  }).map(feature => feature.properties.pnu));
}
