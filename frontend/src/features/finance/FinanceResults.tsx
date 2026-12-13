import type { ScheduleDraft } from './FinanceScheduleEditor';
import { plainText } from '../screening/evidence-copy';
import { appliedAssumptions, StressControls, stressModeLabels } from '../fixed-stress/FixedStress';
import type { StressState } from '../fixed-stress/useFixedStress';
import type { CalculatedStress, StressTerms } from '../fixed-stress/contract';
import { z } from 'zod';
import { reviewState } from '../../state';
import type { FinanceCostAssumption, FinanceCostScenarios, Session } from '../../contracts';
import { BudgetBreakdown, CashFlowHelp } from './finance-disclosure';
import { useEffect, useRef, useState } from 'react';
import { compactWon, displayWon, displayEok, exactWon, groupedDecimal } from './money-format';
import { CashFlowChart, liquiditySummary, type CashFlowMetric, type BalancePeriod } from './CashFlowChart';
import { CashFlowWorkspaceChart } from './CashFlowWorkspaceChart';
import { buildCashFlowWorkspaceModel } from './cashflow-workspace-model';

const reasons: Record<string, string> = {
  semantic_classification_required: '직접공사비의 VAT·금융비 포함 여부 선언 필요 (상세 조건 → 공사비 산정 기준)',
  refundability_unresolved: '환급 여부 미확인',
  refundable_amount_unsupported: '환급성 금액 미지원',
  finance_inclusive_cost_unsupported: '금융비 포함 비용 구조 미지원 (상세 조건 → 공사비 산정 기준에서 금융비 제외 여부 확인)',
  finance_cost_scope_unresolved: '직접공사비의 VAT 기준 또는 금융비 포함 여부 확인 필요 (상세 조건 → 공사비 산정 기준)',
  scenario_only_declared_scope: '명시한 분류·포함범위에 따른 가정 계산',
  cash_deficit: '월말 자금 부족',
  not_yet_calculated: '상단의 산정 버튼으로 현재 범위 지표를 계산할 수 있습니다',
  partial_inputs_available: '확인된 입력 범위에서 부분 지표 산정 완료',
  recalculation_required: '입력이 변경되어 상단의 재산정 버튼 실행 필요',
  nonpositive_construction_cost: '직접공사비 단가·기준면적 또는 공사 총액 입력 필요 (상세 조건 → 공사비 산정 기준)',
  missing_required_inputs: '필수 입력 누락으로 일부 지표 미산정 (상세 조건에서 누락 항목 확인)',
  finance_cost_excluded: '금융비용을 검토 범위에서 제외했습니다.',
  finance_cost_unknown: '금융비용이 아직 확인되지 않았습니다.',
  finance_cost_range_only: '하한·상한의 조건부 결과를 각각 표시합니다.',
  finance_monthly_cost_allocation_required: '월별 이자·수수료 일정이 필요합니다.',
  finance_deficit_allocation_unavailable: '누적 자금 부족액이 0원이므로 부족액 연동 배분을 적용할 수 없습니다. 균등 배분 또는 직접 입력을 선택하세요.',
  financing_cost_requires_debt_schedule: '월별 명시 이자·수수료 일정(explicit_schedule) 입력 필요 (상세 조건 → 기간·수납·지급·금융비용 가정 수정)',
  general_sale_payment_schedule_incomplete: '분양 수납 시작월과 월별 납부 비율(합계 10,000 bps) 입력 필요 (상세 조건 → 기간·수납·지급·금융비용 가정 수정)',
};

const lineLabels: Record<string, string> = {
  general_sale: '일반분양',
  construction: '직접공사비',
};

function missingInputLabel(key: string): string {
  if (key.startsWith('finance.cost_assumption.')) return '금융비용 가정 금액과 출처';
  if (key === 'finance.cost_unknown') return '금융비용 미확인';
  if (key === 'finance.cost_excluded') return '검토 범위에서 제외한 금융비용';
  if (key === 'finance.cost_range') return '하한·상한 가정';
  if (key === 'finance.monthly_cost_allocation_required') return '월별 명시 이자·수수료 일정';
  if (key === 'finance.deficit_allocation_unavailable') return '금융비용 배분 방식 (균등 배분 또는 직접 입력) (상세 조건 → 기간·수납·지급·금융비용 가정 수정)';
  if (key === 'general_sale' || key === 'general_sale.vat_basis') {
    return '일반분양 단가·세대수 및 VAT 기준 (상세 조건 → 일반분양 주택형별 가격)';
  }
  if (key === 'construction' || key === 'construction.vat_basis' || key === 'construction_basis_area_m2') {
    return '직접공사비 단가·기준면적 또는 총액과 VAT 기준 (상세 조건 → 공사비 산정 기준)';
  }
  if (key === 'semantic_scope') {
    return '직접공사비 VAT 기준·금융비 포함 여부 선언 (상세 조건 → 공사비 산정 기준)';
  }
  if (key === 'scenario.periods') {
    return '사업 시뮬레이션 시작·종료 월 (상세 조건 → 기간·수납·지급·금융비용 가정 수정)';
  }
  if (key === 'general_sale.weights') {
    return '분양 수납 시작월·분양대금 납부 비율 (상세 조건 → 기간·수납·지급·금융비용 가정 수정)';
  }
  if (key === 'construction.weights') {
    return '공사비 월별 지급 비율 (상세 조건 → 기간·수납·지급·금융비용 가정 수정)';
  }
  if (key === 'opening_cash' || key === 'scenario.opening_cash_krw') {
    return '기초 현금 잔액 (상세 조건 → 기간·수납·지급·금융비용 가정 수정)';
  }
  if (key === 'finance.schedule' || key.endsWith('.interest_paid') || key.endsWith('.fees_paid')) {
    return '월별 명시 이자·수수료 일정 (상세 조건 → 기간·수납·지급·금융비용 가정 수정)';
  }
  if (key === 'financing_cost_requires_debt_schedule') {
    return '차입 일정 기반 이자 미지원 · 월별 명시 이자 일정으로 변경 (상세 조건 → 기간·수납·지급·금융비용 가정 수정)';
  }
  return '해당 산정 입력 (상세 조건에서 확인)';
}

/** X1 `semantic_reason` 문구. Finance·비교·Brief가 같은 문구를 쓴다(#295). */
export function semanticReasonText(code: string) {
  return '금융 의미 확인 필요 · ' + (reasons[code] ?? '분류·포함범위 확인 필요');
}

const periodFields = [
  ['receipts', '수납'], ['payments', '지급'], ['interest_paid', '이자'],
  ['closing_cash', '월말 현금'], ['cash_deficit', '월말 부족액'],
] as const;

const quantity = z.object({ values: z.object({ total_gfa_m2: z.union([z.number(), z.string()]).nullable() }) });
const money = new Intl.NumberFormat('ko-KR');

export function FinanceSafetyDisclosure({ session, current, brief = false }: { session: Session | null; current: boolean; brief?: boolean }) {
  const safety = reviewState.financeSupport(session);
  if (!safety || (safety.support === 'limited' && !current)) return brief ? <p className="cv-small">계산 제외 지표: IRR · DSCR</p> : null;
  if (!brief && safety.reason === 'not_yet_calculated' && !safety.warnings.length) return null;
  const supportLabel = safety.support === 'limited'
    ? '일부 항목을 가정으로 계산'
    : safety.support === 'partial'
      ? '확인된 항목만 부분 범위로 계산'
      : safety.reason === 'not_yet_calculated'
        ? '초기 검토 상태 · 산정 전'
        : '부분·전체 산정에 필요한 입력·기준 확인 필요';
  const isErrorNotice = safety.support === 'not_calculable' &&
    !['not_yet_calculated', 'partial_inputs_available', 'recalculation_required'].includes(safety.reason ?? '');
  const excluded = safety.unsupported.map(item => ({
      refundable_liability_schedule: '환급금 지급 일정',
      finance_inclusive_cost_reconciliation: '금융비가 포함된 사업비 정산',
      distribution_eligibility: '배분 가능 여부',
      tranches_waterfall_covenants: '대출 구간별 상환 순서와 약정 조건',
    } as Record<string, string>)[item] ?? '기타 미지원 금융 항목');
  const reason = reasons[safety.reason] ?? '필수 입력 또는 산정 기준이 비어 있습니다. 아래 미산정 사유와 상세 조건을 확인하세요.';
  const briefReason = safety.reason === 'partial_inputs_available'
    ? '나머지 지표는 미산정 지표 및 필요 입력에서 확인하세요.'
    : reason.replace('아래 미산정 사유', '미산정 사유');
  const warnings = safety.warnings.length > 0 && <ul>{safety.warnings.map(warning =>
      <li className="bad" key={warning}>{reasons[warning] ?? warning}
        {warning === 'distribution_during_funding_shortfall' && <p>이 가정에서는 자금 부족 또는 만기 미상환 상태인데 분배금 지급이 입력돼 있습니다. 분배 입력과 자금 계획을 검토하세요. 실제 사업의 분배 가능성을 확정하는 판정은 아닙니다.</p>}
        {warning === 'distribution_during_funding_shortfall' && <p>현재 함께 발생한 모델 경고: {safety.warnings.filter(item => item !== warning).map(item => reasons[item] ?? item).join(' · ') || '상세 근거 확인 필요'}</p>}
      </li>)}</ul>;
  if (brief) return <div className="cv-brief-safety">
    <div><h4>현재 계산 범위</h4><strong>{supportLabel}</strong><p className={isErrorNotice ? 'bad' : 'cv-small'}>{briefReason}</p></div>
    <div><h4>계산 제외 항목</h4><ul className="cv-brief-exclusions">{[...excluded, 'IRR', 'DSCR'].map((item, index) => <li key={index}>{item}</li>)}</ul></div>
    <div><h4>별도 판단 필요</h4><p>금융 의미 검증 · 실제 PF 적격 · 분배 가능성 미판정</p>{warnings}{plainText(safety.next_action, '').trim() && plainText(safety.next_action, '').trim() !== '입력한 조건과 계산 범위를 확인하세요' && <p className="cv-small">{plainText(safety.next_action, '')}</p>}</div>
  </div>;
  return <>
    {isErrorNotice && <p className="bad">{reason}</p>}
    {warnings}
    <section className="pf-disclosure" aria-label="계산 범위 및 유의사항"><strong>계산 범위 및 유의사항</strong><p>{supportLabel} · {reason}</p>
    {excluded.length > 0 && <p>계산에서 제외한 항목 · {excluded.join(' · ')}</p>}
    <p>실제 PF 적격 · 분배 가능성 미판정</p></section>
  </>;
}

