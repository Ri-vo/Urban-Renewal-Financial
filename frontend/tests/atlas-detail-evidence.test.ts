import assert from 'node:assert/strict';
import test from 'node:test';
import type { ProjectReview } from '../src/contracts';
import { atlasDocuments, atlasQuantities } from '../src/features/site-selection/atlas-detail-evidence';

const url = 'https://example.org/notice?year=2025&id=1';
const notice = {
  document_id: '고시 제1호', edition: '2025-original', reference_date: '2025-01-01',
  source_url: url, source_sha256: 'a'.repeat(64), authority: '구청', status: 'original_obtained' as const,
};
const base: ProjectReview = {
  catalog_id: 'catalog', key: 'test', official_project_id: null, identity_url: null,
  catalog_date: null, status: 'partial', spatial: [], finance: [],
};

test('Atlas counts only matching document identities once and retains distinct notices', () => {
  const result = atlasDocuments({ ...base, notices: [
    notice, { ...notice, source_url: 'https://example.org/notice?id=1&year=2025' },
    { ...notice, edition: '2025-corrected' },
    { ...notice, document_id: '고시 제2호' },
    { ...notice, source_sha256: 'b'.repeat(64) },
  ] });
  assert.equal(result.length, 4);
  assert.equal(result[0].url, url);
});

test('Atlas preserves attachment access and separates conflicting administrative projections', () => {
  const attachment = 'https://example.org/attachment';
  const projection = {
    document_id: notice.document_id, edition: 'review:administrative_context:packet', reference_date: notice.reference_date,
    publication_date: null, official_project_id: 'official', event_type: null, source_url: attachment,
    source_sha256: notice.source_sha256, status: 'observed_notice_reference', limitation: 'reference',
  };
  const [published, conflicting] = atlasDocuments({
    ...base, official_project_id: 'official', notices: [notice],
    external_evidence: { contracts: [], contract_state: 'missing', approval_state: 'available',
      approvals: [projection, { ...projection, source_sha256: 'b'.repeat(64) }] },
  });
  assert.deepEqual(published.links, [attachment]);
  assert.equal(conflicting.url, attachment);
  assert.equal(conflicting.hash, 'b'.repeat(64));
});

test('Atlas retains differing observation values and groups linked contract amounts by document', () => {
  const observation = {
    field: 'post_development_buildings', label: '총연면적', value: '120.25', unit: '㎡',
    document_id: notice.document_id, edition: notice.edition, reference_date: notice.reference_date,
    source_url: url, source_sha256: notice.source_sha256, scope: 'project', verification: 'reviewed' as const,
    kind: 'approved_plan' as const,
  };
  const project: ProjectReview = { ...base, observations: [
    observation, { ...observation, value: '130.25', scope: 'reference_parcel' },
    { ...observation, kind: 'derived', value: '999' },
    { ...observation, field: 'construction_cost_amendment', kind: 'contract_amendment', label: '기존 공사비', value: '150', unit: '원' },
    { ...observation, field: 'construction_cost_amendment', kind: 'contract_amendment', label: '변경 공사비', value: '160', unit: '원', vat_basis: 'excluded' },
  ] };
  assert.deepEqual(atlasQuantities(project, []).map(row => row.value), ['120.25','130.25']);
  const docs = atlasDocuments(project);
  assert.equal(docs.length, 1);
  assert.ok(docs[0].notes.includes('기존 공사비 150 원'));
  assert.ok(docs[0].notes.includes('변경 공사비 160 원'));
  assert.ok(docs[0].notes.includes('VAT 별도'));
});

test('Atlas uses public PF titles and leaves candidate status explicit', () => {
  const project: ProjectReview = { ...base, identification: { state: 'ready', catalog_edition: 'base', relationships: [{
    dataset: 'pf:dart', edition: 'current', record_id: 'internal-pf-record', status: 'candidate',
    observation: { report_name: '채무보증 결정', publication_date: '2025-02-03', source_url: url },
  }] } };
  const [doc] = atlasDocuments(project);
  assert.equal(doc.title, '채무보증 결정');
  assert.equal(doc.date, '2025-02-03');
  assert.ok(doc.notes.includes('연결 후보'));
});
