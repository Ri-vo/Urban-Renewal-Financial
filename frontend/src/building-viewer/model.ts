export type ViewDirection = 'NE' | 'SE' | 'SW' | 'NW';
export const directions: { id: ViewDirection; label: string; vector: [number, number, number] }[] = [
  { id: 'NE', label: '북동', vector: [1, .75, -1] },
  { id: 'SE', label: '남동', vector: [1, .75, 1] },
  { id: 'SW', label: '남서', vector: [-1, .75, 1] },
  { id: 'NW', label: '북서', vector: [-1, .75, -1] },
];

export interface BuildingAsset {
  id: string;
  title: string;
  url: string;
  floors: { id: string; label: string; cutHeight: number }[];
  attribution: string;
  sourceUrl: string;
}

// A display-only identity. Financial edits must not regenerate or resize this model.
export function previewContext(plan: { site_id: string; plan_id: string; version: number; source_version: string }, snapshot: string) {
  return JSON.stringify([plan.site_id, plan.plan_id, plan.version, plan.source_version, snapshot]);
}

export function cutHeight(asset: BuildingAsset, floor: string | null, fullHeight: number) {
  return asset.floors.find(row => row.id === floor)?.cutHeight ?? fullHeight;
}
