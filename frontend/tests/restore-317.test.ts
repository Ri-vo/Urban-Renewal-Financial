import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createApiClient } from '../src/api';
import { sessionSchema, type RestoreVerification } from '../src/contracts';
import { RestoreVerificationNotice, restoreMessage } from '../src/features/finance/RestoreVerification';
import { reviewState } from '../src/state';

function session() {
  const program = 'import json\nfrom services.x1_consumer.factory import build_pipeline\nfrom services.x1_consumer.api import decimal_json\np=build_pipeline(calculate=False)\n' +
    "print(json.dumps(dict(session_id='test',event_version=0,view=p.view()),default=decimal_json))";
  return sessionSchema.parse(JSON.parse(execFileSync('python', ['-B', '-c', program], { cwd: '..', encoding: 'utf8' })));
}

const current = session();
const request = current.view.request;
const raw = reviewState.saveInputs({ case: 'synthetic', restoreA: request, restoreB: request, decision: 'hold', note: 'n' });

test('#303 보관 검토 읽기: 없음·정상·이전 무판본·판본 불일치·손상을 구분한다', () => {
  assert.deepEqual(reviewState.readInputs(null), { state: 'none' });
  assert.equal(JSON.parse(raw).version, 'review-ui-1');
  assert.equal(reviewState.readInputs(raw).state, 'ok');
  const legacy = JSON.parse(raw); delete legacy.version;
  assert.equal(reviewState.readInputs(JSON.stringify(legacy)).state, 'ok');
  const ok = reviewState.readInputs(raw) as { inputs: unknown };
  // 다른 판본: 입력 형식이 맞으면 복원 가능한 상태로, 맞지 않으면 손상과 구분되는 판본 불일치로 읽는다.
  const foreign = JSON.stringify({ ...JSON.parse(raw), version: 'review-ui-2' });
  assert.deepEqual(reviewState.readInputs(foreign), { state: 'version_mismatch', version: 'review-ui-2', inputs: ok.inputs });
  assert.deepEqual(reviewState.readInputs(JSON.stringify({ ...JSON.parse(raw), version: 2 })),
    { state: 'version_mismatch', version: '2', inputs: ok.inputs });
  assert.deepEqual(reviewState.readInputs(JSON.stringify({ version: 'review-ui-2', case: 'synthetic' })),
    { state: 'version_mismatch', version: 'review-ui-2' });
  assert.deepEqual(reviewState.readInputs('{"version":"review-ui-1"'), { state: 'corrupt' });
  assert.deepEqual(reviewState.readInputs(JSON.stringify({ version: 'review-ui-1', case: 'synthetic' })), { state: 'corrupt' });
  assert.deepEqual(reviewState.readInputs(JSON.stringify({ case: 'synthetic' })), { state: 'corrupt' });
  // 기존 호출자 호환(c55a8ca): 입력 형식이 맞으면 판본과 관계없이 복원, 형식이 틀리면 null.
  assert.deepEqual(reviewState.restoreInputs(raw), ok.inputs);
  assert.deepEqual(reviewState.restoreInputs(foreign), ok.inputs);
  assert.equal(reviewState.restoreInputs(JSON.stringify({ version: 'review-ui-2', case: 'synthetic' })), null);
});

const verification: RestoreVerification = { revision: 3, items: [
  { kind: 'pf', target: 'interest_rate', row_id: null, state: 'verified', reason: null },
  { kind: 'market_price', target: 'price_row', row_id: 'S60', state: 'unverified', reason: 'market_approval_changed' },
] };

test('#317 복원 안내는 미확인 근거를 메시지와 목록으로 보여 준다', () => {
  assert.equal(restoreMessage(undefined), '입력·메모 복원 완료 · 현재 입력으로 다시 계산하세요.');
  assert.match(restoreMessage(verification), /2건 중 1건은 다시 확인하지 못해 값만 미확인 가정/);
  assert.match(restoreMessage({ revision: 3, items: [verification.items[0]] }), /근거 1건을 다시 확인했습니다/);
  const html = renderToStaticMarkup(createElement(RestoreVerificationNotice, { verification }));
  assert.match(html, /미확인 1건 \/ 전체 2건/);
  assert.match(html, /PF 금리 · 확인 · 다시 확인함/);
  assert.match(html, /분양가 행 S60 · 미확인 · 승인 가격·표본이 바뀌었습니다/);
  assert.equal(renderToStaticMarkup(createElement(RestoreVerificationNotice, { verification: undefined })), '');
});

test('#317 restore 명령은 edit처럼 revision을 하나 올린 응답만 받는다', async () => {
  const reply = structuredClone(current);
  reply.event_version += 1;
  reply.view.revision += 1;
  reply.view.restore_verification = verification;
  let body: Record<string, unknown> = {};
  const api = (value: unknown) => createApiClient({ fetch: async (_path, options) => {
    body = JSON.parse(String(options?.body));
    return Response.json({ ...(value as object), operation_id: body.operation_id });
  } });
  const restored = await api(reply).command(current, { operation: 'restore', request });
  assert.equal(body.operation, 'restore');
  assert.deepEqual(restored.view.restore_verification, verification);
  const unchanged = { ...structuredClone(current), event_version: current.event_version + 1 };
  await assert.rejects(api(unchanged).command(current, { operation: 'restore', request }), { kind: 'binding_mismatch' });
});
