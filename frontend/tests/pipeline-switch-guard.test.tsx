import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create, type ReactTestInstance, type ReactTestRenderer } from 'react-test-renderer';
import { webcrypto } from 'node:crypto';
import { reviewState } from '../src/state';

// #240 (2026-11-30): unapplied Review edits must not be dropped by a Pipeline-side Review remount.
Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
if (!globalThis.crypto) Object.defineProperty(globalThis, 'crypto', { value: webcrypto });
const data = new Map<string, string>(); const listeners = new Set<() => void>();
Object.assign(globalThis, {
  sessionStorage: { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => data.set(k, v), removeItem: (k: string) => data.delete(k) },
  location: { hash: '' }, history: { state: null, replaceState: () => {} },
  addEventListener: (_: string, cb: () => void) => listeners.add(cb), removeEventListener: (_: string, cb: () => void) => listeners.delete(cb),
  requestAnimationFrame: (callback: FrameRequestCallback) => { callback(0); return 0; },
  window: { scrollTo: () => {} }, document: { title: '', querySelector: () => null, activeElement: null, addEventListener() {}, removeEventListener() {} },
  fetch: async () => new Response('{}', { status: 503 }),
});
const A = '00000000-0000-4000-8000-0000000000a1', B = '00000000-0000-4000-8000-0000000000b2';
const deal = (id: string, name: string) => ({ local_deal_id: id, display_name: name, entry_origin: 'manual_proposal', provenance: '',
  official_id_hint: '', lifecycle: 'active', created_at: '2026-12-05T00:00:00.000Z', identity: null, identityReason: '사용자 제안' });
const text = (node: ReactTestInstance | string): string => typeof node === 'string' ? node : node.children.map(text).join('');

// Stand-in for main.tsx App: its unapplied edit lives only in component state, like draftBlocked/timingDraft.
const stub = { mounts: 0, props: null as any, dirty: false, setDirty: (_: boolean) => {} };
function Review(props: any) {
  stub.props = props;
  const [dirty, setDirty] = React.useState(false);
  stub.dirty = dirty; stub.setDirty = setDirty;
  React.useEffect(() => { stub.mounts += 1; }, []);
  React.useEffect(() => { props.onUnappliedChange?.(dirty); }, [dirty, props.onUnappliedChange]);
  return <div />;
}