type CashFlowPeriods = NonNullable<ReturnType<typeof reviewState.currentResult>>['periods'];

export function fundingSummary(periods: CashFlowPeriods) {
  let paidInterest = 0;
  let hasExplicitInterest = false;
  for (const row of periods) {
    if (row.interest_paid != null) {
      paidInterest += row.interest_paid;
      hasExplicitInterest = true;
    }
  }
  return { paidInterest: hasExplicitInterest ? paidInterest : null };
}

export function CashFlowTable({ periods }: { periods: CashFlowPeriods }) {
  return <div className="evidence-table"><table>
    <caption>대안 월별 수지 (원)</caption>
    <thead><tr><th scope="col">대안 월</th>
      {periodFields.map(([key, label]) => <th scope="col" key={key}>{label} (원)</th>)}
    </tr></thead>
    <tbody>{periods.map(period => <tr key={period.month}>
      <th scope="row">{period.month}</th>
      {periodFields.map(([key]) => <td key={key}>{period[key] == null ? '—' : money.format(period[key])}</td>)}
    </tr>)}</tbody>
  </table></div>;
}

const won = (value: number | null | undefined) => value == null ? '미산정' : `${money.format(value)}원`;

const calculationRemedies: Record<string, string> = {
  general_sale_payment_schedule_incomplete: '일반분양 시작 월, 납부 월과 비율 합계 10,000 bps를 입력하세요.',
  financing_cost_requires_debt_schedule: '월초 차입잔액 기준 이자 산정은 제거된 차입·상환 일정에 의존하므로 금융비용 및 차입 반영 후 자금수지를 산정할 수 없습니다. 월별 명시 가정(explicit_schedule)을 사용하거나 아래 금융 반영 전 현금흐름을 확인하세요.',
  unsupported_interest_mode: '이 금융 가정의 이자 계산 방식을 지원하지 않습니다.',
  not_yet_calculated: '초기 입력이 준비되었습니다. 산정 버튼을 누르면 현재 범위에서 가능한 지표를 계산합니다.',
  partial_inputs_available: '확인된 범위의 부분 지표를 표시합니다. 나머지 지표를 보려면 누락된 입력을 채우세요.',
  nonpositive_construction_cost: '직접공사비(단가와 기준면적 또는 공사 총액)를 입력하거나 근거를 채택하세요.',
  recalculation_required: '입력이 변경되었습니다. 재산정 버튼을 눌러 결과를 갱신하세요.',
};
const draftLineSchema = z.array(z.looseObject({ id: z.string(), economic_total: z.int().nullable() }));

/** 사업수지와 월별 자금 흐름 · 캔버스 v0.4 배치. 값은 현재 API 계산에서만 온다. */
export const scopedMetricLabels: Record<string, string> = {
  revenue: '일반분양 수입', cost_before_finance: '직접공사비',
  scoped_margin_before_finance: '금융비용 전 부분 수지', finance_cost: '금융비용',
  scoped_margin_after_finance: '금융비용 후 부분 수지',
  construction_cost_coverage_ratio: '공사비 커버리지',
  construction_and_financing_cost_coverage_ratio: '공사·금융비 커버리지',
  additional_funding_required: '범위 내 추가 조달 필요액',
  remaining_funds: '범위 내 잔여 자금',
  pre_financing_max_cash_shortfall: '금융 전 최대 누적 부족액', duration: '입력 기간',
  project_cash_flow: '금융 전 월별 사업 현금흐름',
  periods: '금융 반영 월별 자금수지 원장',
};
const formatScopedValue = (key: string, value: unknown) => {
  if (typeof value === 'number') return key === 'duration' ? `${value}개월` : exactWon(value);
  if (value && typeof value === 'object' && 'numerator' in value && 'denominator' in value) {
    const r = value as { numerator: number; denominator: number };
    return r.denominator > 0 ? `${((r.numerator / r.denominator) * 100).toFixed(1)}%` : '미산정';
  }
  return '미산정';
};

/** #296: totals a semantic error does not touch, shown for reference and never used for a decision. */
export function SemanticDisplayResults({ session }: { session: Session | null }) {
  const result = reviewState.semanticDisplayResult(session);
  if (!result) return null;
  const metrics = Object.entries(result.display_only_metrics ?? {}).filter(([key]) => scopedMetricLabels[key]);
  if (!metrics.length) return null;
  return <section aria-label="의미 확인 전 참고 값">
    <h3>의미 확인 전 참고 값</h3>
    <p className="bad">{semanticReasonText(result.semantic_reason!)} · 이 확인에 의존하는 합계와 차액은 표시하지 않습니다.</p>
    <p role="note">표시 전용 · 비교·Risk·역산·심사 기준·Decision Brief·등록에 쓰지 않습니다.</p>
    <dl>{metrics.map(([key, value]) => <div key={key}><dt>{scopedMetricLabels[key]}</dt>
      <dd>{key === 'duration' ? `${value}개월` : exactWon(value)}</dd></div>)}</dl>
  </section>;
}

/** 보고서용 표시: 서버가 제공한 누락 입력을 기존 표시 분류별로 그룹화한다. */
export function BriefMissingInputs({ session }: { session: Session | null }) {
  const result = reviewState.currentScopedResult(session);
  if (!result) return null;
  const entries = Object.entries(result.unavailable_metrics ?? {});
  if (!entries.length) return null;
  type Input = { label: string; metrics: Set<string> };
  const groups = new Map<string, Map<string, Input>>();
  const reasonGroups = new Map<string, { label: string; metrics: Map<string, string> }>();
  for (const [metric, item] of entries) {
    const metricLabel = scopedMetricLabels[metric] ?? metric;
    const reason = reasons[item.reason] ?? '필수 입력 누락으로 미산정';
    const reasonGroup = reasonGroups.get(item.reason) ?? { label: reason, metrics: new Map<string, string>() };
    reasonGroup.metrics.set(metric, metricLabel);
    reasonGroups.set(item.reason, reasonGroup);
    for (const key of item.missing_inputs) {
      const fullLabel = missingInputLabel(key);
      // 기존 입력 안내에 명시된 편집 위치만 사용한다. 알 수 없는 입력 키는 별도 유지한다.
      const match = /^(.*) \(상세 조건 → (.*)\)$/.exec(fullLabel);
      const location = match?.[2] ?? '기타 미확인 입력';
      const label = match?.[1] ?? fullLabel;
      const inputs = groups.get(location) ?? new Map<string, Input>();
      const inputKey = match ? label : key;
      const input = inputs.get(inputKey) ?? { label, metrics: new Set<string>() };
      input.metrics.add(metricLabel);
      inputs.set(inputKey, input);
      groups.set(location, inputs);
    }
  }
  return <div className="cv-brief-missing">
    {groups.size > 0 && <><h4>필요 입력</h4><div className="cv-brief-input-groups">{[...groups.entries()].map(([location, inputs]) => {
      const affected = new Set([...inputs.values()].flatMap(input => [...input.metrics]));
      return <section className="cv-brief-input-group" key={location}>
        <div className="cv-brief-input-head"><strong>{location}</strong><small>영향 지표 {affected.size}개</small></div>
        <ul>{[...inputs.entries()].map(([key, input]) => <li key={key}>{input.label}</li>)}</ul>
        <details className="cv-brief-impact"><summary>입력별 영향 지표</summary>
          <dl>{[...inputs.entries()].map(([key, input]) => <div key={key}><dt>{input.label}</dt><dd>{[...input.metrics].join(' · ')}</dd></div>)}</dl>
        </details>
      </section>;
    })}</div></>}
    <h4>미산정 사유 ({entries.length}건)</h4>
    <div className="cv-brief-reasons">{[...reasonGroups.entries()].map(([code, group]) => <details key={code}>
      <summary>{code === 'missing_required_inputs' ? '필수 입력 누락' : group.label} · {group.metrics.size}개 지표</summary>
      {code === 'missing_required_inputs' && <p className="cv-small">{group.label}</p>}
      <ul>{[...group.metrics.entries()].map(([key, label]) => <li key={key}>{label}</li>)}</ul>
    </details>)}</div>
  </div>;
}

