// A lightweight, non-physical approximation of wet pigment on paper.
function makeStamp(seed: number) {
  const stamp = document.createElement('canvas');
  const size = 192;
  stamp.width = stamp.height = size;
  const ctx = stamp.getContext('2d')!;
  const image = ctx.createImageData(size, size);
  const smooth = (a: number, b: number, t: number) => {
    const v = Math.max(0, Math.min(1, (t - a) / (b - a)));
    return v * v * (3 - 2 * v);
  };
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    const u = (x + .5 - size / 2) / (size * .43);
    const v = (y + .5 - size / 2) / (size * .43);
    const angle = Math.atan2(v, u);
    const edge = .89 + .11 * Math.sin(3 * angle + seed) + .07 * Math.sin(5 * angle - seed * 2) + .035 * Math.sin(11 * angle + seed);
    const r = Math.hypot(u, v) / edge;
    const cloud = .76 + .13 * Math.sin(u * 9 + v * 5 + seed) + .11 * Math.sin(v * 12 - u * 6 + seed);
    const grain = ((Math.imul(x + 1, 374761393) ^ Math.imul(y + 1, 668265263) ^ seed) >>> 0) % 97 / 96;
    const body = (1 - smooth(.05, 1, r)) * cloud;
    const rim = Math.exp(-Math.pow((r - .77) / .095, 2)) * .16;
    const alpha = Math.max(0, (body + rim) * (0.87 + .23 * grain)) * .32;
    const i = (y * size + x) * 4;
    image.data[i] = 183 + Math.round(29 * cloud);
    image.data[i + 1] = 117 + Math.round(32 * cloud);
    image.data[i + 2] = 73 + Math.round(27 * cloud);
    image.data[i + 3] = Math.round(alpha * 255);
  }
  ctx.putImageData(image, 0, 0);
  return stamp;
}

type Dab = { x: number; y: number; time: number; stamp: HTMLCanvasElement; rotation: number };

export function attachHomeWash(canvas: HTMLCanvasElement) {
  const workspace = canvas.parentElement;
  const ctx = canvas.getContext('2d');
  if (!workspace || !ctx) return;
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const stamps = [1, 4, 9, 15].map(makeStamp);
  let dabs: Dab[] = [];
  let frame: number | null = null;
  let sequence = 0;
  let width = 0, height = 0;
  let pending: { x: number; y: number } | null = null;
  let last: { x: number; y: number } | null = null;
  let dirty: { x: number; y: number; right: number; bottom: number } | null = null;
  let lastRender = -Infinity;
  const clearPaint = () => {
    if (dirty) ctx.clearRect(dirty.x, dirty.y, dirty.right - dirty.x, dirty.bottom - dirty.y);
    dirty = null;
  };
  const clear = () => {
    if (frame !== null) cancelAnimationFrame(frame);
    frame = null;
    dabs = [];
    pending = last = null;
    clearPaint();
    lastRender = -Infinity;
  };
  const resize = () => {
    clear();
    const bounds = canvas.getBoundingClientRect();
    width = bounds.width; height = bounds.height;
    const scale = .75;
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
  };
  const lifetime = 1400;
  const spacing = 26;
  const schedule = () => {
    if (frame === null) frame = requestAnimationFrame(render);
  };
  const deposit = (now: number, reduced: boolean) => {
    if (!pending) return;
    const point = pending;
    pending = null;
    const add = (x: number, y: number) => {
      const index = sequence++;
      dabs.push({ x, y, time: now, stamp: stamps[index % stamps.length], rotation: index * 2.39996 });
      last = { x, y };
    };
    if (!last || reduced) {
      if (reduced) dabs = [];
      add(point.x, point.y);
      return;
    }
    const dx = point.x - last.x, dy = point.y - last.y;
    const distance = Math.hypot(dx, dy);
    if (distance < spacing || dabs.length >= 32) return;
    const origin = last;
    const count = Math.min(4, Math.floor(distance / spacing), 32 - dabs.length);
    for (let i = 1; i <= count; i++) {
      const fraction = Math.min(1, i * spacing / distance);
      add(origin.x + dx * fraction, origin.y + dy * fraction);
    }
    if (count === 4 && distance > spacing * 4) last = point;
  };
  function render(now: number) {
    if (!ctx) return;
    frame = null;
    if (now - lastRender < 15) { schedule(); return; }
    lastRender = now;
    const reduced = motion.matches;
    if (!reduced) dabs = dabs.filter(d => now - d.time < lifetime);
    deposit(now, reduced);
    clearPaint();
    ctx.globalAlpha = 1;
    for (const dab of dabs) {
      const age = Math.max(0, (now - dab.time) / lifetime);
      const bloom = reduced ? 1 : 1 - Math.exp(-5 * age);
      const size = 225 + 115 * bloom;
      // Rotated stamps fit within this conservative bounding square.
      const radius = size * Math.SQRT1_2 + 3;
      const x = Math.max(0, Math.floor(dab.x - radius));
      const y = Math.max(0, Math.floor(dab.y - radius));
      const right = Math.min(width, Math.ceil(dab.x + radius));
      const bottom = Math.min(height, Math.ceil(dab.y + radius));
      dirty = dirty ? { x: Math.min(dirty.x, x), y: Math.min(dirty.y, y), right: Math.max(dirty.right, right), bottom: Math.max(dirty.bottom, bottom) } : { x, y, right, bottom };
      ctx.save();
      ctx.translate(dab.x, dab.y);
      ctx.rotate(dab.rotation);
      ctx.globalAlpha = reduced ? .68 : (.34 + .13 * bloom) * Math.pow(Math.max(0, 1 - age), 1.15);
      ctx.drawImage(dab.stamp, -size / 2, -size / 2, size, size);
      ctx.restore();
    }
    if (!reduced && dabs.length) schedule();
    else if (!dabs.length) last = null;
  }
  const move = (event: PointerEvent) => {
    if (event.pointerType === 'touch' || !(event.target instanceof Element) ||
        event.target.closest('.peak-topbar, dialog, [role="dialog"], [aria-modal="true"]')) {
      clear();
      return;
    }
    const bounds = canvas.getBoundingClientRect();
    const x = event.clientX - bounds.left, y = event.clientY - bounds.top;
    if (x < 0 || y < 0 || x > width || y > height) return;
    pending = { x, y };
    schedule();
  };
  const leave = () => {
    pending = last = null;
    if (motion.matches) clear();
  };
  resize();
  workspace.addEventListener('pointermove', move, true);
  workspace.addEventListener('pointerleave', leave);
  window.addEventListener('blur', clear);
  window.addEventListener('resize', resize);
  motion.addEventListener('change', clear);
  return () => {
    workspace.removeEventListener('pointermove', move, true);
    workspace.removeEventListener('pointerleave', leave);
    window.removeEventListener('blur', clear);
    window.removeEventListener('resize', resize);
    motion.removeEventListener('change', clear);
    clear();
  };
}