test('switching proposal or opening a new review asks before dropping unapplied Review edits', async () => {
  const { WorkspaceShell } = await import('../src/shared/design/WorkspaceShell');
  const { PipelineWorkspace } = await import('../src/features/deal-pipeline/PipelineWorkspace');
  const { PIPELINE_KEY } = await import('../src/features/deal-pipeline/pipeline');
  data.clear(); listeners.clear(); location.hash = '#/home';
  data.set(PIPELINE_KEY, JSON.stringify({ version: 1, activeId: A, cases: [deal(A, '제안 A'), deal(B, '제안 B')] }));
  let r!: ReactTestRenderer;
  await act(async () => { r = create(<WorkspaceShell><PipelineWorkspace Review={Review} /></WorkspaceShell>); });
  const buttons = () => r.root.findAll(node => node.type === 'button');
  const button = (label: string) => buttons().find(node => (node.props['aria-label'] ?? text(node)).includes(label))!;
  const dialogText = () => r.root.findAll(node => node.type === 'dialog').map(text).join('');
  await act(async () => { button('제안 확인하기').props.onClick(); });
  assert.equal(stub.props.proposalId, A); assert.equal(stub.mounts, 1);

  await act(async () => { stub.setDirty(true); });
  await act(async () => { button('제안 B').props.onClick(); });
  // Before the guard, the Review key changed to B and the unapplied edit was lost (remount).
  assert.equal(stub.props.proposalId, A, 'proposal switch must wait for an explicit choice');
  assert.equal(stub.mounts, 1, 'Review must not remount while the choice is pending');
  assert.equal(stub.dirty, true);
  assert.match(dialogText(), /적용하지 않은 입력/);

  await act(async () => { button('입력 유지').props.onClick(); });
  assert.equal(dialogText(), ''); assert.equal(stub.props.proposalId, A); assert.equal(stub.dirty, true);
  assert.equal(JSON.parse(data.get(PIPELINE_KEY)!).activeId, A);

  await act(async () => { button('별도 가정으로 분석하기').props.onClick(); });
  assert.match(dialogText(), /적용하지 않은 입력/); assert.equal(stub.props.proposalId, A);
  await act(async () => { button('편집으로 돌아가기').props.onClick(); });
  assert.equal(location.hash, '#/finance'); assert.equal(stub.props.proposalId, A); assert.equal(stub.dirty, true);

  location.hash = '#/home'; await act(async () => { listeners.forEach(listener => listener()); });
  await act(async () => { button('제안 B').props.onClick(); });
  await act(async () => { button('변경 버리고 이동').props.onClick(); });
  assert.equal(stub.props.proposalId, B); assert.equal(stub.mounts, 2); assert.equal(stub.dirty, false);
  assert.equal(JSON.parse(data.get(PIPELINE_KEY)!).activeId, B);

  // No unapplied edit: switching keeps the previous direct behavior.
  await act(async () => { button('제안 A').props.onClick(); });
  assert.equal(dialogText(), ''); assert.equal(stub.props.proposalId, A); assert.equal(stub.mounts, 3);

  // Opening the original proposal from Management (originProposalId in the hash) remounts Review too, so it asks the same way.
  await act(async () => { stub.setDirty(true); });
  location.hash = '#/home/proposal/' + B; await act(async () => { listeners.forEach(listener => listener()); });
  assert.match(dialogText(), /적용하지 않은 입력/); assert.equal(stub.props.proposalId, A); assert.equal(stub.dirty, true);
  await act(async () => { button('변경 버리고 이동').props.onClick(); });
  assert.equal(stub.props.proposalId, B);

  // Adding a manual proposal makes it active, which also remounts Review.
  await act(async () => { stub.setDirty(true); });
  await act(async () => { button('제안 추가').props.onClick(); });
  const formData = globalThis.FormData; let resets = 0;
  Object.assign(globalThis, { FormData: class { constructor(private form: any) {} get(key: string) { return this.form.fields[key] ?? null; } } });
  const form = { fields: { name: '제안 C' }, reset: () => { resets += 1; } };
  const submit = () => r.root.findAll(node => node.type === 'form' && node.props.className === 'cv-review-add')[0].props.onSubmit({ preventDefault() {}, currentTarget: form });
  try {
    await act(async () => { submit(); });
    assert.match(dialogText(), /적용하지 않은 입력/); assert.equal(JSON.parse(data.get(PIPELINE_KEY)!).cases.length, 2);
    await act(async () => { button('입력 유지').props.onClick(); });
    assert.equal(stub.props.proposalId, B); assert.equal(stub.dirty, true); assert.equal(resets, 0);
    await act(async () => { submit(); });
    await act(async () => { button('변경 버리고 이동').props.onClick(); });
    const registry = JSON.parse(data.get(PIPELINE_KEY)!);
    assert.equal(registry.cases.length, 3); assert.equal(stub.props.proposalId, registry.activeId); assert.equal(resets, 1);
  } finally { Object.assign(globalThis, { FormData: formData }); }
  await act(async () => { r.unmount(); });
});

