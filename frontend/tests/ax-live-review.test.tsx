import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import test from 'node:test';
import { renderToStaticMarkup } from 'react-dom/server';
import { AxReportChart } from '../src/features/ax-review/AxReportChart';
import { sessionSchema } from '../src/contracts';
import { axExecutionSchema } from '../src/features/ax-review/live-contract';

const program = `
import json
from services.x1_consumer.sessions import SessionStore
from tests.test_p33_product import fixture
store = SessionStore(fixture)
session = store.create('gocheok')
ref = store.reverse.baseline(session['session_id'])['baseline']
print(json.dumps(dict(session=session, baseline=ref), default=str))
`;
const raw = JSON.parse(execFileSync('python', ['-B', '-c', program], { cwd: '..', encoding: 'utf8' }));
const session = sessionSchema.parse(raw.session);
const hash = 'a'.repeat(64);
const context = 'b'.repeat(32);
const binding = {
  session_id: session.session_id, event_version: session.event_version,
  revision: session.view.revision, source_snapshot: session.view.snapshot_id,
};
const approval = { baseline: raw.baseline, operation_id: 'ax-test', candidate_hash: hash };
const candidate = { id: 'alternative_2', title: '대안', rows: [{ alternative: 123 }], approval };
const question = (query_id: string, status = 'needs_clarification') =>
  ({ query_id, query: query_id, status, clarification: '조건을 확인해 주세요' });
const result = (operation_id: string) => ({
  schema_version: 'ax-composite-1', operation_id, context_ref: context,
  status: 'partial', binding, review: null,
  results: [question('q1'), question('q2'), {
    query_id: 'q3', query: '경제조건', status: 'supported', result: { approval }, tables: [candidate],
  }],
});

test('AX parses a concrete P33 root and table approval, and rejects invalid operation references', () => {
  const reply = result('first');
  assert.deepEqual(axExecutionSchema.parse(reply).results[2].tables[0].approval, approval);
  assert.equal(axExecutionSchema.safeParse({
    ...reply, results: [{ ...reply.results[2], result: { approval: { ...approval, operation_id: '' } } }],
  }).success, false);
});

test('continuation preserves dismissal and applies the exact table candidate only after confirmation', async () => {
  const previousFetch = globalThis.fetch;
  let applyCalls = 0;
  let continuation = false;
  let serverSession = session;
  try {
    globalThis.fetch = async (path, options) => {
      if (String(path).endsWith('/reverse/apply')) {
        applyCalls += 1;
        assert.deepEqual(JSON.parse(String(options?.body)), { ...approval, confirmed: true });
        return Response.json({ ...session, session_id: 'c'.repeat(32) });
      }
      if (String(path).endsWith('/execute')) {
        const request = JSON.parse(String(options?.body));
        const reply = result(request.operation_id);
        if (request.answer_to) {
          assert.equal(request.answer_to, 'q2');
          assert.equal(request.context_ref, context);
          continuation = true;
          reply.results[1] = question('q2', 'supported');
        }
        return Response.json(reply);
      }
      return Response.json(serverSession);
    };
    const store = await import('../src/features/ax-review/ax-session-store');
    const { view } = session;
    const id = store.startAxReview({ id: 'controlled', name: '고척 검산', subtitle: '', isDemo: false }, '', 'controlled', async () => ({
      siteId: view.mapping.site_id, snapshot: view.snapshot_id, existing: session,
    }));
    await store.executeAxTurn(id, '질의');
    store.dismissAxQuestion(id, 'q1');
    await store.executeAxTurn(id, '답변', 'q2');
    assert.equal(continuation, true);
    assert.deepEqual(store.liveAxReview(id)?.dismissed, ['q1']);
    const task = store.liveAxReview(id)!.execution!.results[2];
    const table = task.tables[0];
    globalThis.window = { confirm: () => false } as Window & typeof globalThis;
    await store.applyAxAlternative(id, task, table);
    assert.equal(applyCalls, 0);
    globalThis.window.confirm = () => true;
    await store.applyAxAlternative(id, task, { ...table });
    assert.equal(applyCalls, 0);
    await store.applyAxAlternative(id, task, table);
    assert.equal(applyCalls, 1);
    assert.equal(store.liveAxReview(id)?.alternative?.session_id, 'c'.repeat(32));
    assert.equal(store.liveAxReview(id)?.session?.session_id, session.session_id);
    await store.executeAxTurn(id, '새 요청');
    assert.equal(store.liveAxReview(id)?.dismissed, undefined);

    const { openAxSession } = await import('../src/features/ax-review/live-session');
    const target = { siteId: view.mapping.site_id, snapshot: view.snapshot_id, existing: session };
    serverSession = { ...session, event_version: session.event_version + 1,
      view: { ...view, request_sequence: view.request_sequence + 1 } };
    assert.equal((await openAxSession(target, true)).event_version, serverSession.event_version);
    serverSession = { ...serverSession, view: { ...serverSession.view, request: {
      ...view.request, budget: { ...view.request.budget, scope_note: '변경된 비용 조건' },
    } } };
    await assert.rejects(openAxSession(target, true), { kind: 'binding_mismatch', status: 409 });
  } finally {
    globalThis.fetch = previousFetch;
    Reflect.deleteProperty(globalThis, 'window');
  }
});

test('the structured cash-deficit series plots calendar months and returned values', () => {
  const html = renderToStaticMarkup(<AxReportChart chart={{
    id: 'current_cash_deficit', title: '기준안 월별 자금부족액', table_id: 'current_economics',
    kind: 'line', x_unit: 'month', y_unit: 'KRW', points: [{ x: '2027-04', y: '123456789' }],
  }} />);
  assert.match(html, /산정 월/);
  assert.match(html, /2027-04 · 123456789 원/);
});
