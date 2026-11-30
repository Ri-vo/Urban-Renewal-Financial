import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create } from 'react-test-renderer';
import { managementDraftChanged, mayDiscardManagementDraft, useManagementDirty } from '../src/features/project-management/useManagementDirty';
import { useEditorFocus } from '../src/features/project-management/useEditorFocus';

test('editor focus survives cancel, loading/remount and project switches without stealing focus', async () => {
  const names = ['document', 'HTMLButtonElement', 'requestAnimationFrame', 'cancelAnimationFrame', 'IS_REACT_ACT_ENVIRONMENT'] as const;
  const previous = names.map(name => Object.getOwnPropertyDescriptor(globalThis, name));
  let calls = 0;
  class Button { disabled = false; focus() { calls++; } }
  let target: Button | null = new Button();
  const frames = new Map<number, FrameRequestCallback>();
  let next = 0;
  Object.assign(globalThis, {
    document: { getElementById: () => target }, HTMLButtonElement: Button,
    requestAnimationFrame: (callback: FrameRequestCallback) => { frames.set(++next, callback); return next; },
    cancelAnimationFrame: (id: number) => frames.delete(id), IS_REACT_ACT_ENVIRONMENT: true,
  });
  const flush = () => { const callbacks = [...frames.values()]; frames.clear(); callbacks.forEach(callback => callback(0)); };
  let focus!: ReturnType<typeof useEditorFocus>;
  type Props = { id: string; ready: boolean; editing: boolean; busy: boolean };
  function Harness(props: Props) { focus = useEditorFocus(props.id, props.ready, props.editing, props.busy); return null; }
  let renderer!: ReturnType<typeof create>;
  let props: Props = { id: 'A', ready: true, editing: false, busy: false };
  const render = async (changes: Partial<Props>) => {
    props = { ...props, ...changes };
    await act(async () => renderer.update(React.createElement(Harness, props)));
    flush();
  };
  try {
    await act(async () => { renderer = create(React.createElement(Harness, props)); });
    focus.remember('trigger', 'A');
    await render({ editing: true });
    focus.restore('A');
    await render({ editing: false });
    assert.equal(calls, 1, 'cancel returns focus to its trigger');
    await render({});
    assert.equal(calls, 1, 'later renders do not steal focus');

    focus.remember('trigger', 'A');
    await render({ editing: true });
    focus.restore('A');
    target = null;
    await render({ editing: false, ready: false, busy: true });
    assert.equal(calls, 1, 'save refresh cannot focus a removed trigger');
    target = new Button(); target.disabled = true;
    await render({ ready: true, busy: false });
    assert.equal(calls, 1, 'disabled triggers are not focused');
    target.disabled = false;
    await render({});
    assert.equal(calls, 2, 'refresh restores focus to the remounted trigger');

    focus.remember('trigger', 'A'); focus.restore('A');
    await render({ id: 'B' });
    assert.equal(calls, 2, 'navigation discards the previous project target');
    focus.remember('trigger', 'B'); focus.restore('A');
    await render({});
    assert.equal(calls, 2, 'a late save from A cannot focus B');
  } finally {
    if (renderer) await act(async () => renderer.unmount());
    names.forEach((name, index) => {
      const descriptor = previous[index];
      if (descriptor) Object.defineProperty(globalThis, name, descriptor);
      else Reflect.deleteProperty(globalThis, name);
    });
  }
});


test('draft comparison permits unchanged values and retains invalid or changed entries', () => {
  const original = JSON.stringify([['forecast_date', '2026-12-01'], ['reason', '']]);
  assert.equal(managementDraftChanged(original, original, false), false);
  assert.equal(managementDraftChanged(original, JSON.stringify([['forecast_date', '2026-12-02'], ['reason', '']]), false), true);
  assert.equal(managementDraftChanged(original, original, true), true);
  assert.equal(managementDraftChanged(original, original, false), false);
});


test('navigation and editor changes retain dirty input on cancel and cannot interrupt a save', () => {
  let confirmations = 0;
  const cancel = () => { confirmations++; return false; };
  assert.equal(mayDiscardManagementDraft(false, false, cancel), true);
  assert.equal(confirmations, 0);
  assert.equal(mayDiscardManagementDraft(true, false, cancel), false);
  assert.equal(confirmations, 1);
  assert.equal(mayDiscardManagementDraft(true, true, cancel), false);
  assert.equal(confirmations, 1);
  assert.equal(mayDiscardManagementDraft(true, false, () => true), true);
});


test('form dirty state survives rerender after failed save and clears when original values are restored', async () => {
  const names = ['FormData', 'HTMLInputElement', 'IS_REACT_ACT_ENVIRONMENT'] as const;
  const previous = names.map(name => Object.getOwnPropertyDescriptor(globalThis, name));
  const form = { entries: [['forecast_date', '2026-12-01']], elements: [] };
  class FakeFormData { constructor(private source: typeof form) {} entries() { return this.source.entries[Symbol.iterator](); } }
  Object.assign(globalThis, { FormData: FakeFormData, HTMLInputElement: class {}, IS_REACT_ACT_ENVIRONMENT: true });
  let current = false;
  function Harness({ revision }: { revision: number }) {
    const draft = useManagementDirty(value => { current = value; });
    return React.createElement('form', { ref: draft.ref, onInput: draft.changed, 'data-revision': revision });
  }
  let renderer!: ReturnType<typeof create>;
  try {
    await act(async () => { renderer = create(React.createElement(Harness, { revision: 0 }), { createNodeMock: () => form }); });
    form.entries = [['forecast_date', '2026-12-02']];
    await act(async () => renderer.root.findByType('form').props.onInput({ currentTarget: form }));
    assert.equal(current, true);
    await act(async () => renderer.update(React.createElement(Harness, { revision: 1 })));
    assert.equal(current, true, 'refresh after failure does not clear the draft');
    form.entries = [['forecast_date', '2026-12-01']];
    await act(async () => renderer.root.findByType('form').props.onInput({ currentTarget: form }));
    assert.equal(current, false);
  } finally {
    if (renderer) await act(async () => renderer.unmount());
    names.forEach((name, index) => { const descriptor = previous[index]; if (descriptor) Object.defineProperty(globalThis, name, descriptor); else Reflect.deleteProperty(globalThis, name); });
  }
});
