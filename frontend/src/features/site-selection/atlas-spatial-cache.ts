import type { AtlasViewport } from './AtlasMapCanvas';

export function viewportContains(outer: AtlasViewport, inner: AtlasViewport) {
  return outer.bounds[0] <= inner.bounds[0] && outer.bounds[1] <= inner.bounds[1] &&
    outer.bounds[2] >= inner.bounds[2] && outer.bounds[3] >= inner.bounds[3];
}

export function bufferedViewport(view: AtlasViewport, supported = (_view: AtlasViewport) => true) {
  const [w, s, e, n] = view.bounds;
  // Snap outward to a grid relative to the scale. Skip buffering if it would violate an API guard.
  const step = 360 / 2 ** (Math.floor(view.zoom) + 3);
  for (const padding of [.16, .06]) {
    const x = (e - w) * padding;
    const y = (n - s) * padding;
    const buffered: AtlasViewport = { zoom: view.zoom, bounds: [
      Math.max(-180, Math.floor((w - x) / step) * step),
      Math.max(-90, Math.floor((s - y) / step) * step),
      Math.min(180, Math.ceil((e + x) / step) * step),
      Math.min(90, Math.ceil((n + y) / step) * step),
    ] };
    if (viewportContains(buffered, view) && supported(buffered)) return buffered;
  }
  return view;
}

export const SPATIAL_REQUEST_DEBOUNCE_MS = 150;

type Entry<T> = { view: AtlasViewport; data: T; edition: string; expires: number; weight: number };

export class SpatialCache<T> {
  private entries: Entry<T>[] = [];
  private edition?: string;

  constructor(private readonly ttlMs = 15_000) {}

  clear() {
    this.entries = [];
    this.edition = undefined;
  }

  get(view: AtlasViewport, scale: (zoom: number) => number, now = Date.now()) {
    this.entries = this.entries.filter(entry => entry.expires > now);
    let index = this.entries.length - 1;
    while (index >= 0 && (scale(this.entries[index].view.zoom) !== scale(view.zoom) ||
      !viewportContains(this.entries[index].view, view))) index--;
    if (index < 0) return undefined;
    const [entry] = this.entries.splice(index, 1);
    this.entries.push(entry);
    return entry;
  }

  observeEdition(edition: string | undefined) {
    if (edition && edition !== this.edition) {
      this.entries = [];
      this.edition = edition;
    }
  }

  put(view: AtlasViewport, data: T, edition: string, weight: number, now = Date.now()) {
    this.observeEdition(edition);
    if (weight > 150_000) return;
    this.entries.push({ view, data, edition, expires: now + this.ttlMs, weight });
    while (this.entries.length > 3 || this.entries.reduce((sum, entry) => sum + entry.weight, 0) > 150_000) {
      this.entries.shift();
    }
  }
}

export const boundedDisplay = ({ bounds: [w, s, e, n] }: AtlasViewport) => e - w <= .1 && n - s <= .1;
export const boundedParcelDisplay = ({ bounds: [w, s, e, n] }: AtlasViewport) => e - w <= .18 && n - s <= .18;

export function geometryWeight(value: unknown): number {
  if (!Array.isArray(value)) return 0;
  if (typeof value[0] === 'number') return 1;
  return value.reduce((sum, item) => sum + geometryWeight(item), 0);
}
