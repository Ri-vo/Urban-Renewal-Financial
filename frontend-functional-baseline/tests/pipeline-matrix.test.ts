import test from 'node:test';
import assert from 'node:assert/strict';
import type { SiteSource } from '../src/contracts';
import type { DealCase } from '../src/features/deal-pipeline/pipeline';
import { reviewState } from '../src/state';
import { resolveDealSource } from '../src/features/deal-pipeline/pipeline-matrix';

const deal: DealCase = { local_deal_id: '00000000-0000-4000-8000-000000000001', display_name: '제안',
  entry_origin: 'atlas', provenance: 'not a join', official_id_hint: 'never-bind-by-hint',
  lifecycle: 'active', created_at: '2026-11-12', identity: null, identityReason: 'unknown' };
const snapshot = 'a'.repeat(64);
function fixture() {
  const request = { contract_version: 'test', model_version: 'test',
    plan: { site_id: 'a', plan_id: 'p', version: 1, source_version: 'assumed-plan@source-1' },
    scenario: { site_id: 'a', plan_id: 'p', scenario_id: 's', version: 1, plan_version: 1 }, budget: {}, finance: {} };
  const raw = reviewState.saveInputs({ case: 'synthetic', restoreA: request, restoreB: request, decision: 'hold', note: 'PRIVATE_NOTE',
    sourceSnapshot: snapshot, sourceSelection: { source_case: 'mock', source_snapshot: snapshot,
      site_id: 'a', use_fallback: false, confirm_assumptions: true } });
  const response: SiteSource & { fallback?: SiteSource | null } = { contract_version: 'b1-data-v1', source: 'sites',
    source_version: 'source-1', snapshot_id: snapshot, mode: 'mock', state: 'ready',
    freshness: { retrieval: 'current', reference: 'unknown' }, records: [{ site_id: 'a', version: 'site-1', fields: {
      area: { value: 987654321, evidence: { status: 'observed', source_url: 'https://example.invalid/RESTRICTED' } },
    } }] };
  return { raw, response };
}

test('reads only explicit exact Case source; metadata resolution never copies notes, values or links', async () => {
  const { raw, response } = fixture();
  const result = await resolveDealSource(deal, raw, async () => ({ response }));
  assert.equal(result.state, 'available');
  assert.doesNotMatch(JSON.stringify(result), /PRIVATE_NOTE|987654321|RESTRICTED|https:|result|closing_cash/);
  let reads = 0;
  for (const draft of [null, '{}', '{bad']) {
    assert.equal((await resolveDealSource(deal, draft, async () => { reads++; return { response }; })).state, 'unbound');
  }
  assert.equal(reads, 0);
  const mixed = JSON.parse(raw); mixed.alternative.scenario.site_id = 'foreign';
  assert.equal((await resolveDealSource(deal, JSON.stringify(mixed), async () => ({ response }))).state, 'unavailable');
});

test('changed snapshot/version, duplicate Site and unavailable source cannot resolve; explicit fallback keeps original error', async () => {
  const { raw, response } = fixture();
  for (const changed of [
    { ...response, snapshot_id: 'b'.repeat(64) }, { ...response, source_version: 'changed' },
    { ...response, state: 'stale' as const }, { ...response, records: [response.records![0], response.records![0]] },
  ]) assert.equal((await resolveDealSource(deal, raw, async () => ({ response: changed }))).state, 'unavailable');
  const fallbackRaw = JSON.stringify({ ...JSON.parse(raw), sourceSelection: { ...JSON.parse(raw).sourceSelection, use_fallback: true } });
  const result = await resolveDealSource(deal, fallbackRaw, async () => ({ response: { ...response, state: 'timeout', records: null, fallback: response } }));
  assert.equal(result.state, 'available');
  if (result.state === 'available') assert.equal(result.originalState, 'timeout');
});

test('rechecking a saved identity requires current evidence for the selected row and snapshot', async () => {
  const { raw, response } = fixture();
  const siteVersion = 'c'.repeat(64);
  const refs = ['https://example.invalid/official-notice'];
  const saved: DealCase = { ...deal, identity: { officialId: 'official-a', jurisdiction: 'city',
    businessScope: 'project', edition: 'edition-1', sourceMode: 'recorded', sourceState: 'ready',
    sourceVersion: response.source_version, siteVersion, sourceSnapshot: snapshot, selectedSiteId: 'a', evidenceRefs: refs } };
  const originalRow = response.records![0];
  const evidence = { official_site_id: 'official-a', jurisdiction: 'city', business_scope: 'project',
    administrative_edition: 'edition-1', site_id: 'a', site_version: siteVersion,
    source_version: response.source_version, source_snapshot: snapshot, source_refs: refs };
  const current: SiteSource = { ...response, mode: 'recorded', freshness: { retrieval: 'current', reference: 'current' },
    records: [{ ...originalRow, version: siteVersion, verified_site_identity: evidence }] };
  const bound = JSON.parse(raw);
  bound.sourceSelection.source_case = 'recorded';
  const read = (next: SiteSource) => resolveDealSource(saved, JSON.stringify(bound), async () => ({ response: next }));

  const match = await read(current);
  assert.equal(match.state, 'available');
  assert.equal(match.identityIssue, undefined);
  const stale = await read({ ...current, freshness: { retrieval: 'stale', reference: 'current' } });
  assert.equal(stale.state, 'unavailable');
  assert.match(stale.reason, /원천 최신성/);
  const replaced = await read({ ...current, snapshot_id: 'b'.repeat(64), records: [{ ...originalRow, version: siteVersion }] });
  assert.equal(replaced.state, 'unavailable');
  assert.match(replaced.reason, /snapshot/);
  for (const verified_site_identity of [undefined, { ...evidence, administrative_edition: 'edition-2' }]) {
    const result = await read({ ...current, records: [{ ...originalRow, version: siteVersion, verified_site_identity }] });
    assert.equal(result.state, 'available');
    assert.match(result.identityIssue ?? '', /인가판본 근거를 다시 확인/);
  }
});
