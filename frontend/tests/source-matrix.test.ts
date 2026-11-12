import test from 'node:test';
import assert from 'node:assert/strict';
import type { SiteSource } from '../src/contracts';
import { matrixCandidates, matrixSelection, matrixQuantitativeCell } from '../src/source-matrix';

function source(): SiteSource {
  return { contract_version: 'b1-data-v1', source: 'sites', source_version: 'fixture',
    snapshot_id: 'a'.repeat(64), mode: 'mock', state: 'ready', freshness: { retrieval: 'current', reference: 'unknown' },
    records: ['a','b','c','d'].map(site_id => ({ site_id, version: '1', fields: {
      site_name: { value: site_id, evidence: { status: 'assumed' } },
      legal_site_area_m2: { value: site_id === 'a' ? 0 : 987654321, evidence: {
        status: 'observed', unit: 'm2', source_url: 'https://example.invalid/RESTRICTED', spatial_scope: 'unverified' } },
    } })),
  };
}

test('2–3 unique current IDs only, preserving explicit order and unknown candidates', () => {
  const s = source();
  assert.deepEqual(matrixSelection(s, ['c','a']).map(row => row.site_id), ['c','a']);
  assert.equal(matrixSelection(s, ['a','b','c']).length, 3);
  for (const ids of [[], ['a'], ['a','a'], ['a','missing'], ['a','b','c','d']]) assert.deepEqual(matrixSelection(s, ids), []);
  s.records!.push(structuredClone(s.records![0]));
  assert.deepEqual(matrixCandidates(s).map(row => row.site_id), ['b','c','d']);
  assert.deepEqual(matrixSelection(s, ['a','b']), []);
});

test('unavailable/empty/stale source clears candidates; quant rights are never inferred from observation/zero', () => {
  const s = source();
  for (const state of ['empty','source_failure','stale','version_changed','auth_error','unsupported'] as const) {
    assert.deepEqual(matrixCandidates({ ...s, state }), []);
    assert.equal(matrixQuantitativeCell({ ...s, state }, 'a').value, null);
  }
  for (const id of ['a','b','c']) {
    const cell = matrixQuantitativeCell(s, id);
    assert.equal(cell.value, null);
    assert.equal(cell.sourceUrl, null);
    assert.match(cell.reason, /권리/);
    assert.doesNotMatch(JSON.stringify(cell), /987654321|RESTRICTED|https:/);
  }
});
