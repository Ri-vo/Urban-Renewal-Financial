import { useEffect, useId, useRef } from 'react';
import type { ReactNode } from 'react';

/** 흰 배경 팝업 · 뒤 화면은 어둡게, 우측 상단 X로 닫고 연 버튼으로 포커스를 돌려준다. */
export function CvModal({ open, onClose, title, children, wide = false, className }: {
  open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean; className?: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<Element | null>(null);
  const titleId = useId();
  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (open && !node.open) { opener.current = document.activeElement; node.showModal(); }
    if (!open && node.open) {
      node.close();
      const back = opener.current;
      if (back instanceof HTMLElement && back.isConnected) back.focus({ preventScroll: true });
    }
  }, [open]);
  return <dialog ref={dialog} className={`cv-modal${wide ? ' is-wide' : ''}${className ? ' ' + className : ''}`} aria-labelledby={titleId}
    onCancel={event => { event.preventDefault(); onClose(); }}
    onClick={event => { if (event.target === dialog.current) onClose(); }}>
    {open && <div className="cv-modal-body">
      <div className="cv-modal-head"><h2 id={titleId}>{title}</h2>
        <button type="button" className="cv-modal-close" aria-label="닫기" onClick={onClose}><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg></button>
      </div>
      {children}
    </div>}
  </dialog>;
}
