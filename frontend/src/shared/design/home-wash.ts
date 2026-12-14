// Original cursor-following gradient; no canvas or simulation.
export function attachHomeWash(layer: HTMLDivElement) {
  const workspace = layer.parentElement;
  if (!workspace) return;
  const hide = () => { layer.style.opacity = '0'; };
  const move = (event: PointerEvent) => {
    if (event.pointerType === 'touch' || !(event.target instanceof Element) ||
        event.target.closest('.peak-topbar, dialog, [role="dialog"], [aria-modal="true"]')) {
      hide();
      return;
    }
    const bounds = layer.getBoundingClientRect();
    const x = event.clientX - bounds.left, y = event.clientY - bounds.top;
    if (x < 0 || y < 0 || x > bounds.width || y > bounds.height) {
      hide();
      return;
    }
    layer.style.setProperty('--ambient-x', x + 'px');
    layer.style.setProperty('--ambient-y', y + 'px');
    layer.style.opacity = '1';
  };
  workspace.addEventListener('pointermove', move, true);
  workspace.addEventListener('pointerleave', hide);
  window.addEventListener('blur', hide);
  return () => {
    workspace.removeEventListener('pointermove', move, true);
    workspace.removeEventListener('pointerleave', hide);
    window.removeEventListener('blur', hide);
    hide();
  };
}
