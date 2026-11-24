import test from 'node:test';
import assert from 'node:assert/strict';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createApiClient } from '../src/api';
import { SiteSourceMatrixTable } from '../src/features/site-selection/SiteSourceMatrix';
import type { SiteSource } from '../src/contracts';
import { matrixCandidates, matrixSelection, matrixQuantitativeCell } from '../src/features/site-selection/source-matrix';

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

test('synthetic B1 response renders current facts in the selected candidate columns', async () => {
  const observation = (value: unknown) => ({ value, evidence: { status: 'assumed' } });
  const response: SiteSource = { ...source(), source_version: 'synthetic-b1-matrix', records: [
    { site_id: 'a', version: '1', fields: {
      site_name: observation('합성 A'), district: observation('관할 A'),
      project_type: observation('유형 A'), stage: observation('  '),
    } },
    { site_id: 'b', version: '1', fields: {
      site_name: observation('합성 B'), project_type: observation(null), stage: observation(42),
    } },
    { site_id: 'c', version: '1', fields: {
      site_name: observation('합성 C'), district: observation('관할 C'),
      project_type: observation('유형 C'), stage: observation('단계 C'),
    } },
  ] };
  const payload = {
    contract_version: 'review-source-1', fixture_case: 'mock', simulated: true,
    response, financial_mapping_verified: false,
    view: {
      contract_version: 'x1-session-candidate-1',
      mode: response.mode, state: response.state, freshness: response.freshness,
      snapshot_id: response.snapshot_id, source_version: response.source_version, sites: response.records,
      fallback: null, can_select: true, screening_state: 'needs_data', legal_status: 'needs_expert',
    },
  };
  const api = createApiClient({ fetch: async path => {
    assert.equal(path, '/api/review/source?case=mock');
    return Response.json(payload);
  } });
  const { response: currentSource } = await api.source('mock');
  const render = (ids: string[]) => renderToStaticMarkup(createElement(SiteSourceMatrixTable, {
    source: currentSource, rows: matrixSelection(currentSource, ids), busy: false,
    inspectableIds: new Set(['a', 'c']), onInspect: () => {},
  }));
  const two = render(['c', 'a']);
  assert.match(two, /<th scope="col">합성 C<\/th><th scope="col">합성 A<\/th><\/tr>/);
  assert.match(two, /<th scope="row">관할<\/th><td>관할 C<\/td><td>관할 A<\/td><\/tr>/);
  assert.match(two, /<th scope="row">사업유형<\/th><td>유형 C<\/td><td>유형 A<\/td><\/tr>/);
  assert.match(two, /<th scope="row">추진단계<\/th><td>단계 C<\/td><td>미확인<\/td><\/tr>/);

  const three = render(['c', 'a', 'b']);
  assert.match(three, /<th scope="col">합성 C<\/th><th scope="col">합성 A<\/th><th scope="col">합성 B<\/th><\/tr>/);
  assert.match(three, /<th scope="row">관할<\/th><td>관할 C<\/td><td>관할 A<\/td><td>미확인<\/td><\/tr>/);
  assert.match(three, /<th scope="row">사업유형<\/th><td>유형 C<\/td><td>유형 A<\/td><td>미확인<\/td><\/tr>/);
  assert.match(three, /<th scope="row">추진단계<\/th><td>단계 C<\/td><td>미확인<\/td><td>미확인<\/td><\/tr>/);
  assert.match(three, /<button type="button" disabled="">합성 B Inspector 선택<\/button>/);
  assert.match(three, /<button type="button">합성 C Inspector 선택<\/button>/);
  assert.equal(three.match(/<strong>비교불가<\/strong>/g)?.length, 3);
});
