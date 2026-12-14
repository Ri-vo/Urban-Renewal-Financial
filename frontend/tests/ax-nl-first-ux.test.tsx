import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create, type ReactTestInstance, type ReactTestRenderer } from 'react-test-renderer';
import { axReviewIdFromHash, pageFromHash } from '../src/shared/design/management-model';
import {
  appendDemoFollowUp,
  applyDemoAction,
  createDemoReviewState,
} from '../src/features/ax-review/demo-fixtures';
import { resolveAxReviewRoute, startAxReview } from '../src/features/ax-review/ax-session-store';
import { NlHomeComposer } from '../src/features/deal-pipeline/NlHomeComposer';

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

const text = (node: ReactTestInstance | string): string =>
  typeof node === 'string' ? node : node.children.map(text).join('');

test('ax review hash routing resolves #/ax/review and #/ax/review/:id safely', () => {
  assert.equal(pageFromHash('#/ax/review'), 'ax-review');
  assert.equal(pageFromHash('#/ax/review/demo'), 'ax-review');
  assert.equal(axReviewIdFromHash('#/ax/review/demo'), 'demo');
  assert.equal(axReviewIdFromHash('#/ax/review'), null);
  assert.equal(pageFromHash('#/ax/review/bad/extra'), null);
  assert.equal(axReviewIdFromHash('#/ax/review/bad/extra'), null);
});

test('NL Home composer isolates real projects from demo analysis and handles suggestions', async () => {
  let submitted: { isDemo: boolean; siteName: string | null; prompt: string } | null = null;
  let r!: ReactTestRenderer;
  const realSites = [{ id: 'mgmt-real-1', name: '실제 관리 사업지 A', subtitle: '사업관리 · v1', isDemo: false }];

  await act(async () => {
    r = create(
      <NlHomeComposer
        realSites={realSites}
        onStartReview={(site, prompt) => {
          submitted = { isDemo: !!site?.isDemo, siteName: site?.name ?? null, prompt };
        }}
        onOpenDemo={() => {}}
      />,
    );
  });

  const allButtons = () => r.root.findAll(n => n.type === 'button');
  await act(async () => {
    allButtons().find(b => text(b).includes('수주 사전검토'))!.props.onClick();
  });
  const textarea = r.root.findByType('textarea');
  assert.match(textarea.props.value, /사전검토/);

  // Open picker and select the real project
  await act(async () => {
    allButtons().find(b => text(b).includes('+ 사업지 선택'))!.props.onClick();
  });
  await act(async () => {
    allButtons().find(b => text(b).includes('실제 관리 사업지 A'))!.props.onClick();
  });
  await act(async () => {
    r.root.findByType('form').props.onSubmit({ preventDefault() {} });
  });

  assert.ok(submitted);
  assert.equal((submitted as { isDemo: boolean }).isDemo, false);
  assert.equal((submitted as { siteName: string | null }).siteName, '실제 관리 사업지 A');

  // A real project starts with no workspace metrics until its bound request succeeds.
  const routeId = startAxReview(realSites[0], '검토해 줘', 'mgmt-real-1:1', async () => { throw Error('no server'); });
  assert.notEqual(routeId, 'demo');
  const resolved = resolveAxReviewRoute(routeId);
  assert.equal(resolved?.kind, 'live');
  assert.equal(resolved?.workspace, null);

  // Unknown route IDs do not silently create demo sessions
  assert.equal(resolveAxReviewRoute('unknown-site-123'), undefined);

  await act(async () => {
    r.unmount();
  });
});

test('explicit demo actions drive deterministic states and free-form follow-ups never fabricate analysis', () => {
  const initial = createDemoReviewState('시연 요청');
  assert.equal(initial.workspace?.alternativeActive, false);
  assert.equal(initial.workspace?.comparables.length, 3);

  const ev = applyDemoAction(initial, 'evidence_refinement');
  assert.equal(ev.targetArtifact, 'comparables');
  assert.equal(ev.nextState.workspace?.evidenceRefined, true);
  assert.equal(ev.nextState.workspace?.comparables.length, 5);

  const alt = applyDemoAction(ev.nextState, 'alternative');
  assert.equal(alt.targetArtifact, 'comparison');
  assert.equal(alt.nextState.workspace?.alternativeActive, true);
  assert.match(alt.nextState.workspace?.baselineStatusLabel ?? '', /원본 기준안 유지/);

  const extra = applyDemoAction(alt.nextState, 'extra_investigation');
  assert.equal(extra.targetArtifact, 'cashflow');
  assert.equal(extra.nextState.workspace?.extraInvestigationAdded, true);

  const freeForm = appendDemoFollowUp(extra.nextState, '공사비 300억 올리고 IRR 계산해 줘');
  assert.match(freeForm.turns.at(-1)?.text ?? '', /실제 분석을 실행하지 않습니다/);
  assert.equal(freeForm.workspace?.comparables.length, 5);
});
