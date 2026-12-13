import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create, type ReactTestInstance, type ReactTestRenderer } from 'react-test-renderer';
import { axReviewIdFromHash, pageFromHash } from '../src/shared/design/management-model';
import { applyFollowUpTurn, createInitialSession, DEMO_SITES } from '../src/features/ax-review/demo-fixtures';
import { NlHomeComposer } from '../src/features/deal-pipeline/NlHomeComposer';

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

const text = (node: ReactTestInstance | string): string =>
  typeof node === 'string' ? node : node.children.map(text).join('');

test('ax review hash routing resolves #/ax/review and #/ax/review/:id safely', () => {
  assert.equal(pageFromHash('#/ax/review'), 'ax-review');
  assert.equal(pageFromHash('#/ax/review/gocheok4-1'), 'ax-review');
  assert.equal(axReviewIdFromHash('#/ax/review/gocheok4-1'), 'gocheok4-1');
  assert.equal(axReviewIdFromHash('#/ax/review'), null);
  assert.equal(pageFromHash('#/ax/review/bad/extra'), null);
  assert.equal(axReviewIdFromHash('#/ax/review/bad/extra'), null);
});

test('NL Home composer populates suggested requests and submits with site-only selection', async () => {
  let submitted: { siteName: string | null; prompt: string } | null = null;
  let r!: ReactTestRenderer;
  await act(async () => {
    r = create(
      <NlHomeComposer
        onStartReview={(site, prompt) => {
          submitted = { siteName: site?.name ?? null, prompt };
        }}
      />,
    );
  });

  const allButtons = () => r.root.findAll(n => n.type === 'button');
  const suggestion = allButtons().find(b => text(b).includes('수주 사전검토'))!;
  await act(async () => {
    suggestion.props.onClick();
  });

  const textarea = r.root.findByType('textarea');
  assert.match(textarea.props.value, /사전검토/);

  await act(async () => {
    r.root.findByType('form').props.onSubmit({ preventDefault() {} });
  });
  assert.ok(submitted);
  assert.match((submitted as { prompt: string }).prompt, /사전검토/);

  // Test site-only start without prompt text
  await act(async () => {
    textarea.props.onChange({ target: { value: '' } });
    allButtons().find(b => text(b).includes('+ 사업지 선택'))!.props.onClick();
  });
  const siteBtn = allButtons().find(b => text(b).includes('송월아파트'))!;
  await act(async () => {
    siteBtn.props.onClick();
  });
  await act(async () => {
    r.root.findByType('form').props.onSubmit({ preventDefault() {} });
  });
  assert.equal((submitted as { siteName: string | null }).siteName, '송월아파트');
  await act(async () => {
    r.unmount();
  });
});

test('AX conversation fixture supports condition change, evidence refinement, new investigation, and unsupported boundaries', () => {
  const initial = createInitialSession('gocheok4-1', DEMO_SITES[0], '고척4구역 수주 사전검토해 줘.');
  assert.equal(initial.workspace.alternativeActive, false);
  assert.equal(initial.workspace.comparables.length, 3);

  // 1. Condition change preserves baseline and activates Alternative A
  const cond = applyFollowUpTurn(initial, '공사비를 200억 높인 대안 A를 비교해 줘.');
  assert.equal(cond.nextSession.workspace.alternativeActive, true);
  assert.equal(cond.targetArtifact, 'comparison');
  assert.match(cond.nextSession.workspace.baselineStatusLabel, /원본 기준안 유지/);

  // 2. Evidence refinement extends comparables without dropping alternative
  const ev = applyFollowUpTurn(cond.nextSession, '유사 도급 사례 계약 근거를 보완해 줘.');
  assert.equal(ev.nextSession.workspace.evidenceRefined, true);
  assert.equal(ev.nextSession.workspace.comparables.length, 5);
  assert.equal(ev.nextSession.workspace.alternativeActive, true);
  assert.equal(ev.targetArtifact, 'comparables');

  // 3. New investigation appends extra investigation while preserving prior state
  const inv = applyFollowUpTurn(ev.nextSession, '분양 지연 리스크를 추가로 조사해 줘.');
  assert.equal(inv.nextSession.workspace.extraInvestigations.length, 1);
  assert.equal(inv.targetArtifact, 'cashflow');

  // 4. Unsupported request explicitly states boundary
  const unsup = applyFollowUpTurn(inv.nextSession, 'IRR과 DSCR 계산해 줘.');
  const lastTurn = unsup.nextSession.turns.at(-1)!;
  assert.match(lastTurn.text, /IRR·DSCR/);
  assert.equal(unsup.targetArtifact, undefined);
});
