import dataset from '../../../../services/review_ui/data/gocheok4_initial_sale_dataset.json';
import verification from '../../../../services/review_ui/data/r5/official_pdf_check.json';
import { z } from 'zod';
import type { ProjectReview, Session } from '../../contracts';

export type FinanceRow = ProjectReview['finance'][number];
export const financeStatus = { observed: '기록', derived: '산출', estimate: '계획 추계' };
const number = new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 2 });
export function financeValue(row: Pick<FinanceRow, 'value' | 'unit'>) {
  const numeric = typeof row.value === 'number' || /^-?\d+(?:\.\d+)?$/.test(row.value);
  if (!numeric) return { value: String(row.value).replace(/^(\d{4})-(\d{2})$/, '$1.$2'), unit: row.unit };
  const value = Number(row.value);
  if (row.unit === '원') return { value: number.format(value / 100_000_000), unit: '억원' };
  if (row.unit === '원/평') return { value: number.format(value / 10_000), unit: '만원/평' };
  return { value: number.format(value), unit: row.unit };
}

// Display order only. Values, dates, editions and adoption remain provider/session-owned.
const priority = ['general_sale_nominal_total', '공고상 입주 예정', '사업비 PF 조달금액', 'construction_cost_amendment', '지출'];
export function financeRows(rows: FinanceRow[]) {
  const rank = (row: FinanceRow) => {
    const key = row.field && priority.includes(row.field) ? row.field
      : row.label === '변경 공사비' ? 'construction_cost_amendment'
      : row.label === '최초 공고 분양대금 합계' ? 'general_sale_nominal_total' : row.label;
    const index = priority.indexOf(key);
    return index < 0 ? priority.length : index;
  };
  return rows.map((row, index) => ({ row, index })).sort((a, b) => rank(a.row) - rank(b.row) || a.index - b.index).map(item => item.row);
}

const priceSchema = z.array(z.object({ row_id: z.string(), type_id: z.string(), floor: z.string(),
  units: z.int().nonnegative().nullable(), price_krw: z.int().nonnegative().nullable() }));
export type SalePrice = z.infer<typeof priceSchema>[number];
export function initialSaleEvidence(project: ProjectReview, session?: Session | null) {
  const notice = project.finance.find(row => row.field === 'general_sale_nominal_total')
    ?? project.finance.find(row => row.label === '최초 공고 분양대금 합계' && row.status === 'derived' && row.unit === '원');
  // Reuse the existing retained source dataset, not editable scenario prices. Never bind it by project name alone.
  const matched = notice && notice.sha256 === verification.sha256 && notice.url === verification.source_url &&
    notice.date === verification.reference_date && Number(notice.value) === verification.total_krw;
  if (matched) return { notice, original: true, rows: dataset.prices.map(row => ({ row_id: row.price_row_id,
    type_id: row.notice_type, floor: row.floor_group, units: row.units, price_krw: row.unit_price_krw })) as SalePrice[] };
  const parsed = priceSchema.safeParse(session?.view.request.scenario.price_rows);
  const rows = parsed.success ? parsed.data : [];
  const base = session?.view.request.budget.base_evidence as Record<string, Record<string, unknown>> | undefined;
  const original = Boolean(notice && base?.general_sale && ['observed', 'derived'].includes(String(base.general_sale.status)) &&
    base.general_sale.source_ref === notice.url && base.general_sale.as_of === notice.date && rows.length &&
    rows.every(row => row.units !== null && row.price_krw !== null) &&
    rows.reduce((sum, row) => sum + row.units! * row.price_krw!, 0) === Number(notice.value));
  return { notice, original, rows };
}
export function saleGroups(rows: SalePrice[]) {
  const groups = new Map<string, SalePrice[]>();
  for (const row of rows) groups.set(row.type_id, [...(groups.get(row.type_id) ?? []), row]);
  return [...groups].map(([type, prices]) => ({ type, prices,
    units: prices.every(row => row.units !== null) ? prices.reduce((sum, row) => sum + row.units!, 0) : null,
    min: prices.every(row => row.price_krw !== null) ? Math.min(...prices.map(row => row.price_krw!)) : null,
    max: prices.every(row => row.price_krw !== null) ? Math.max(...prices.map(row => row.price_krw!)) : null,
  }));
}