// API의 원 단위 정수를 만원으로 정확히 변환한다. 소수 4자리까지 보존한다.
function briefManwon(value: number): string {
  if (!Number.isSafeInteger(value)) return '미산정';
  const integer = BigInt(value);
  const magnitude = integer < 0n ? -integer : integer;
  const fraction = String(magnitude % 10000n).padStart(4, '0').replace(/0+$/, '');
  return (integer < 0n ? '−' : '') + groupedDecimal(String(magnitude / 10000n)) + (fraction ? '.' + fraction : '');
}

export function FinanceCostDisclosure({ assumption, scenarios }: {
  assumption?: FinanceCostAssumption; scenarios?: FinanceCostScenarios;
}) {
  if (!assumption || assumption.mode === 'monthly') return null;
  if (assumption.mode === 'unknown') return <p>{reasons.finance_cost_unknown}</p>;
  if (assumption.mode === 'excluded') return <p>{reasons.finance_cost_excluded}</p>;
  if (assumption.mode === 'total') return assumption.total && <p>기간 전체 금융비용 가정 · 지급 이자와 금융 수수료 · 출처 {assumption.total.note}</p>;
  return assumption.mode === 'range' && scenarios && <table>
    <caption>금융비용 범위 가정의 조건부 결과 · 지급 이자와 금융 수수료</caption>
    <thead><tr><th scope="col">적용 가정</th><th scope="col">금융비용</th><th scope="col">금융비용 후 부분 수지</th><th scope="col">가정 출처</th></tr></thead>
    <tbody>{(['lower', 'upper'] as const).map(key => <tr key={key}>
      <th scope="row">{key === 'lower' ? '비용 하한' : '비용 상한'}</th>
      <td>{exactWon(scenarios[key].finance_cost)}</td><td>{exactWon(scenarios[key].scoped_margin_after_finance)}</td>
      <td>{assumption[key]?.note}</td>
    </tr>)}</tbody>
  </table>;
}

/** 12/10 · 상세 조건 서랍의 채움 상태: 현재 결과가 알려 준 누락 입력이 어느 영역에 있는지. 결과가 없으면 null(아직 모름). */
export function missingInputPlaces(session: Session | null): Set<string> | null {
  if (reviewState.currentResult(session)) return new Set();
  const scoped = reviewState.currentScopedResult(session);
  if (!scoped) return null;
  const places = new Set<string>();
  for (const item of Object.values(scoped.unavailable_metrics ?? {})) {
    for (const key of item.missing_inputs) {
      const match = /\(상세 조건 → (.*)\)$/.exec(missingInputLabel(key));
      if (match) places.add(match[1]);
    }
    const reason = /\(상세 조건 → ([^)]*?)(?:에서.*)?\)$/.exec(reasons[item.reason] ?? '');
    if (reason) places.add(reason[1]);
  }
  return places;
}

// 12/10 · 미산정 지표는 표(지표 · 상태 · 필요한 입력 · 이동)로 보여준다. 입력 위치는 기존 안내 문구의 '상세 조건 → 위치'를 그대로 쓴다.
const inputPlaceLabels: Record<string, string> = { '일반분양 주택형별 가격': '일반분양 가격', '공사비 산정 기준': '공사비', '기간·수납·지급·금융비용 가정 수정': '사업 일정 및 금융' };
function MissingMetricTable({ metrics, onOpenInput }: { metrics: [string, { reason: string; missing_inputs: string[] }][]; onOpenInput?: (place: string) => void }) {
  const groups = new Map<string, Set<string>>();
  const schedule = '기간·수납·지급·금융비용 가정 수정';
  const add = (place: string, label: string) => {
    const group = groups.get(place) ?? new Set<string>();
    group.add(label);
    groups.set(place, group);
  };
  for (const [, item] of metrics) {
    for (const key of item.missing_inputs) {
      const full = missingInputLabel(key);
      const match = /^(.*) \(상세 조건 → (.*)\)$/.exec(full);
      const place = match?.[2] ?? (key.startsWith('finance.') ? schedule : '');
      const label = key === 'finance.opening_balance_date' ? '기초 잔액 기준일' :
        key === 'general_sale.vat_basis' ? 'VAT 기준' :
        key === 'construction.vat_basis' ? 'VAT 기준' :
        key === 'construction_basis_area_m2' ? '기준면적' :
        key === 'general_sale' ? '분양 단가·세대수 확인' :
        key === 'scenario.periods' ? '사업기간' :
        key === 'general_sale.weights' ? '분양 수납 일정' :
        key === 'construction.weights' ? '공사비 지급 일정' :
        full === '해당 산정 입력 (상세 조건에서 확인)' ? '상세 조건 확인 필요 (' + key + ')' : match?.[1] ?? full;
      add(place, label);
    }
    if (item.reason !== 'missing_required_inputs' || !item.missing_inputs.length) {
      const reasonText = reasons[item.reason] ?? '산정 조건 확인 필요';
      const place = /\(상세 조건 → ([^)]*?)(?:에서.*)?\)$/.exec(reasonText)?.[1] ??
        (item.reason.startsWith('finance_') ? schedule : '');
      const text = reasonText.replace(/ \(상세 조건 → .*\)$/, '');
      if (!item.missing_inputs.length || !['finance_cost_unknown','finance_cost_excluded','finance_cost_range_only','finance_monthly_cost_allocation_required'].includes(item.reason)) add(place, text);
    }
  }
  return <section className="pf-missing" aria-labelledby="pf-missing-heading">
    <div style={{display:'flex',justifyContent:'space-between',alignItems:'center',gap:12,marginBottom:12}}>
      <h4 id="pf-missing-heading" style={{margin:0}}>추가 입력 및 확인</h4><small className="muted">{groups.size}개 영역</small>
    </div>
    <div className="cv-surface" style={{border:'1px solid #e8e5df',borderRadius:10,padding:'0 16px'}}>
      {[...groups.entries()].map(([place,inputs],index) => <div key={place} style={{display:'flex',alignItems:'center',gap:12,padding:'16px 0',borderTop:index ? '1px solid #eeece7' : undefined}}>
        <span aria-hidden="true" style={{fontSize:12,color:'#8b8176',fontVariantNumeric:'tabular-nums',alignSelf:'flex-start',paddingTop:3}}>{String(index+1).padStart(2,'0')}</span>
        <div style={{flex:1,minWidth:0}}><strong>{inputPlaceLabels[place] ?? (place || '기타 산정 조건')}</strong>
          <p className="muted" style={{margin:'5px 0 0',fontSize:13,lineHeight:1.6}}>{[...inputs].join(' · ')}</p></div>
        {place && onOpenInput && <button type="button" className="cv-link-button" style={{whiteSpace:'nowrap',border:0,background:'transparent',boxShadow:'none',padding:'6px 0',minHeight:0}} aria-label={place + ' 입력으로 이동'} onClick={() => onOpenInput(place)}>입력하기 ↗</button>}
      </div>)}
    </div>
  </section>;
}

