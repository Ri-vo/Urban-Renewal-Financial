import { useLayoutEffect, useState, type RefObject } from 'react';

export function useAtlasPopoverPosition(
  open: boolean,
  triggerRef: RefObject<HTMLElement | null>,
  popoverRef: RefObject<HTMLElement | null>,
) {
  const [popoverStyle, setPopoverStyle] = useState<{ top: number; left: number }>();
  useLayoutEffect(() => {
    if (!open) {
      setPopoverStyle(undefined);
      return;
    }
    function updatePopoverPosition() {
      const button = triggerRef.current;
      const popover = popoverRef.current;
      if (!button || !popover || typeof button.getBoundingClientRect !== 'function' || typeof popover.getBoundingClientRect !== 'function') {
        return;
      }
      if (typeof window === 'undefined' || typeof window.innerWidth !== 'number' || typeof window.innerHeight !== 'number') {
        return;
      }
      const margin = 12;
      const gap = 8;
      const btnRect = button.getBoundingClientRect();
      const popRect = popover.getBoundingClientRect();
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const popWidth = popRect.width || Math.min(460, vw - margin * 2);
      const popHeight = popRect.height || 0;
      const paneRight = button.closest('.atlas-results-pane')?.getBoundingClientRect().right ?? btnRect.right;
      const rightStart = paneRight + gap;
      const rightSpace = vw - margin - rightStart;

      let left: number;
      let top: number;
      if (rightSpace >= popWidth) {
        left = rightStart;
        top = Math.max(margin, Math.min(btnRect.top, vh - popHeight - margin));
      } else {
        left = Math.max(margin, Math.min(btnRect.left, vw - popWidth - margin));
        const belowTop = btnRect.bottom + gap;
        const aboveTop = btnRect.top - gap - popHeight;
        if (belowTop + popHeight <= vh - margin || aboveTop < margin) {
          top = Math.max(margin, Math.min(belowTop, vh - popHeight - margin));
        } else {
          top = aboveTop;
        }
      }
      setPopoverStyle(current =>
        current && current.top === top && current.left === left ? current : { top, left },
      );
    }
    updatePopoverPosition();
    const observer = typeof ResizeObserver === "undefined" ? undefined : new ResizeObserver(updatePopoverPosition);
    if (popoverRef.current) observer?.observe(popoverRef.current);
    function onScroll(event: Event) {
      if (event.target === popoverRef.current) return;
      updatePopoverPosition();
    }
    if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
      window.addEventListener('resize', updatePopoverPosition);
      window.addEventListener('scroll', onScroll, true);
      return () => {
        observer?.disconnect();
        window.removeEventListener('resize', updatePopoverPosition);
        window.removeEventListener('scroll', onScroll, true);
      };
    }
  }, [open, triggerRef, popoverRef]);
  return popoverStyle;
}
