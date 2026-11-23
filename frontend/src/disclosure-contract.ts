import { z } from 'zod';
import { ApiError, LatestRequest, createApiClient } from './api';

const receipt = z.string().regex(/^[0-9]{14}$/);
const amount = z.string().regex(/^[0-9]+$/);
const disclosure = z.object({
  source: z.literal('opendart'), corp_code: z.string(), company: z.string(), receipt_no: z.string(),
  title: z.string(), disclosure_date: z.string(), classification: z.enum(['initial', 'corrected', 'termination']),
  project_name: z.string(), contracting_party: z.string().nullable(), contract_date: z.string().nullable(),
  disclosed_amount_krw: amount, total_amount_krw: z.null(), attributable_amount_krw: amount.nullable(),
  participation_ratio: z.string().regex(/^(?:0\.[0-9]*[1-9]|1)$/).nullable(),
  contractor_share_evidence: z.string().min(1).nullable(),
  vat_basis: z.enum(['included', 'excluded']).nullable(), contract_scope: z.null(),
  amendment_original_date: z.string().nullable(), amendment_receipt_no: receipt.nullable(),
  document_status: z.literal('disclosure_available'), public_disclosure_url: z.string(), signed_contract_status: z.literal('missing_evidence'),
  retrieved_at: z.string(), parser_version: z.string(), source_sha256: z.string(),
  unavailable_reasons: z.array(z.string()), amount_access: z.literal('public'),
  document_access: z.literal('public_disclosure'),
}).strict().refine(v => /^[0-9]{14}$/.test(v.receipt_no) &&
  v.public_disclosure_url === 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=' + v.receipt_no &&
  (v.attributable_amount_krw === null ? v.contractor_share_evidence === null && v.participation_ratio === null :
    v.attributable_amount_krw === v.disclosed_amount_krw && v.contractor_share_evidence !== null) &&
  (v.amendment_receipt_no === null || (v.classification === 'corrected' && v.amendment_original_date !== null &&
    v.amendment_receipt_no.startsWith(v.amendment_original_date.replaceAll('-', '')) &&
    v.amendment_receipt_no.slice(0, 8) < v.receipt_no.slice(0, 8))));
const unavailable = z.object({ receipt_no: z.string().nullable(), title: z.string().nullable(), state: z.string() }).strict();
export const disclosureReplySchema = z.object({
  contract_version: z.literal('d11-disclosure-3'), corp_code: z.string(), start: z.string(), end: z.string(), state: z.enum(['success', 'unavailable']),
  evidence: z.array(z.union([disclosure, unavailable])), truncated: z.boolean(),
  comparison: z.null(), comparison_reason: z.string(),
}).strict();
export type DisclosureReply = z.infer<typeof disclosureReplySchema>;
export type DisclosureRequest = { corp_code: string; start: string; end: string };
export type DisclosureState =
  | { state: 'loading'; selection: DisclosureRequest }
  | { state: 'success'; selection: DisclosureRequest; result: DisclosureReply }
  | { state: 'unavailable'; selection: DisclosureRequest; result: DisclosureReply }
  | { state: 'error'; selection: DisclosureRequest; error: ApiError | { kind: 'unexpected' } };

export function createDisclosureState(publish: (state: DisclosureState) => void,
  client: Pick<ReturnType<typeof createApiClient>, 'contractDisclosures'> = createApiClient()) {
  const latest = new LatestRequest();
  let generation = 0;
  return {
    select(selection: DisclosureRequest) {
      const current = ++generation;
      latest.invalidate();
      publish({ state: 'loading', selection });
      if (current !== generation) return Promise.resolve();
      return latest.run(signal => client.contractDisclosures(selection, signal), outcome => {
        if ('value' in outcome) publish({ state: outcome.value.state, selection, result: outcome.value });
        else publish({ state: 'error', selection, error: outcome.error instanceof ApiError
          ? outcome.error : { kind: 'unexpected' } });
      });
    },
    dispose() { generation++; latest.invalidate(); },
  };
}