const profitMetricKeys = ['cost_before_finance','revenue','scoped_margin_before_finance','finance_cost','scoped_margin_after_finance','construction_cost_coverage_ratio','construction_and_financing_cost_coverage_ratio','additional_funding_required','remaining_funds'] as const;
const schedulePlace = '기간·수납·지급·금융비용 가정 수정';
function metricInputPlaces(item: {reason:string;missing_inputs:string[]} | undefined) {
  const places = new Set<string>();
  if (!item) return places;
  for (const key of item.missing_inputs) {
    const match = /\(상세 조건 → (.*)\)$/.exec(missingInputLabel(key));
    if (match) places.add(match[1]);
    else if (key.startsWith('finance.cost_')) places.add('금융비용');
    else if (key.startsWith('finance.') || key === 'opening_cash') places.add(schedulePlace);
  }
  if (['finance_cost_unknown','finance_cost_excluded','finance_cost_range_only'].includes(item.reason)) places.add('금융비용');
  if (['finance_monthly_cost_allocation_required','finance_deficit_allocation_unavailable','financing_cost_requires_debt_schedule'].includes(item.reason)) places.add(schedulePlace);
  if (['semantic_classification_required','finance_inclusive_cost_unsupported','finance_cost_scope_unresolved','nonpositive_construction_cost'].includes(item.reason)) places.add('공사비 산정 기준');
  return places;
}
export function profitInputStatus(session: Session | null, place: string): string | null {
  const scoped = reviewState.currentScopedResult(session);
  const full = reviewState.currentResult(session);
  if (scoped && profitMetricKeys.some(key => metricInputPlaces(scoped.unavailable_metrics?.[key]).has(place))) return place === '금융비용' ? '조건 확인' : '입력 확인';
  const key = place === '공사비 산정 기준' ? 'cost_before_finance' : place === '일반분양 주택형별 가격' ? 'revenue' : 'finance_cost';
  const value = scoped?.scoped_metrics?.[key] ?? full?.economics[key];
  return value != null ? '산정 완료' : null;
}
function ProfitMetricGrid({metrics, unavailable, onOpenInput}: {metrics: [string,unknown][]; unavailable: Record<string,{reason:string;missing_inputs:string[]}>; onOpenInput?: (place:string)=>void}) {
  const values = new Map(metrics);
  const keys = profitMetricKeys.filter((key,index)=>index<6 || values.has(key) || !!unavailable[key]);
  return <div className="pf-profit-grid">{keys.map(key=>{
    const value = values.get(key), item = unavailable[key], known = value != null;
    const places = [...metricInputPlaces(item)];
    const labels:Record<string,string> = {'공사비 산정 기준':'공사비 확인','일반분양 주택형별 가격':'분양가격 확인','금융비용':'금융비용 설정',[schedulePlace]:'자금수지 설정'};
    const note = item?.reason === 'finance_cost_excluded' ? '검토 범위에서 제외' : item?.reason === 'finance_cost_range_only' ? '범위별 결과 참조' : places.length ? '' : item ? (reasons[item.reason] ?? '산정 조건 확인 필요').replace(/ \(상세 조건.*\)$/,'') : '산정 결과 없음';
    return <article className={'pf-profit-metric'+(known?'':' is-unavailable')} key={key}><h4>{scopedMetricLabels[key]}</h4><strong className="pf-profit-value">{known ? typeof value === 'number' && !key.includes('ratio') ? displayEok(value)+'억원' : formatScopedValue(key,value) : '—'}</strong>
      {known && typeof value === 'number' && !key.includes('ratio') && <small>{exactWon(value)}</small>}
      {!known && <div className="pf-profit-guidance">{note && <small>{note}</small>}{places.map(place=>onOpenInput ? <button type="button" className="pf-inline-action" key={place} onClick={()=>onOpenInput(place)}>{labels[place]} ↗</button> : <small key={place}>{labels[place]}</small>)}</div>}
    </article>;
  })}</div>;
}

export function ScopedFinanceResults({ session, visual = false, brief = false, summaryMetricKeys = [], onOpenInput, profitOnly = false }: { session: Session | null; visual?: boolean; brief?: boolean; summaryMetricKeys?: readonly string[]; onOpenInput?: (place: string) => void; profitOnly?: boolean }) {
  const result = reviewState.currentScopedResult(session);
  if (!result) return null;
  const metrics = Object.entries(result.scoped_metrics ?? {}).filter(([key]) => scopedMetricLabels[key] && (!brief || !summaryMetricKeys.includes(key)));
  const lines = (result.lines ?? []).filter(line => line.economic_total !== null || line.cash_total !== null);
  const unavailableMetrics = Object.entries(result.unavailable_metrics ?? {});
  const assumption = result.finance_cost_assumption;
  const scenarios = result.finance_cost_scenarios;
  if (!metrics.length && !lines.length && !result.priced_sale_rows?.length && !unavailableMetrics.length) return null;
  const chartMetrics = metrics.flatMap(([key,value]) => typeof value === 'number' && key !== 'duration' ? [{key,label:scopedMetricLabels[key],value}] : []);
  const chartRows = chartMetrics.length ? chartMetrics : lines.flatMap(line=>line.economic_total===null?[]:[{key:line.id,label:({general_sale:'일반분양',construction:'직접공사비'} as Record<string,string>)[line.id]??line.id,value:line.economic_total}]);
  const chartMax = Math.max(1,...chartRows.map(row=>Math.abs(row.value)));
  return <section aria-label={profitOnly ? "사업성 분석" : "산출 가능한 범위"} className={brief ? 'cv-brief-scoped' : undefined}>
    {!brief && <h3>{profitOnly ? "사업성 분석" : "산출 가능한 범위"}</h3>}
    {profitOnly && <ProfitMetricGrid metrics={metrics} unavailable={result.unavailable_metrics ?? {}} onOpenInput={onOpenInput} />}
    <FinanceCostDisclosure assumption={assumption} scenarios={scenarios} />
    {!profitOnly && visual && chartRows.length>1 && <figure className="cv-surface pf-scoped-chart"><figcaption>현재 산출 가능 금액 · 부분 범위</figcaption><p>월별 자금수지가 아닌 현재 확인된 항목별 금액입니다.</p><dl>{chartRows.map(row=><div key={row.key}><dt>{row.label}</dt><dd><span className="pf-scoped-track"><i style={{width:`${Math.abs(row.value)/chartMax*100}%`,background:row.value<0?"#bd6c40":"#543e35"}}/></span><strong title={exactWon(row.value)}>{displayWon(row.value)}</strong></dd></div>)}</dl></figure>}
    {result.semantic_reason && <p className="bad">{semanticReasonText(result.semantic_reason)} · 이 확인에 의존하는 합계는 표시하지 않습니다.</p>}
    {!profitOnly && (!brief || metrics.length > 0) && <dl className={brief ? 'cv-brief-scoped-metrics' : 'pf-historical-kpis'}>{metrics.map(([key, value]) => <div key={key}><dt>{scopedMetricLabels[key]}</dt>
      <dd>{!brief && typeof value === 'number' && key !== 'duration' ? <><strong>{displayEok(value)}억원</strong><small style={{display:'block'}}>{exactWon(value)}</small></> : formatScopedValue(key, value)}</dd></div>)}</dl>}
    {!!result.priced_sale_rows?.length && <details><summary>{brief ? '일반분양 수입 산출 내역 (' + result.priced_sale_rows.length + '행)' : '가격과 세대수가 확인된 분양 행'}</summary>
      {brief ? <>
        <p className="cv-small cv-brief-sale-unit">금액 단위: 만원</p>
        <div className="cv-brief-sale-scroll" tabIndex={0} role="region" aria-label="일반분양 수입 산출 내역">
          <table className="cv-brief-sale-table"><caption className="peak-sr-only">확인된 분양 행 · 금액 단위 만원</caption>
            <thead><tr><th scope="col">주택형</th><th scope="col">세대수</th><th scope="col">분양가</th><th scope="col">합계</th></tr></thead>
            <tbody>{result.priced_sale_rows.map(row => <tr key={row.row_id}><th scope="row">{row.type_id}</th>
              <td>{groupedDecimal(row.units)}</td><td title={exactWon(row.price_krw)}>{briefManwon(row.price_krw)}</td>
              <td title={exactWon(row.amount_krw)}>{briefManwon(row.amount_krw)}</td></tr>)}</tbody>
          </table>
        </div>
      </> : <ul>{result.priced_sale_rows.map(row => <li key={row.row_id}>
        {row.type_id} · {row.units}세대 × {exactWon(row.price_krw)} = {exactWon(row.amount_krw)}
      </li>)}</ul>}
    </details>}
    {!!lines.length && (brief || lines.some(line => line.economic_total !== line.cash_total || !metrics.some(([key,value]) => key === (line.id === 'construction' ? 'cost_before_finance' : line.id === 'general_sale' ? 'revenue' : '') && value === line.economic_total))) && (brief ? <details><summary>경제 금액·현금 금액 상세</summary><table><thead><tr><th>항목</th><th>경제 금액</th><th>현금 금액</th></tr></thead>
      <tbody>{lines.map(line => <tr key={line.id}><th scope="row">{lineLabels[line.id] ?? line.id}</th>
        <td>{exactWon(line.economic_total)}</td><td>{exactWon(line.cash_total)}</td></tr>)}</tbody></table></details> : <table><thead><tr><th>항목</th><th>경제 금액</th><th>현금 금액</th></tr></thead>
      <tbody>{lines.map(line => <tr key={line.id}><th scope="row">{lineLabels[line.id] ?? line.id}</th>
        <td>{exactWon(line.economic_total)}</td><td>{exactWon(line.cash_total)}</td></tr>)}</tbody></table>)}
    {!profitOnly && !!result.project_cash_flow?.length && <details open={!brief}><summary>금융 전 월별 사업 현금흐름 (PF/금융비용 미반영)</summary>
      <p className="cv-tech">일반분양 수납과 직접공사비 지급만의 월별 차액과 누적액입니다. 기초 현금 및 이자·수수료는 포함하지 않습니다.</p>
      {result.pre_financing_summary && <dl>
        <div><dt>금융 전 최대 누적 부족액</dt><dd>{exactWon(result.pre_financing_summary.maximum_cash_shortfall)}</dd></div>
        <div><dt>최초 부족 발생 월</dt><dd>{result.pre_financing_summary.first_shortfall_month ?? '부족 없음'}</dd></div>
        <div><dt>최대 부족 발생 월</dt><dd>{result.pre_financing_summary.max_shortfall_month ?? '부족 없음'}</dd></div>
      </dl>}
      <table><thead><tr><th>월</th><th>일반분양 수납</th><th>직접공사비 지급</th><th>월별 사업현금흐름</th><th>누적 사업현금흐름</th><th>누적 자금부족액</th></tr></thead>
        <tbody>{result.project_cash_flow.map(row => <tr key={row.month}><th scope="row">{row.month}</th>
          <td>{exactWon(row.receipts)}</td><td>{exactWon(row.payments)}</td><td>{exactWon(row.project_cf)}</td><td>{exactWon(row.cumulative_project_cf)}</td><td>{exactWon(row.cash_shortfall ?? Math.max(0, -row.cumulative_project_cf))}</td></tr>)}</tbody></table>
    </details>}
    {!profitOnly && !brief && !!unavailableMetrics.length && <MissingMetricTable metrics={unavailableMetrics} onOpenInput={onOpenInput} />}
  </section>;
}

