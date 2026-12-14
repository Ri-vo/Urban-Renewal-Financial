// Rasterize a single ink wash once; only transform and opacity change at runtime.
function paintWash(canvas: HTMLCanvasElement) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return false;
  canvas.width = 680;
  canvas.height = 520;
  ctx.scale(2, 2);
  const wash = ctx.createRadialGradient(165, 124, 12, 165, 124, 145);
  wash.addColorStop(0, 'rgba(186,121,69,.38)');
  wash.addColorStop(.55, 'rgba(201,151,101,.25)');
  wash.addColorStop(1, 'rgba(211,174,136,.025)');
  ctx.fillStyle = wash;
  ctx.fill(new Path2D('M28 157 C13 126 41 86 82 67 C110 48 153 66 191 43 C228 22 278 48 292 81 C307 112 277 126 286 157 C297 191 258 206 219 201 C173 194 152 230 109 211 C75 196 47 188 28 157Z'));
  const dilute = ctx.createLinearGradient(60, 200, 270, 70);
  dilute.addColorStop(0, 'rgba(155,116,86,.06)');
  dilute.addColorStop(.45, 'rgba(185,136,96,.25)');
  dilute.addColorStop(1, 'rgba(210,168,121,.04)');
  ctx.fillStyle = dilute;
  ctx.fill(new Path2D('M49 170 C54 140 82 133 105 105 C125 79 155 91 184 75 C223 49 252 65 267 90 C242 103 235 126 206 144 C171 169 141 156 112 189 C88 204 63 191 49 170Z'));
  ctx.fillStyle = 'rgba(166,117,79,.105)';
  ctx.fill(new Path2D('M75 148 C93 127 115 133 145 106 C168 84 204 90 222 82 C199 103 184 116 156 124 C119 134 108 164 75 148Z'));
  // Distort the painted edge and add paper grain once, not on every frame.
  const { width, height } = canvas;
  const source = ctx.getImageData(0, 0, width, height);
  const result = ctx.createImageData(width, height);
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
    const sx = Math.round(x + 5 * Math.sin(y * .13 + x * .04) + 3 * Math.sin(y * .33));
    const sy = Math.round(y + 5 * Math.sin(x * .12 - y * .035) + 3 * Math.sin(x * .29));
    if (sx < 0 || sx >= width || sy < 0 || sy >= height) continue;
    const from = (sy * width + sx) * 4, to = (y * width + x) * 4;
    const grain = ((Math.imul(x + 1, 374761393) ^ Math.imul(y + 1, 668265263)) >>> 0) % 97 / 96;
    result.data[to] = source.data[from];
    result.data[to + 1] = source.data[from + 1];
    result.data[to + 2] = source.data[from + 2];
    result.data[to + 3] = source.data[from + 3] * (.86 + .24 * grain);
  }
  ctx.putImageData(result, 0, 0);
  return true;
}

export function attachHomeWash(canvas: HTMLCanvasElement) {
  const workspace = canvas.parentElement;
  if (!workspace || !paintWash(canvas)) return;
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  let frame: number | null = null;
  let active = false, positioned = false;
  let x = 0, y = 0, tx = 0, ty = 0, stretch = 0, angle = 0, opacity = 0;
  let previous = 0;
  const paint = () => {
    canvas.style.transform = `translate3d(${x - 170}px, ${y - 130}px, 0) rotate(${angle}deg) scale(${1 + stretch}, ${1 - stretch * .5})`;
    canvas.style.opacity = String(opacity);
  };
  const stop = () => {
    if (frame !== null) cancelAnimationFrame(frame);
    frame = null;
    previous = 0;
  };
  const reset = () => {
    stop();
    active = positioned = false;
    opacity = stretch = angle = 0;
    canvas.style.opacity = '0';
  };
  function schedule() {
    if (frame === null) frame = requestAnimationFrame(tick);
  }
  function tick(now: number) {
    frame = null;
    const dt = previous ? Math.min(48, now - previous) : 16.7;
    previous = now;
    const ease = 1 - Math.exp(-dt / 75);
    const dx = tx - x, dy = ty - y;
    const speed = Math.min(1, Math.hypot(dx, dy) / 145);
    x += dx * ease; y += dy * ease;
    stretch += ((active ? .10 * speed : 0) - stretch) * ease;
    angle += ((active ? 8 * Math.max(-1, Math.min(1, dx / 145)) : 0) - angle) * ease;
    const targetOpacity = active ? .90 - .18 * speed : 0;
    opacity += (targetOpacity - opacity) * (1 - Math.exp(-dt / 100));
    if (!active && opacity < .008) { reset(); return; }
    if (active && Math.hypot(tx - x, ty - y) < .3 && Math.abs(stretch) < .001 && Math.abs(angle) < .03 && Math.abs(opacity - .90) < .003) {
      x = tx; y = ty; stretch = angle = 0; opacity = .90;
      paint(); stop(); return;
    }
    paint(); schedule();
  }
  const leave = () => {
    if (!active) return;
    active = false;
    if (motion.matches) reset();
    else schedule();
  };
  const move = (event: PointerEvent) => {
    if (event.pointerType === 'touch' || !(event.target instanceof Element) ||
        event.target.closest('.peak-topbar, dialog, [role="dialog"], [aria-modal="true"]')) {
      reset(); return;
    }
    tx = event.clientX; ty = event.clientY;
    active = true;
    if (!positioned) { x = tx; y = ty; positioned = true; }
    if (motion.matches) {
      stop(); x = tx; y = ty; stretch = angle = 0; opacity = .90; paint();
    } else schedule();
  };
  workspace.addEventListener('pointermove', move, true);
  workspace.addEventListener('pointerleave', leave);
  window.addEventListener('blur', reset);
  window.addEventListener('resize', reset);
  motion.addEventListener('change', reset);
  return () => {
    workspace.removeEventListener('pointermove', move, true);
    workspace.removeEventListener('pointerleave', leave);
    window.removeEventListener('blur', reset);
    window.removeEventListener('resize', reset);
    motion.removeEventListener('change', reset);
    reset();
  };
}