test('capturing a review keeps session, decision and memo, and the saved proposal cannot be captured again', async () => {
  const { WorkspaceShell } = await import('../src/shared/design/WorkspaceShell');
  const { PipelineWorkspace } = await import('../src/features/deal-pipeline/PipelineWorkspace');
  const { PIPELINE_KEY, draftKey } = await import('../src/features/deal-pipeline/pipeline');
  data.clear(); listeners.clear(); location.hash = '#/decision';
  const request = { contract_version: 'test', model_version: 'test', plan: { site_id: 's', plan_id: 'p', version: 1, source_version: 'v' },
    scenario: { site_id: 's', plan_id: 'p', scenario_id: 'x', version: 1, plan_version: 1 }, budget: {}, finance: {} };
  const raw = reviewState.saveInputs({ case: 'synthetic', restoreA: request as any, restoreB: request as any, decision: 'hold', note: 'memo', decisionBasis: request as any });
  const live: any = { session: { session_id: 's1', event_version: 1, view: { mode: 'mock', source_state: 'ready', mapping: { site_id: 's' }, snapshot_id: 'snapshot',
    source: { source_version: 'v', records: [] }, request: { budget: {} } } }, pair: null, lastRun: null, baseline: request, screeningTemplate: null, needsRefresh: false, decisionInherited: false };
  let r!: ReactTestRenderer;
  await act(async () => { r = create(<WorkspaceShell><PipelineWorkspace Review={Review} /></WorkspaceShell>); });
  let saved = false;
  await act(async () => { saved = stub.props.onCapture(live, raw, 'candidate'); });
  assert.equal(saved, true);
  const id = stub.props.proposalId as string;
  assert.equal(stub.props.liveReview, live);
  const stored = reviewState.restoreInputs(data.get(draftKey(id)) ?? null);
  assert.equal(stored?.decision, 'hold'); assert.equal(stored?.note, 'memo');
  // The saved proposal already owns this review; a second capture would register a duplicate and move the live session.
  assert.equal(stub.props.onCapture, undefined);
  assert.equal(JSON.parse(data.get(PIPELINE_KEY)!).cases.length, 1);
  await act(async () => { r.unmount(); });
});

test('#293 proposal history shows access failure and damaged records apart from a normal empty history', async () => {
  const { WorkspaceShell } = await import('../src/shared/design/WorkspaceShell');
  const { PipelineWorkspace } = await import('../src/features/deal-pipeline/PipelineWorkspace');
  const { PIPELINE_KEY, draftKey } = await import('../src/features/deal-pipeline/pipeline');
  const render = async () => {
    // '받은 제안' is its own route now; each render starts from Home again.
    location.hash = '#/home';
    let r!: ReactTestRenderer;
    await act(async () => { r = create(<WorkspaceShell><PipelineWorkspace Review={Review} /></WorkspaceShell>); });
    await act(async () => { r.root.findAll(node => node.type === 'button').find(node => text(node).includes('제안 확인하기'))!.props.onClick(); });
    const html = r.root.findAll(node => node.type === 'details').map(text).join('');
    await act(async () => { r.unmount(); });
    return html;
  };
  data.clear(); listeners.clear(); location.hash = '#/home';
  data.set(PIPELINE_KEY, JSON.stringify({ version: 1, activeId: A, cases: [deal(A, '제안 A')] }));
  assert.match(await render(), /기록된 계산 이력이 없습니다/);
  data.set(draftKey(A) + ':runs', '{bad');
  const damaged = await render();
  assert.match(damaged, /형식 불일치 · 기존 이력 보존/); assert.doesNotMatch(damaged, /기록된 계산 이력이 없습니다/);
  assert.equal(data.get(draftKey(A) + ':runs'), '{bad');
  // Recovery: the damaged record moves to a separate key (kept, not deleted) and the history starts empty again.
  {
    location.hash = '#/home';
    let r!: ReactTestRenderer;
    await act(async () => { r = create(<WorkspaceShell><PipelineWorkspace Review={Review} /></WorkspaceShell>); });
    await act(async () => { r.root.findAll(node => node.type === 'button').find(node => text(node).includes('제안 확인하기'))!.props.onClick(); });
    await act(async () => { r.root.findAll(node => node.type === 'button').find(node => text(node).includes('손상 이력 따로 보관'))!.props.onClick(); });
    await act(async () => { r.unmount(); });
  }
  assert.equal(data.get(draftKey(A) + ':runs'), undefined);
  assert.deepEqual([...data.entries()].filter(([key]) => key.startsWith(draftKey(A) + ':runs:damaged:')).map(([, value]) => value), ['{bad']);
  assert.match(await render(), /기록된 계산 이력이 없습니다/);
  data.set(draftKey(A) + ':runs', '{bad');
  const getItem = sessionStorage.getItem;
  (sessionStorage as any).getItem = (key: string) => { if (key.endsWith(':runs')) throw Error('SecurityError'); return getItem(key); };
  try {
    const denied = await render();
    assert.match(denied, /계산 이력을 읽지 못했습니다/); assert.doesNotMatch(denied, /기록된 계산 이력이 없습니다/);
  } finally { (sessionStorage as any).getItem = getItem; }
});
