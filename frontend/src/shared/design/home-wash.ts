// A bounded, tapered ribbon generated from the pointer path, not a moving texture.
type Point = { x: number; y: number; time: number; width: number };
type XY = { x: number; y: number };
const lifetime = 1000;
const maxPoints = 48;
const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
const xy = (p: XY) => `${p.x.toFixed(1)} ${p.y.toFixed(1)}`;
function smoothPath(points: XY[]) {
  if (!points.length) return '';
  let d = `M${xy(points[0])}`;
  for (let i = 1; i < points.length - 1; i++) {
    const a = points[i], b = points[i + 1];
    d += `Q${xy(a)} ${xy({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 })}`;
  }
  return `${d}L${xy(points[points.length - 1])}`;
}

export function attachHomeWash(svg: SVGSVGElement) {
  const workspace = svg.parentElement;
  const ribbon = svg.querySelector('[data-brush-main]');
  const detail = svg.querySelector('[data-brush-detail]');
  if (!workspace || !ribbon || !detail) return;
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  let points: Point[] = [];
  let pending: Omit<Point, 'width'> | null = null;
  let frame: number | null = null;
  let timer: number | null = null;
  let bounds = svg.getBoundingClientRect();
  const reset = () => {
    if (frame !== null) cancelAnimationFrame(frame);
    if (timer !== null) window.clearTimeout(timer);
    frame = timer = null;
    points = []; pending = null;
    ribbon.setAttribute('d', ''); detail.setAttribute('d', '');
    svg.style.opacity = '0';
  };
  const resize = () => { reset(); bounds = svg.getBoundingClientRect(); };
  const append = () => {
    if (!pending) return;
    const p = pending; pending = null;
    const last = points[points.length - 1];
    if (!last || p.time - last.time > 180 || Math.hypot(p.x - last.x, p.y - last.y) > 180) {
      points = [{ ...p, width: 14 }]; return;
    }
    const distance = Math.hypot(p.x - last.x, p.y - last.y);
    if (distance < 2) return;
    const speed = distance / Math.max(8, p.time - last.time);
    const width = last.width * .65 + clamp(20 - speed * 7, 6, 20) * .35;
    points.push({ ...p, width });
    if (points.length > maxPoints) points.shift();
    let length = 0;
    for (let i = points.length - 1; i > 0; i--) {
      length += Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y);
      if (length > 360) { points.splice(0, i); break; }
    }
  };
  function draw(now: number) {
    points = points.filter(p => now - p.time < lifetime);
    append();
    if (points.length < 2) {
      ribbon!.setAttribute('d', ''); detail!.setAttribute('d', '');
      svg.style.opacity = '0'; return;
    }
    const upper: XY[] = [], lower: XY[] = [], accent: XY[] = [];
    const n = points.length;
    for (let i = 0; i < n; i++) {
      const p = points[i], a = points[Math.max(0, i - 1)], b = points[Math.min(n - 1, i + 1)];
      const dx = b.x - a.x, dy = b.y - a.y;
      const len = Math.hypot(dx, dy) || 1;
      const nx = -dy / len, ny = dx / len;
      const taper = Math.min(1, i / 4, (n - 1 - i) / 3);
      const age = clamp(1 - (now - p.time) / lifetime, 0, 1);
      const half = p.width * .5 * (.04 + .96 * taper) * Math.sqrt(age);
      upper.push({ x: p.x + nx * half, y: p.y + ny * half });
      lower.push({ x: p.x - nx * half, y: p.y - ny * half });
      accent.push({ x: p.x + nx * half * 1.5, y: p.y + ny * half * 1.5 });
    }
    const back = smoothPath(lower.reverse()).replace(/^M/, 'L');
    ribbon!.setAttribute('d', `${smoothPath(upper)}${back}Z`);
    detail!.setAttribute('d', smoothPath(accent));
    const idle = now - points[n - 1].time;
    svg.style.opacity = String(motion.matches ? 1 : clamp((lifetime - idle) / 450, 0, 1));
  }
  function tick(now: number) {
    frame = null;
    draw(now);
    if (points.length || pending) frame = requestAnimationFrame(tick);
  }
  const move = (event: PointerEvent) => {
    if (event.pointerType === 'touch' || !(event.target instanceof Element) ||
        event.target.closest('.peak-topbar, dialog, [role="dialog"], [aria-modal="true"]')) {
      reset(); return;
    }
    const x = event.clientX - bounds.left, y = event.clientY - bounds.top;
    if (x < 0 || y < 0 || x > bounds.width || y > bounds.height) { reset(); return; }
    pending = { x, y, time: performance.now() };
    if (motion.matches) {
      draw(pending.time);
      if (timer !== null) window.clearTimeout(timer);
      timer = window.setTimeout(reset, lifetime);
    } else if (frame === null) frame = requestAnimationFrame(tick);
  };
  const leave = () => { pending = null; if (motion.matches) reset(); };
  workspace.addEventListener('pointermove', move, true);
  workspace.addEventListener('pointerleave', leave);
  window.addEventListener('blur', reset);
  window.addEventListener('resize', resize);
  motion.addEventListener('change', reset);
  return () => {
    workspace.removeEventListener('pointermove', move, true);
    workspace.removeEventListener('pointerleave', leave);
    window.removeEventListener('blur', reset);
    window.removeEventListener('resize', resize);
    motion.removeEventListener('change', reset);
    reset();
  };
}
