export type Bounds = [number, number, number, number];
export type Position = [number, number];

export const MAP_WIDTH = 640;
export const MAP_HEIGHT = 380;
const MERCATOR_LIMIT = 85.05112878;

export function parcelProjection([w, s, e, n]: Bounds) {
  if (!(e > w && n > s)) return null;
  const cx = (w + e) / 2;
  const cy = (s + n) / 2;
  const longitudeScale = Math.cos(cy * Math.PI / 180);
  const scale = Math.min((MAP_WIDTH - 40) / ((e - w) * longitudeScale), (MAP_HEIGHT - 40) / (n - s));
  const width = MAP_WIDTH / (longitudeScale * scale);
  const height = MAP_HEIGHT / scale;
  const bbox: Bounds = [
    Math.max(-180, cx - width / 2), Math.max(-90, cy - height / 2),
    Math.min(180, cx + width / 2), Math.min(90, cy + height / 2),
  ];
  const project = ([x, y]: Position): Position => [
    MAP_WIDTH / 2 + (x - cx) * longitudeScale * scale,
    MAP_HEIGHT / 2 - (y - cy) * scale,
  ];
  const zoom = (pixelsPerUnit: number) => {
    // Match the coarser axis across the window in 512 CSS-pixel Web Mercator tiles.
    // The SVG stays in its original local projection.
    if (Math.max(Math.abs(cy - height / 2), Math.abs(cy + height / 2)) >= MERCATOR_LIMIT) return 0;
    const mercatorY = (lat: number) => Math.asinh(Math.tan(lat * Math.PI / 180)) / (2 * Math.PI);
    const worldFraction = Math.max(width / 360, (mercatorY(cy + height / 2) - mercatorY(cy - height / 2)) * MAP_WIDTH / MAP_HEIGHT);
    return Math.max(0, Math.min(24, Math.floor(Math.log2(MAP_WIDTH * pixelsPerUnit / (512 * worldFraction)))));
  };
  return { bbox, project, zoom };
}
