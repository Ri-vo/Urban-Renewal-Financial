import type { ReviewRequest, Session } from '../../contracts';
import { asRecord, sameJson } from '../project-management/finance-boundary';
import { priceAdoptionFor } from './price-adoption';

/**
 * 복원 때 서버가 일시 장애로 확인하지 못한 근거(#317 후속).
 * 서버 사유 코드: PF 근거 저장소 조회 불가(services/x1_consumer/pipeline.py InventoryUnavailable),
 * 시장 스냅샷 조회 불가(services/market_intelligence/adoption.py verify_applied). 그 밖의 사유는 강등본을 그대로 저장한다.
 */
export const TRANSIENT_RESTORE_REASONS: ReadonlySet<string> = new Set(['pf_evidence_database_unavailable', 'market_snapshot_unavailable']);

type PfTarget = 'opening_debt' | 'loan_limit' | 'interest_rate' | 'maturity';
/** 복원 때 일시 장애로 미확인이 된 근거. 탭 저장본에 원래 근거를 남기는 데만 쓴다(화면·계산·서버 명령에는 쓰지 않는다). */
export type RestoreCarry = { sessionId: string; original: ReviewRequest; demoted: ReviewRequest; pf: PfTarget[]; rows: string[] };

export function restoreCarry(original: ReviewRequest, reply: Session): RestoreCarry | null {
  const transient = (reply.view.restore_verification?.items ?? [])
    .filter(item => item.state === 'unverified' && item.reason !== null && TRANSIENT_RESTORE_REASONS.has(item.reason));
  const pf = transient.flatMap(item => item.kind === 'pf' && item.target !== 'price_row' ? [item.target] : []);
  const rows = transient.flatMap(item => item.kind === 'market_price' && item.row_id !== null ? [item.row_id] : []);
  if (!pf.length && !rows.length) return null;
  return { sessionId: reply.session_id, original: structuredClone(original), demoted: structuredClone(reply.view.request), pf, rows };
}

const same = (a: unknown, b: unknown) => a === undefined || b === undefined ? a === b : sameJson(a, b);
const loan = (request: ReviewRequest) => asRecord(asRecord(request.finance)?.loan);
const slot = (request: ReviewRequest, target: Exclude<PfTarget, 'maturity'>) => target === 'opening_debt'
  ? asRecord(request.finance)?.opening_debt : loan(request)?.[target === 'loan_limit' ? 'limit' : 'annual_rate_bps'];
const priceRow = (request: ReviewRequest, rowId: string) => (Array.isArray(request.scenario.price_rows) ? request.scenario.price_rows : [])
  .find(row => asRecord(row)?.row_id === rowId) as Record<string, unknown> | undefined;
const generalSale = (request: ReviewRequest) => asRecord(asRecord(asRecord(request.budget)?.base_evidence)?.general_sale);
/** 서버 session.py restore의 강등 규칙: 살아남은 시장 가정 채택이 없으면 일반분양 라벨을 이 값으로 바꾼다. */
const MARKET_ASSUMPTION = 'user_assumption_with_market_observation';
const MARKET_LABEL = 'user-market-assumption';
const DEMOTED_LABEL = { source_ref: 'user-input-general-sale', note: '사용자가 일반분양 가정을 수정했습니다.' };
const products = (request: ReviewRequest, typeId: unknown) => (Array.isArray(request.plan.products) ? request.plan.products : [])
  .filter(item => asRecord(item)?.type_id === typeId);

/**
 * 탭 저장본에 쓸 입력. 화면·계산은 언제나 session.view.request(강등본)를 쓴다.
 * 복원한 그 세션에서 일시 장애로 강등된 대상이 복원 직후 그대로일 때만 원래 근거를 붙인다.
 * 사용자가 그 값·행·주택형을 고치거나 다시 채택했으면 붙이지 않는다. 다시 복원하면 서버가 다시 확인한다.
 */
export function persistedRestoreRequest(session: Session, carry?: RestoreCarry | null): ReviewRequest {
  const current = session.view.request;
  if (!carry || carry.sessionId !== session.session_id) return current;
  const next = structuredClone(current) as ReviewRequest & Record<string, unknown>;
  let grafted = false;
  for (const target of carry.pf) {
    if (target === 'maturity') {
      const original = asRecord(carry.original.pf_maturity_adoption);
      if (original && current.pf_maturity_adoption === undefined && same(loan(current)?.maturity, loan(carry.demoted)?.maturity) &&
          same(loan(current)?.maturity, loan(carry.original)?.maturity)) {
        next.pf_maturity_adoption = structuredClone(original);
        grafted = true;
      }
      continue;
    }
    const original = asRecord(slot(carry.original, target));
    const holder = target === 'opening_debt' ? asRecord(next.finance) : loan(next);
    if (!original || !holder || !same(slot(current, target), slot(carry.demoted, target))) continue;
    holder[target === 'opening_debt' ? 'opening_debt' : target === 'loan_limit' ? 'limit' : 'annual_rate_bps'] = structuredClone(original);
    grafted = true;
  }
  let marketAssumption = false;
  for (const rowId of carry.rows) {
    const record = asRecord(priceAdoptionFor(carry.original, rowId));
    const row = priceRow(current, rowId);
    // 서버 _surviving_price_adoptions와 같은 조건: scenario_id·그 행·그 행 주택형의 product가 복원 직후와 같아야 한다.
    if (!record || !row || priceAdoptionFor(current, rowId) !== undefined ||
        current.scenario.scenario_id !== carry.demoted.scenario.scenario_id || !same(row, priceRow(carry.demoted, rowId)) ||
        !same(products(current, row.type_id), products(carry.demoted, row.type_id))) continue;
    const latest = asRecord(next.p32_price_adoption);
    const byRow = asRecord(next.p32_price_adoptions) ??
      (latest && typeof latest.row_id === 'string' ? { [latest.row_id]: latest } : {});
    next.p32_price_adoptions = { ...byRow, [rowId]: structuredClone(record) };
    marketAssumption ||= record.method === MARKET_ASSUMPTION;
    if (next.p32_price_adoption === undefined && asRecord(carry.original.p32_price_adoption)?.row_id === rowId) {
      next.p32_price_adoption = structuredClone(carry.original.p32_price_adoption);
    }
    grafted = true;
  }
  // 시장 가정 행을 다시 붙였고, 일반분양 라벨이 서버 강등이 바꾼 그대로(source_ref·note만 바뀜)이며
  // 사용자가 그 뒤 일반분양을 고치지 않았을 때만 원래 라벨을 되돌린다. 재복원 때 서버가 다시 판정한다.
  const originalSale = generalSale(carry.original);
  const demotedSale = generalSale(carry.demoted);
  const nextBase = asRecord(asRecord(next.budget)?.base_evidence);
  if (marketAssumption && originalSale?.source_ref === MARKET_LABEL && demotedSale && nextBase &&
      sameJson(demotedSale, { ...originalSale, ...DEMOTED_LABEL }) && same(generalSale(current), demotedSale)) {
    nextBase.general_sale = structuredClone(originalSale);
  }
  return grafted ? next : current;
}
