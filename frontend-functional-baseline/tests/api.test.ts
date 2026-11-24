import assert from 'node:assert/strict';
import test from 'node:test';
import { createApiClient, LatestRequest } from '../src/api';

const health = { status: 'ok', mode: 'offline_examples', production: false };

test('successful HTTP response is parsed and checked', async () => {
  const api = createApiClient({ fetch: async (path, options) => {
    assert.equal(path, '/health');
    assert.equal(options?.cache, 'no-store');
    return Response.json(health);
  } });
  assert.deepEqual(await api.health(), health);
});

test('HTTP, network, and invalid payload errors stay distinct', async () => {
  const conflict = createApiClient({ fetch: async () => Response.json({ error: 'revision_conflict' }, { status: 409 }) });
  await assert.rejects(conflict.health(), { kind: 'http', status: 409, code: 'revision_conflict' });
  const proxyError = createApiClient({ fetch: async () => new Response('unavailable', { status: 502 }) });
  await assert.rejects(proxyError.health(), { kind: 'http', status: 502 });
  const offline = createApiClient({ fetch: async () => { throw new TypeError('offline'); } });
  await assert.rejects(offline.health(), { kind: 'network' });
  const invalid = createApiClient({ fetch: async () => Response.json({ ...health, production: null }) });
  await assert.rejects(invalid.health(), { kind: 'invalid_response' });
});

test('deadline covers a delayed body and differs from cancellation', async () => {
  const api = createApiClient({ timeoutMs: 10, fetch: async (_path, options) => new Response(new ReadableStream({
    start(controller) {
      options?.signal?.addEventListener('abort', () => controller.error(Error('aborted')));
    },
  })) });
  await assert.rejects(api.health(), { kind: 'timeout' });
  await assert.rejects(api.health(AbortSignal.abort()), { kind: 'cancelled' });
});

test('only the latest request can publish, even when cancellation is ignored', async () => {
  const scope = new LatestRequest();
  const published: unknown[] = [];
  let finishOld!: (value: string) => void;
  const old = scope.run(() => new Promise<string>(resolve => { finishOld = resolve; }), x => published.push(x));
  await scope.run(async () => 'current', x => published.push(x));
  finishOld('stale');
  await old;
  const invalidated = scope.run(async () => { throw new Error('stale error'); }, x => published.push(x));
  scope.invalidate();
  await invalidated;
  assert.deepEqual(published, [{ value: 'current' }]);
});