function LiquidityOverview({ current, baseline }: {current:readonly BalancePeriod[]; baseline?:readonly BalancePeriod[]}) {
  const c=liquiditySummary(current), b=baseline?liquiditySummary(baseline):null;
  const month=(v:string|null)=>v??'없음';
  const recovery=(v:ReturnType<typeof liquiditySummary>)=>!v.first?'해당 없음':v.recovery??'사업기간 내 미해소';
  const rows=[
    ['최초 자금부족',month(c.first),b?month(b.first):null],
    ['최대 자금부족액',displayEok(c.maximum)+'억',b?displayEok(b.maximum)+'억':null],
    ['자금부족 발생 월수',c.months+'개월',b?b.months+'개월':null],
    ['최종 자금부족 해소',recovery(c),b?recovery(b):null],
  ];
  return <section className="pf-liquidity-overview" aria-label="자금부족 핵심 지표"><header><strong>자금부족 핵심 지표</strong><small>월말 미충당 부족액 기준 · 전체 사업기간</small></header><div className="pf-liquidity-grid">{rows.map(([label,value,base])=><div key={label}><small>{label}</small><strong>{value}</strong>{label==="최대 자금부족액"&&c.peak&&<span>발생 월 {c.peak}</span>}{base!==null&&<span>기준안 {base}</span>}</div>)}</div></section>;
}

