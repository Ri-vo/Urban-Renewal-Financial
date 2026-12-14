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
  const clear = () => {
    if (frame !== null) cancelAnimationFrame(frame);
    frame = null;
    dabs = [];
    ctx.clearRect(0, 0, width, height);
  };
  const resize = () => {
    clear();
    const bounds = canvas.getBoundingClientRect();
    width = bounds.width; height = bounds.height;
    const scale = Math.min(window.devicePixelRatio || 1, 1.5);
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
  };
  const render = (now: number) => {
    frame = null;
    const reduced = motion.matches;
    if (!reduced) dabs = dabs.filter(d => now - d.time < 1400);
    ctx.clearRect(0, 0, width, height);
    for (const dab of dabs) {
      const age = Math.max(0, (now - dab.time) / 1400);
      const bloom = reduced ? 1 : 1 - Math.exp(-5 * age);
      const size = 225 + 115 * bloom;
      ctx.save();
      ctx.translate(dab.x, dab.y);
      ctx.rotate(dab.rotation);
      ctx.globalAlpha = reduced ? .68 : (.60 + .22 * bloom) * Math.pow(Math.max(0, 1 - age), 1.15);
      ctx.drawImage(dab.stamp, -size / 2, -size / 2, size, size);
      ctx.restore();
    }
    if (!reduced && dabs.length) frame = requestAnimationFrame(render);
  };
  const move = (event: PointerEvent) => {
    if (event.pointerType === 'touch' || !(event.target instanceof Element) ||
        event.target.closest('.peak-topbar, dialog, [role="dialog"], [aria-modal="true"]')) {
      clear();
      return;
    }
    const bounds = canvas.getBoundingClientRect();
    const x = event.clientX - bounds.left, y = event.clientY - bounds.top;
    if (x < 0 || y < 0 || x > width || y > height) return;
    const now = performance.now();
    const last = dabs[dabs.length - 1];
    if (last && Math.hypot(x - last.x, y - last.y) < 52) return;
    const index = sequence++;
    dabs.push({ x, y, time: now, stamp: stamps[index % stamps.length], rotation: index * 2.39996 });
    dabs = dabs.slice(motion.matches ? -3 : -6);
    if (frame === null) render(now);
  };
  const leave = () => { if (motion.matches) clear(); };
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
