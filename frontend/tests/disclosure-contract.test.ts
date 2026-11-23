import assert from 'node:assert/strict';
import test from 'node:test';
import { createDisclosureState, disclosureReplySchema } from '../src/disclosure-contract';

const selection = { corp_code: '00000001', start: '20250101', end: '20250131' };
const unavailable = { contract_version: 'd11-disclosure-2' as const, ...selection,
  state: 'unavailable' as const, evidence: [], truncated: false, comparison: null,
  comparison_reason: 'site_scope_vat_and_contract_binding_unverified' };

test('late results are ignored after selection changes', async () => {
  let resolve!: (value: typeof unavailable) => void;
  const first = new Promise<typeof unavailable>(r => { resolve = r; });
  let count = 0;
  const states: string[] = [];
  const state = createDisclosureState(s => states.push(s.state), {
    contractDisclosures: async () => ++count === 1 ? first : unavailable,
  });
  const pending = state.select(selection);
  await state.select({ ...selection, corp_code: '00000002' });
  resolve(unavailable);
  await pending;
  assert.deepEqual(states, ['loading', 'loading', 'unavailable']);
});

test('response parsing rejects fabricated comparison', () => {
  assert.equal(disclosureReplySchema.safeParse(unavailable).success, true);
  assert.equal(disclosureReplySchema.safeParse({ ...unavailable, comparison: 5 }).success, false);
});

const record = {
  source: 'opendart' as const, corp_code: selection.corp_code, company: '가상건설',
  receipt_no: '20250101000001', title: '단일판매ㆍ공급계약체결', disclosure_date: '20250101',
  classification: 'initial' as const, project_name: '가상 재개발', contracting_party: '가상조합',
  contract_date: '2025-01-01', disclosed_amount_krw: '1234000', total_amount_krw: null,
  attributable_amount_krw: null, participation_ratio: null, vat_basis: 'excluded' as const, contract_scope: null,
  amendment_original_date: null, amendment_receipt_no: null, document_status: 'disclosure_available' as const,
  public_disclosure_url: 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20250101000001',
  signed_contract_status: 'missing_evidence' as const, retrieved_at: '2025-01-01T00:00:00Z',
  parser_version: 'd11-disclosure-2', source_sha256: 'a'.repeat(64), unavailable_reasons: ['signed_contract_missing'],
  amount_access: 'public' as const, document_access: 'public_disclosure' as const,
};
test('only receipt-bound official disclosure URLs and public amount parse', () => {
  const reply = { ...unavailable, state: 'success', evidence: [record] };
  assert.equal(disclosureReplySchema.safeParse(reply).success, true);
  assert.equal(disclosureReplySchema.safeParse({ ...reply, evidence: [{ ...record,
    public_disclosure_url: 'https://evil.example/?rcpNo=20250101000001' }] }).success, false);
  assert.equal(disclosureReplySchema.safeParse({ ...reply, evidence: [{ ...record,
    public_disclosure_url: 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20250101000002' }] }).success, false);
  assert.equal(disclosureReplySchema.safeParse({ ...reply, evidence: [{ ...record,
    signed_contract_url: 'https://example.invalid/private' }] }).success, false);
});