export function Finance({ session, historicalSession = null, stress = { state: 'idle', reply: null }, onStress = () => {}, onStressCheck = () => {}, stressCanCheck = false, stressEnabled = false, baselineRunId = null, mode = 'all', onStressView, onComparisonView, baselineSession = null, onScheduleEdit, onOpenInput, calculationBlockReason, calculationLabel, onOpenBaseline, onPfScheduleRisk, selectedMonth: externalSelectedMonth, onSelectMonth: onExternalSelectMonth, scheduleDraftPreview = null, scheduleDirty = false }: {
  calculationBlockReason?: string; calculationLabel?: string;
  historicalSession?: Session | null; baselineSession?: Session | null; onScheduleEdit?: () => void; onOpenInput?: (place: string) => void; mode?: 'all' | 'summary' | 'cashflow' | 'stress' | 'hidden'; onStressView?: () => void; onComparisonView?: () => void; onOpenBaseline?: () => void;
  session: Session | null; stress?: StressState; onStress?: (terms: StressTerms) => void;
  onStressCheck?: () => void; stressCanCheck?: boolean; stressEnabled?: boolean; baselineRunId?: string | null;
  onPfScheduleRisk?: (maturity: string, draw: string) => Promise<{ status: string }>;
  selectedMonth?: string | null; onSelectMonth?: (month: string | null) => void;
  scheduleDraftPreview?: ScheduleDraft | null; scheduleDirty?: boolean;
}) {
  const result = reviewState.currentResult(session);
  const scopedResult = result ? null : reviewState.currentScopedResult(session);
  const baselineResult = reviewState.currentResult(baselineSession);
  const calculatedStress = stress.state === "calculated" && stress.reply.result.state === "calculated" ? stress.reply.result : null;
  const area = quantity.safeParse(result?.quantity);
  const funding = result && fundingSummary(result.periods);
  const [allMonths, setAllMonths] = useState(false);
  const [openMonth, setOpenMonth] = useState<string | null>(null);
  const [chartMetric,setChartMetric] = useState<CashFlowMetric>("balance");
  const [chartRange,setChartRange] = useState("all");
  const [internalSelectedMonth, setInternalSelectedMonth] = useState<string | null>(null);
  const selectedMonth = onExternalSelectMonth ? (externalSelectedMonth ?? null) : internalSelectedMonth;
  const setSelectedMonth = (month: string | null) => {
    if (onExternalSelectMonth) onExternalSelectMonth(month);
    else setInternalSelectedMonth(month);
  };
  const ledgerScroll = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box=ledgerScroll.current, row=box?.querySelector("tr.pf-selected");
    if(mode!=="cashflow" || !box || !row)return;
    const visibleTop=box.getBoundingClientRect().top, rowTop=row.getBoundingClientRect().top;
    box.scrollTop += rowTop-visibleTop-50;
  },[selectedMonth,allMonths,mode]);
  const currentDraft = session?.view.calculation_state === 'current' ? session.view.result : null;
  const draftLines = currentDraft?.status === 'blocked_missing_inputs' &&
    currentDraft.reason === 'general_sale_payment_schedule_incomplete'
    ? draftLineSchema.safeParse(currentDraft.lines).data : undefined;

  const stressSection = <section hidden={mode !== "stress" && mode !== "all"} id="finance-scenario" aria-labelledby="finance-scenario-title" className="cv-stack" style={{ gap: 16, paddingTop: 16 }}>
    <div className="pf-stress-heading"><h3 id="finance-scenario-title">스트레스 테스트</h3>
      <p>공사비 상승과 분양대금 수납 지연에 따른 사업수지 변화를 분석합니다.</p></div>
    <StressControls key={session ? JSON.stringify([session.session_id, session.event_version, session.view.revision, session.view.request_sequence, session.view.snapshot_id, session.view.mapping, session.view.result?.binding]) : 'none'} session={session} value={stress} execute={onStress} check={onStressCheck}
      canCheck={stressCanCheck} enabled={stressEnabled} baselineRunId={baselineRunId} onOpenBaseline={onOpenBaseline} onOpenInput={onOpenInput} onPfScheduleRisk={onPfScheduleRisk} />
  </section>;

  const partialStressRows = (['direct_construction', 'revenue', 'scoped_margin_before_finance', 'pre_financing_max_cash_shortfall', 'maximum_cash_deficit'] as const)
    .map(key => [({
      direct_construction: '직접 공사비', revenue: '일반분양 수입',
      scoped_margin_before_finance: '금융 전 부분 수지',
      pre_financing_max_cash_shortfall: '금융 전 최대 누적 부족액', maximum_cash_deficit: '최대 월말 부족액',
    })[key], key] as const);

  const stressSummaryText = (stressResult: CalculatedStress) => {
    const { mode: sMode, pct, delay } = appliedAssumptions(stressResult);
    const costText = sMode === 'delay_only' ? '직접 공사비 유지(0%)' : `직접 공사비 +${pct}%`;
    const delayText = sMode === 'cost_only' ? '분양 수납 일정 유지(0개월)' : `일반분양 수납 ${delay}개월 지연`;
    return `${stressModeLabels[sMode]} · ${costText} · ${delayText}`;
  };

  if (mode === 'hidden') return null;
  if (mode === 'summary' && !result && !scopedResult && !draftLines && !historicalSession) {
    const failure = session?.view.calculation_error;
    const safety = reviewState.financeSupport(session);
    const remedy = calculationRemedies[safety?.reason ?? ''];
    const label = calculationLabel ?? (failure ? '산정 실패' : '산정 전');
    const blocked = !!calculationBlockReason;
    const reasonKnown = !!safety?.reason && !['not_yet_calculated', 'recalculation_required'].includes(safety.reason);
    return <section className="cv-surface pf-awaiting-results" aria-label="사업성 분석">
      <h3>사업성 분석</h3>
      <div className="pf-awaiting-body" role="status">
        <svg width="44" height="36" viewBox="0 0 44 36" aria-hidden="true"><rect x="5" y="21" width="8" height="11" rx="2" fill="#ab9180"/><rect x="18" y="13" width="8" height="22" rx="2" fill="#8e7160"/><rect x="31" y="5" width="8" height="27" rx="2" fill="#543e35"/></svg>
        <strong>{label === '산정 중' ? '사업수지를 산정하고 있습니다' : blocked ? '산정 조건 확인이 필요합니다' : failure || label === '산정 실패' ? '산정하지 못했습니다' : label === '재산정 필요' ? '변경된 조건으로 다시 산정하세요' : label === '산정 가능' ? '사업수지를 산정할 수 있습니다' : '사업수지 산정 전'}</strong>
        <p className="muted">{blocked ? calculationBlockReason : failure || label === '산정 실패' ? '아래 사유를 확인한 후 다시 산정하세요.' : '상단의 산정 버튼으로 현재 조건에서 가능한 지표를 계산합니다.'}</p>
      </div>
      <div className="pf-readiness-note"><strong>산정 조건 확인</strong><p>개발 물량과 공사비는 왼쪽에서 확인하세요. 분양가·사업기간·금융 일정은 상세 조건에서 확인할 수 있습니다.</p><p className="muted">산정 후 추가 입력이 필요한 지표와 사유를 표시합니다.</p></div>
      {(failure || reasonKnown || !!safety?.warnings.length) && <div className="pf-readiness-note"><strong>참고사항</strong>{reasonKnown && <p>{remedy ?? reasons[safety!.reason] ?? '상세 조건에서 산정 기준을 확인하세요.'}</p>}<FinanceSafetyDisclosure session={session} current={false}/></div>}
    </section>;
  }
  if ((!result || !funding) && historicalSession && mode === 'summary') {
    const previous = reviewState.currentResult(historicalSession);
    if (previous) return <section className="cv-stack pf-historical-results" aria-label="직전 산정 결과">
      <p className="cv-note-sand" role="status"><strong>직전 산정 결과 · 참고용</strong> · 현재 입력과 일치하지 않습니다. 재산정이 필요합니다.</p>
      <div className="pf-historical-kpis">{([['일반분양 수입', previous.economics.revenue], ['직접공사비', previous.economics.cost_before_finance], ['금융 전 부분 수지', previous.economics.scoped_margin_before_finance], ['금융 후 부분 수지', previous.economics.scoped_margin_after_finance], ['최대 월말 부족액', previous.maximum_cash_deficit]] as const).map(([label,value]) => <div key={label}><small>{label}</small><strong>{value == null ? '미산정' : displayEok(value) + '억원'}</strong></div>)}</div>
      <CashFlowChart periods={previous.periods} label="직전 산정 결과 (참고용)"/>
      <FinanceSafetyDisclosure session={historicalSession} current={false}/>
    </section>;
  }
  const cashFlowModel = mode === 'cashflow'
    ? buildCashFlowWorkspaceModel({ session, historicalSession, draftPreview: scheduleDraftPreview, scheduleDirty })
    : null;
  if (mode === 'cashflow' && cashFlowModel && (!result || !funding)) {
    const missing = [...new Set([
      ...(scopedResult?.unavailable_metrics?.project_cash_flow?.missing_inputs ?? []),
      ...(scopedResult?.unavailable_metrics?.periods?.missing_inputs ?? []),
    ].map(missingInputLabel))];
    const failed = !!session?.view.calculation_error;
    const preFlowRows = scopedResult?.project_cash_flow ?? [];
    return <section aria-label="사업 일정 및 자금수지" className="cv-stack pf-cashflow">
      <CashFlowWorkspaceChart
        model={cashFlowModel}
        selectedMonth={selectedMonth}
        onSelectMonth={month => setSelectedMonth(month)}
        missingLabels={missing}
        onScheduleEdit={onScheduleEdit}
      />
      {cashFlowModel.state === 'partial_monetary' && preFlowRows.length > 0 && (
        <details className="cv-surface cv-ledger-wrap pf-compact-ledger">
          <summary>금융 전 월별 사업 현금흐름 원장 ({preFlowRows.length}개월)</summary>
          <p className="cv-tech">일반분양 수납과 직접공사비 지급만의 월별 차액과 누적액입니다. 기초 현금 및 이자·수수료는 포함하지 않습니다.</p>
          <div className="pf-ledger-scroll" ref={ledgerScroll}>
            <table className="pf-ledger-table">
              <thead><tr><th scope="col">월</th><th scope="col">수납</th><th scope="col">공사비 지급</th><th scope="col">월 순현금흐름</th><th scope="col">누적 현금흐름</th><th scope="col">누적 부족액</th></tr></thead>
              <tbody>{preFlowRows.map(row => {
                const shortfall = row.cash_shortfall ?? Math.max(0, -row.cumulative_project_cf);
                return <tr key={row.month} className={`${row.month === selectedMonth ? 'pf-selected ' : ''}${shortfall > 0 ? 'is-short' : ''}`} onClick={() => setSelectedMonth(row.month === selectedMonth ? null : row.month)}>
                  <th scope="row">{row.month}</th>
                  <td title={exactWon(row.receipts)}>{displayEok(row.receipts)}</td>
                  <td title={exactWon(row.payments)}>{displayEok(row.payments)}</td>
                  <td title={exactWon(row.project_cf)} className={row.project_cf < 0 ? 'cv-negative' : undefined}>{displayEok(row.project_cf)}</td>
                  <td title={exactWon(row.cumulative_project_cf)} className={row.cumulative_project_cf < 0 ? 'cv-negative' : undefined}>{displayEok(row.cumulative_project_cf)}</td>
                  <td title={exactWon(shortfall)} className={shortfall > 0 ? 'cv-negative' : undefined}>{displayEok(shortfall)}</td>
                </tr>;
              })}</tbody>
            </table>
          </div>
        </details>
      )}
      {(failed || cashFlowModel.state === 'partial_monetary') && (
        <details className="pf-disclosure">
          <summary>{failed ? '산정 사유 확인' : '계산 범위 및 유의사항'}</summary>
          <FinanceSafetyDisclosure session={session} current={false} />
        </details>
      )}
    </section>;
  }
  if (!result || !funding) return <section aria-label="Finance 계산 결과" className="cv-stack">
    <div className="cv-stack" hidden={mode === 'stress'}>
      <ScopedFinanceResults session={session} visual={mode==="summary" || mode==="all"} profitOnly={mode==="summary"} onOpenInput={onOpenInput} />
      <SemanticDisplayResults session={session} />
      {(scopedResult || draftLines || mode !== 'summary') && <FinanceSafetyDisclosure session={session} current={false} />}
      {!scopedResult && !session?.view.calculation_error && reviewState.financeSupport(session)?.reason === 'not_yet_calculated' && <section className="cv-surface"><h3>사업성 산정 전</h3><p className="muted">산정 후 결과를 확인할 수 있습니다.</p></section>}
      {(session?.view.calculation_error || ((!scopedResult || mode !== 'summary' || !Object.keys(scopedResult.unavailable_metrics ?? {}).length) && reviewState.financeSupport(session)?.reason !== 'not_yet_calculated')) &&
      <p className={session?.view.calculation_error ? 'peak-notice peak-error' : 'peak-notice'} role="status">{session?.view.calculation_error
        ? '현재 조건으로 결과를 계산하지 못했습니다. 자금조달 조건과 일정을 확인한 뒤 재계산하세요.'
        : calculationRemedies[scopedResult?.reason ?? session?.view.calculation_status ?? session?.view.finance_safety?.reason ?? ''] ?? '미산정 · 현재 입력으로 재계산하세요.'}</p>}
      {draftLines && <dl aria-label="일정 완료 전 물량·단가 가정 산출액">
        {([['general_sale', '일반분양 예정 매출'], ['construction', '직접공사비']] as const).map(([key, label]) =>
          <div key={key}><dt>{label} · 가정</dt><dd>{won(draftLines.find(line => line.id === key)?.economic_total)}</dd></div>)}
      </dl>}
      {mode === 'summary' && (calculatedStress || stressEnabled) && <section className="cv-surface pf-stress-summary">
        <header><h3>스트레스 테스트</h3><a href="#finance-scenario" onClick={onStressView?event=>{event.preventDefault();onStressView()}:undefined}>조건 비교 보기 →</a></header>
        <p>{calculatedStress ? `${stressSummaryText(calculatedStress)} · 부분 입력 기준 산정` : '가능한 항목으로 스트레스 조건을 설정해 산정할 수 있습니다.'}</p>
        {calculatedStress && <table><caption className="peak-sr-only">부분 스트레스 테스트 · 금액</caption><thead><tr><th>항목</th><th>기준</th><th>스트레스</th><th>증감</th></tr></thead><tbody>{partialStressRows.map(([name, key]) => <tr key={key}><th scope="row">{name}</th><td>{displayWon(calculatedStress.baseline[key])}</td><td>{displayWon(calculatedStress.stress[key])}</td><td>{displayWon(calculatedStress.delta[key], '—')}</td></tr>)}</tbody></table>}
      </section>}
    </div>
    {(mode === 'stress' || (mode === 'all' && (stressEnabled || !!calculatedStress))) && stressSection}
  </section>;

  const firstShortfall = result.periods.find(period => period.cash_deficit > 0)?.month ?? '계산 기간 내 없음';
  const rows = allMonths ? result.periods : result.periods.slice(0, 12);
  const baseShortfall = baselineResult?.periods.find(row=>row.cash_deficit>0)?.month ?? (baselineResult ? '없음' : null);
  const metric = (label: string, value: number | null, base?: number | null, note?: string) => {
    const delta = value!=null && base!=null ? value-base : null;
    return <div key={label} className={`pf-kpi${delta ? ' is-changed' : ''}`}><dt>{label}</dt><dd title={exactWon(value)}>{displayEok(value)}</dd><small>{delta!=null ? `기준 ${displayEok(base)} · ${delta===0?'변화 없음':(delta>0?'+':'')+displayEok(delta)+'억'}` : note ?? '억원'}</small></div>;
  };
  const ratioText = (r: { numerator: number; denominator: number } | null) => r && r.denominator > 0 ? `${(r.numerator / r.denominator * 100).toFixed(1)}%` : '미산정 (분모 0)';
  return <section aria-label="Finance 계산 결과" className="cv-stack-32 pf-finance-results">
    <section hidden={mode !== "all" && mode !== "summary"} aria-labelledby="finance-summary" className="pf-summary-results">
      <h3 id="finance-summary" tabIndex={-1} className="peak-sr-only">결과 요약</h3>
      <div className="pf-summary-caption">{baselineResult ? '기준 대비 대안 산정 결과 · 변경 지표 강조' : '현재 산정 결과 · 일반분양·직접공사비·금융비용 범위'}</div>
      <div className="cv-finance-cards pf-kpi-groups">
        <section className="cv-surface cv-finance-card pf-kpi-group" aria-label="현재 가정 부분 수지 요약"><header><h3>부분 수지 (검토 범위)</h3><small>금액: 억원 · 전체 사업이익 아님</small></header>
          <dl>{metric('일반분양 수입', result.economics.revenue, baselineResult?.economics.revenue)}
            {metric('직접공사비', result.economics.cost_before_finance, baselineResult?.economics.cost_before_finance)}
            {metric('금융비용 전 부분 수지', result.economics.scoped_margin_before_finance, baselineResult?.economics.scoped_margin_before_finance)}
            {metric('금융비용 후 부분 수지', result.economics.scoped_margin_after_finance, baselineResult?.economics.scoped_margin_after_finance)}
            <div className="pf-kpi"><dt>공사비 커버리지</dt><dd>{ratioText(result.economics.construction_cost_coverage_ratio)}</dd><small>공사·금융비 커버리지 {ratioText(result.economics.construction_and_financing_cost_coverage_ratio)}</small></div>
            {metric('범위 내 추가 조달 필요액', result.economics.additional_funding_required, baselineResult?.economics.additional_funding_required)}
            {metric('범위 내 잔여 자금', result.economics.remaining_funds, baselineResult?.economics.remaining_funds)}</dl></section>
        <section className="cv-surface cv-finance-card pf-kpi-group" aria-label="자금 요약"><header><h3>자금 요약</h3><small>금액: 억원</small></header>
          <dl>{metric('금융비용', result.economics.finance_cost, baselineResult?.economics.finance_cost)}
            {metric('금융 전 최대 누적 부족액', result.pre_financing_summary?.maximum_cash_shortfall ?? null, baselineResult?.pre_financing_summary?.maximum_cash_shortfall ?? null, result.pre_financing_summary?.max_shortfall_month ?? '부족 없음')}
            <div className={`pf-kpi${baseShortfall && baseShortfall !== firstShortfall ? ' is-changed' : ''}`}><dt>최초 자금 부족</dt><dd>{firstShortfall === '계산 기간 내 없음' ? '없음' : firstShortfall}</dd><small>{baseShortfall ? '기준 '+baseShortfall : '월말 미충당 부족액'}</small></div>
            {metric('최대 월말 부족액',result.maximum_cash_deficit,baselineResult?.maximum_cash_deficit,'미충당 부족액')}</dl></section>
      </div>
      <CashFlowChart periods={result.periods} label={baselineResult ? '대안' : '현재 산정 결과'} reference={baselineResult ? {label:'기준안',periods:baselineResult.periods} : undefined}/>
      <LiquidityOverview current={result.periods} baseline={baselineResult?.periods}/>
      {baselineResult && <section className="pf-economics-comparison" aria-label="부분 수지 기준안 대안 비교"><header><strong>부분 수지 비교</strong><small>단위: 억원 · 일반분양·직접공사비·금융비용 범위</small></header><div className="pf-chart-legend"><span><i className="pf-base-key"/>기준안</span><span><i/>대안</span></div>{([['일반분양 수입',baselineResult.economics.revenue,result.economics.revenue],['직접공사비',baselineResult.economics.cost_before_finance,result.economics.cost_before_finance],['금융 후 부분 수지',baselineResult.economics.scoped_margin_after_finance,result.economics.scoped_margin_after_finance]] as const).map(([label,base,alt])=>{const max=Math.max(1,Math.abs(base??0),Math.abs(alt??0));return <div className="pf-economics-row" key={label}><strong>{label}</strong>{([['기준안',base],['대안',alt]] as const).map(([name,value])=><div className="pf-bar-line" key={name}><span>{name}</span><div className="pf-bar-track">{value!==null&&<i className={name==='기준안'?'base':'alt'} style={{width:Math.abs(value)/max*50+'%',left:value>=0?'50%':undefined,right:value<0?'50%':undefined}}/>}</div><b title={exactWon(value)}>{displayEok(value)}</b></div>)}</div>})}</section>}
      <section className="cv-surface pf-stress-summary"><header><h3>스트레스 테스트</h3><a href="#finance-scenario" onClick={onStressView?event=>{event.preventDefault();onStressView()}:undefined}>조건 비교 보기 →</a></header>
        <p>{calculatedStress ? stressSummaryText(calculatedStress) : '스트레스 미산정 · 조건을 확인하고 산정하세요.'}</p>
        <table><caption className="peak-sr-only">스트레스 테스트 · 금액</caption><thead><tr><th>항목</th><th>기준</th><th>스트레스</th><th>증감</th></tr></thead><tbody>{([['금융 전 최대 누적 부족액','pre_financing_max_cash_shortfall',result.pre_financing_summary?.maximum_cash_shortfall ?? null],['누적 지급 이자','interest_paid',funding.paidInterest],['최대 월말 부족액','maximum_cash_deficit',result.maximum_cash_deficit]] as const).map(([name,key,base])=><tr key={key}><th scope="row">{name}</th><td>{displayWon(calculatedStress?.baseline[key] ?? base)}</td><td>{displayWon(calculatedStress?.stress[key],'—')}</td><td>{displayWon(calculatedStress?.delta[key],'—')}</td></tr>)}</tbody></table>
      </section>
      <details><summary>요약 금액 원 단위 확인</summary><dl>{([['일반분양 수입', result.economics.revenue], ['직접공사비', result.economics.cost_before_finance], ['금융비용 전 부분 수지', result.economics.scoped_margin_before_finance], ['금융비용 후 부분 수지', result.economics.scoped_margin_after_finance], ['누적 지급 이자', funding.paidInterest], ['최대 월말 부족액', result.maximum_cash_deficit]] as const).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{exactWon(value)}</dd></div>)}</dl></details>
      <div className="pf-safety-copy"><FinanceSafetyDisclosure session={session} current /></div>
      <details className="pf-disclosure"><summary>계산 범위 · 금액 및 기간</summary>
      <p className="cv-tech">조합원 분담금·토지·권리·이주·세금·예비비는 제외됩니다. 양(+)의 부분 수지가 전체 사업 수익성을, 음(−)의 부분 수지가 전체 손실을 입증하지 않습니다.</p>
      <p className="cv-tech">금융비용 {money.format(result.economics.finance_cost)}원 · 실제 PF 적격·한도 승인·전체 사업 수익률은 미판정입니다.</p>
      <p className="cv-tech">기간 {result.periods[0]?.month ?? '미확인'} ~ {result.periods.at(-1)?.month ?? '미확인'} · 월 단위</p></details>
    </section>
    {(mode === 'summary' || mode === 'all') && session && <BudgetBreakdown session={session} />}
    <div hidden={mode !== 'cashflow' && mode !== 'all'} className="pf-cashflow">
    {mode === 'cashflow' && cashFlowModel ? <>
      <CashFlowWorkspaceChart
        model={cashFlowModel}
        selectedMonth={selectedMonth}
        onSelectMonth={month => {
          setSelectedMonth(month);
          if (month && result.periods.findIndex(period => period.month === month) >= 12) setAllMonths(true);
        }}
        onScheduleEdit={onScheduleEdit}
      />
      <LiquidityOverview current={result.periods} baseline={baselineResult?.periods} />
      {baselineResult && onComparisonView && (
        <div className="pf-cf-comparison-link">
          <span>기준안 대비 월별 자금수지·잔액 비교는 시나리오 비교 화면에서 확인할 수 있습니다.</span>
          <button type="button" className="pf-inline-action" onClick={onComparisonView}>기준·대안 자금수지 비교 →</button>
        </div>
      )}
    </> : <>
      <div className="pf-chart-controls"><label>기간 <select value={chartRange} onChange={e=>{setChartRange(e.target.value);setSelectedMonth(null)}}><option value="all">전체 사업기간</option><option value="first12">초기 12개월</option><option value="last12">종료 12개월</option></select></label><label>항목 <select value={chartMetric} onChange={e=>setChartMetric(e.target.value as CashFlowMetric)}><option value="balance">누적 자금수지</option><option value="receipts">월별 수납</option><option value="payments">월별 지급</option></select></label>{onScheduleEdit && <button type="button" className="pf-inline-action" onClick={onScheduleEdit}>수납·지급 일정 편집 →</button>}</div>
      <LiquidityOverview current={result.periods} baseline={baselineResult?.periods}/>
      <CashFlowChart label={baselineResult?"대안":"현재 산정 결과"} reference={baselineResult?{label:"기준안",periods:chartRange==="first12"?baselineResult.periods.slice(0,12):chartRange==="last12"?baselineResult.periods.slice(-12):baselineResult.periods}:undefined} periods={chartRange==="first12"?result.periods.slice(0,12):chartRange==="last12"?result.periods.slice(-12):result.periods} metric={chartMetric} monthOffset={chartRange==="last12"?Math.max(0,result.periods.length-12):0} title={chartMetric==="balance"?"월별 누적 자금수지":chartMetric==="receipts"?"월별 수납":"월별 지급"} selectedMonth={selectedMonth} onSelect={month => { setSelectedMonth(month); if (result.periods.findIndex(period => period.month === month) >= 12) setAllMonths(true); }} />
    </>}
    <section className="cv-stack peak-finance-ledger" aria-labelledby="finance-ledger">
      <div className="cv-head-row" style={{ alignItems: 'flex-end' }}><div className="cv-head" style={{ gap: 4 }}><h3 id="finance-ledger" className="cv-h2">월별 원장</h3><span className="cv-sub">금액 단위: 억원 · 세부에서 원 단위 확인</span></div>
        {result.periods.length > 12 && <button className="peak-button" onClick={() => setAllMonths(!allMonths)}>{allMonths ? '처음 12개월만 보기' : `전체 ${result.periods.length}개월 보기`}</button>}</div>
      <div className="cv-surface cv-ledger-wrap pf-compact-ledger">
        {selectedMonth && <p className="pf-month-selection">{selectedMonth} 선택 · 해당 행에서 원 단위 상세 조회</p>}
        <div className="pf-ledger-scroll" ref={ledgerScroll}><table className="pf-ledger-table"><caption className="peak-sr-only">월별 원장 (원)</caption>
          <thead><tr><th scope="col">사업기간</th><th scope="col">수납</th><th scope="col">지급</th><th scope="col">금융비용</th><th scope="col">누적 사업현금흐름</th><th scope="col">세부</th></tr></thead>
          <tbody>{rows.flatMap((period,index)=>{
            const open=openMonth===period.month;
            const detailId=`ledger-detail-${index}`;
            const finCost = period.financing_cost ?? (period.financing_cf != null ? Math.max(0, -period.financing_cf) : (Number(period.interest_paid ?? 0) + Number(period.fees_paid ?? 0)));
            const row=<tr key={period.month} className={`${period.month===selectedMonth?'pf-selected ':''}${period.cash_deficit>0?'is-short':''}`}><th scope="row"><strong>{period.month}</strong><small>{index+1}개월차</small></th>
              {([period.receipts,period.payments,finCost,period.cash_deficit>0?-period.cash_deficit:period.closing_cash]).map((v,i)=><td key={i} title={exactWon(v)} className={v<0?'cv-negative':undefined}>{displayEok(v)}</td>)}
              <td><button type="button" className="peak-button" aria-expanded={open} aria-controls={open?detailId:undefined} onClick={()=>{setSelectedMonth(period.month);setOpenMonth(open?null:period.month)}}>{open?'접기':'세부'}</button></td></tr>;
            const detailEntries: Array<[string, number]> = [
              ['수납', period.receipts],
              ['지급', period.payments],
              ...(period.interest_paid != null ? [['이자', period.interest_paid] as [string, number]] : []),
              ...(period.fees_paid != null ? [['수수료', period.fees_paid] as [string, number]] : []),
              ...(period.interest_paid == null && period.fees_paid == null ? [['금융비용', finCost] as [string, number]] : []),
              ['누적 사업현금흐름', period.cash_deficit > 0 ? -period.cash_deficit : period.closing_cash],
              ['월말 부족액', period.cash_deficit],
            ];
            return open?[row,<tr key={period.month+':detail'} id={detailId} className="cv-ledger-detail"><td colSpan={6}><dl>{detailEntries.map(([label,val])=><div key={label}><dt>{label}</dt><dd>{money.format(val)}원</dd></div>)}</dl></td></tr>]:[row];
          })}</tbody>
        </table></div>
      </div>
      {session && <details><summary>월별 금액 읽는 방법</summary><CashFlowHelp session={session} /></details>}
      <p className="cv-tech"><a href="#scenario-comparison-heading" onClick={onComparisonView ? event => { event.preventDefault(); onComparisonView(); } : undefined}>기준안과 수정안 비교 보기</a> · 수량 / 건축연면적 가정 {groupedDecimal(area.data?.values.total_gfa_m2)} m²</p>
    </section>
    <details className="cv-surface cv-ledger-wrap"><summary>월별 자금 흐름 요약 · 억·만 원</summary>
      <div className="cv-ledger-legend"><span><i className="in" />자금 유입 · 수납</span><span><i className="out" />자금 유출 · 지급+이자+수수료</span></div>
      <table className="cv-ledger2"><caption>월별 자금 흐름 요약 (정확한 금액은 원 단위 원장 참조)</caption><thead><tr><th scope="col">월</th><th scope="col">들어온 돈</th><th scope="col">나간 돈</th><th scope="col">월 순현금흐름</th><th scope="col">월말 현금</th></tr></thead><tbody>{rows.map(period => {
        const inflow = period.receipts;
        const finOut = period.financing_cost ?? (period.financing_cf != null ? Math.max(0, -period.financing_cf) : (Number(period.interest_paid ?? 0) + Number(period.fees_paid ?? 0)));
        const outflow = period.payments + finOut;
        const net = inflow - outflow;
        return <tr key={period.month} className={period.cash_deficit > 0 ? 'is-short' : ''}><th scope="row">{period.month}</th><td title={won(inflow)}>{compactWon(inflow)}</td><td title={won(outflow)}>{compactWon(outflow)}</td><td title={won(net)} className={net < 0 ? 'cv-ledger-net is-neg' : 'cv-ledger-net'}>{compactWon(net)}</td><td>{period.cash_deficit > 0 ? <span className="cv-negative">부족 {compactWon(period.cash_deficit)}</span> : compactWon(period.closing_cash)}</td></tr>;
      })}</tbody></table>
    </details>
    </div>
    {stressSection}
  </section>;
}
