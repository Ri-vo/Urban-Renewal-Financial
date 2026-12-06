import { useLayoutEffect, useRef, type FormEvent } from 'react';

function values(form: HTMLFormElement) {
  return JSON.stringify(Array.from(new FormData(form).entries()));
}

export function managementDraftChanged(initial: string, current: string, invalid: boolean) {
  return invalid || initial !== current;
}

export function mayDiscardManagementDraft(dirty: boolean, busy: boolean, confirm: () => boolean) {
  return !busy && (!dirty || confirm());
}

export function useManagementDirty(onDirty: (dirty: boolean) => void, ready: unknown = true) {
  const ref = useRef<HTMLFormElement>(null);
  const initial = useRef('');
  const dirty = useRef(false);
  useLayoutEffect(() => {
    if (ref.current && !dirty.current) initial.current = values(ref.current);
  }, [ready]);
  function changed(event: FormEvent<HTMLFormElement>) {
    const invalid = Array.from(event.currentTarget.elements).some(element =>
      element instanceof HTMLInputElement && element.validity.badInput);
    dirty.current = managementDraftChanged(initial.current, values(event.currentTarget), invalid);
    onDirty(dirty.current);
  }
  return { ref, changed };
}
