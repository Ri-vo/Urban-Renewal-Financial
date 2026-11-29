import { useEffect, useRef } from 'react';

export function useEditorFocus(projectId: string | null, ready: boolean, editing: boolean, busy: boolean) {
  const origin = useRef<{ projectId: string; id: string } | null>(null);
  const pending = useRef(false);
  useEffect(() => { origin.current = null; pending.current = false; }, [projectId]);
  // Saving may replace the page with a loading state and remount its buttons.
  useEffect(() => {
    if (!pending.current || editing || !ready || busy) return;
    const frame = requestAnimationFrame(() => {
      if (origin.current?.projectId !== projectId) { pending.current = false; return; }
      const target = document.getElementById(origin.current.id);
      if (target instanceof HTMLButtonElement && !target.disabled) {
        target.focus();
        pending.current = false;
      }
    });
    return () => cancelAnimationFrame(frame);
  });
  return {
    remember(id: string, owner: string) { origin.current = { projectId: owner, id }; pending.current = false; },
    restore(owner: string) { if (origin.current?.projectId === owner) pending.current = true; },
  };
}
