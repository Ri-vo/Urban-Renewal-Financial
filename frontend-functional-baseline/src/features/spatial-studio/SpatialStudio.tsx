import { z } from 'zod';
import type { Session } from '../../contracts';
import { appliedPlanQuantities, draftFootprintDifference, planFootprint, validFootprint, type BaselinePlan } from './studio-model';
import { compositionInputs } from '../finance/FinanceAssumptionForm';
import { Spatial165 } from '../peak-165/Spatial165';

const product = z.object({ products: z.array(z.object({ units: z.int().nonnegative(), private_m2: z.union([z.string(), z.number()]).nullable() })) });
export function SpatialStudio({ session, baseline, baselineRun, footprint, pending, locked, formId,
  compareReady, onFootprint, onCancel, onUndo, onCompare }: {
  session: Session; baseline: BaselinePlan | null; baselineRun: Session | null;
  footprint: string; pending: boolean; locked: boolean; formId: string; compareReady: boolean;
  onFootprint: (value: string) => void; onCancel: () => void; onUndo: () => void; onCompare: () => void;
}) {
  const plan = session.view.request.plan;
  const applied = planFootprint(session.view.request);
  const dirty = footprint !== (applied ?? '');
  const valid = validFootprint(footprint);
  const draftDelta = !locked ? draftFootprintDifference(baseline, session, footprint) : null;
  const quantities = appliedPlanQuantities(baselineRun, session, pending);
  const products = product.safeParse(plan).data?.products;
  const single = products?.length === 1 ? products[0] : null;
  const financial = compositionInputs(session.view.request);
  const prices = financial?.scenario.price_rows;
  const financialFacts = [
    { label: '일반분양 단가', value: !prices ? '미확인' : prices.length === 1 ?
      String(prices[0].price_krw) : '복수 가격 · 개별 확인', unit: '원' },
    { label: '공사비 단가', value: String(financial?.scenario.construction_rate_krw_m2 ?? '미확인'), unit: '원/㎡' },
    { label: 'PF 금리', value: String(financial?.finance.loan.annual_rate_bps.value ?? '미확인'), unit: 'bps' },
    { label: '공사 기간', value: '미확인', unit: '일정 계약 별도' },
  ];
  const baselineNotice = !baselineRun ?
    (plan.plan_id.startsWith('rebound-plan-') ? '이전 가정을 연결한 사업지는 기준 A 계산을 아직 연결할 수 없습니다.' :
    '기준 A의 현재 계산이 연결되면 물량 차이를 표시합니다.') : null;
  return <Spatial165
    units={single?.units ?? null} unitArea={single?.private_m2 ?? null}
    footprint={footprint} dirty={dirty} invalid={!valid} locked={locked} formId={formId}
    onFootprint={onFootprint} onUndo={onUndo} onCancel={onCancel}
    quantities={quantities} financialFacts={financialFacts}
    verification={[
      { label: '출처', value: session.view.mode + ' · ' + session.view.source.source_version },
      { label: '법적 적합', value: 'Rule OFF · 별도 전문가 검토' },
      { label: '3D', value: '데이터·권리 미확인' },
    ]}
    draftDelta={draftDelta} pending={pending} baselineNotice={baselineNotice}
    compareReady={compareReady} onCompare={onCompare}
  />;
}
