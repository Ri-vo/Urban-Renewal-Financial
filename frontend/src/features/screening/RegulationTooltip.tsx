import { useId, useRef } from 'react';
import './regulation-tooltip.css';

export function RegulationTooltip({ label, description }: { label: string; description?: string }) {
  const id = useId();
  const panel = useRef<HTMLSpanElement>(null);
  if (!description) return <>{label}</>;
  function show(anchor: HTMLButtonElement) {
    const popup = panel.current;
    if (!popup || popup.matches(':popover-open')) return;
    const rect = anchor.getBoundingClientRect();
    popup.style.left = `${Math.max(8, Math.min(rect.left, window.innerWidth - 288))}px`;
    popup.style.top = `${rect.bottom + 6}px`;
    popup.showPopover();
    if (popup.getBoundingClientRect().bottom > window.innerHeight - 8) {
      popup.style.top = `${Math.max(8, rect.top - popup.offsetHeight - 6)}px`;
    }
  }
  function hide() {
    if (panel.current?.matches(':popover-open')) panel.current.hidePopover();
  }
  return <>
    <button type="button" className="regulation-tooltip-trigger" aria-describedby={id}
      onMouseEnter={e => show(e.currentTarget)}
      onMouseLeave={e => { if (document.activeElement !== e.currentTarget) hide(); }}
      onFocus={e => show(e.currentTarget)} onBlur={hide}
      onClick={e => show(e.currentTarget)}
      onKeyDown={e => { if (e.key === 'Escape') hide(); }}>{label}</button>
    <span id={id} ref={panel} popover="manual" role="tooltip" className="regulation-tooltip-panel">
      <strong>{label}</strong>
      <span>{description}</span>
      <small>일반 개념 안내 · 개별 적용 기준은 별도 확인</small>
    </span>
  </>;
}
