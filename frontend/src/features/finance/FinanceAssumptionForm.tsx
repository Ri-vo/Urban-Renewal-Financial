import { useId, useState, type ReactNode } from 'react';
import { z } from 'zod';
import { Button } from '../../previews/evidence-and-claims/primitives';
import type { ProjectReview, ReviewRequest, Session } from '../../contracts';
import { GroupedNumberInput, rawNumber, numericValid, groupNumber } from './GroupedNumberInput';
import { validFootprint } from '../spatial-studio/studio-model';
import { applyConstructionRateInput } from './construction-input';
import type { BenchmarkRecommendation } from './construction-benchmark-contract';
import { priceAdoptionFor } from './price-adoption';

const formatBaseline = (value: number | string | null | undefined) => value == null ? '미확인' : groupNumber(value);
function ConditionRow({ label, baseline, value, children }: { label: string; baseline: number | string | null | undefined; value: number | string | null | undefined; children: ReactNode }) {
  const [draft, setDraft] = useState(value == null ? '' : String(value));
  const valid = draft !== '' && baseline != null && Number.isFinite(Number(draft)) && Number.isFinite(Number(baseline));
  const change = valid ? Number(draft) - Number(baseline) : null;
  const delta = change == null ? '—' : change === 0 ? '—' : Number(baseline) === 0 ? `${change > 0 ? '+' : ''}${formatBaseline(change)}` : `${change > 0 ? '+' : ''}${(change / Number(baseline) * 100).toFixed(1)}%`;
  const match= /^(.*?)\s*\(([^)]+)\)$/.exec(label);
  return <div className="pf-condition-row" onInput={event => { const input=event.target; if(input instanceof HTMLInputElement)setDraft(rawNumber(input.value)); }}>
    <div className="pf-condition-label"><strong>{match?.[1] ?? label}</strong>{match && <small>{match[2]}</small>}</div>
    <span className="pf-condition-base" title={formatBaseline(baseline)}>{formatBaseline(baseline)}</span>
    <div className="pf-condition-edit">{children}{draft === '' && <small className="pf-input-required">미입력</small>}{valid && label.includes('원/세대') && <small className="pf-input-unit">{(Number(draft)/1e8).toLocaleString('ko-KR',{maximumFractionDigits: 8})}억원/세대</small>}</div><span className={`pf-condition-delta${change ? ' changed' : ''}`}>{delta}</span>
  </div>;
}
const ConditionHead = () => <div className="pf-condition-head"><span>항목 / 단위</span><span>기준안</span><span>대안</span><span>증감</span></div>;

const integer = z.int().nonnegative();
const decimal = z.union([z.string(), z.number()]).nullable();
const compositionSchema = z.looseObject({
  plan: z.looseObject({ areas: z.looseObject({ building_footprint_m2: decimal }) }),
  scenario: z.looseObject({
    price_rows: z.tuple([z.looseObject({ price_krw: integer, row_id: z.string().optional() })], z.unknown()),
    construction_rate_krw_m2: decimal,
  }),
  finance: z.looseObject({
    loan: z.looseObject({ annual_rate_bps: z.looseObject({ value: integer.nullable() }).nullish() }),
  }),
});

export function compositionInputs(request: ReviewRequest) {
  const result = compositionSchema.safeParse(request);
  return result.success ? result.data : null;
}

const projectFinance = z.looseObject({
  scenario: z.looseObject({ construction_rate_krw_m2: decimal }),
  finance: z.looseObject({ loan: z.looseObject({ annual_rate_bps: z.looseObject({ value: integer.nullable() }).nullish() }) }),
});

export function updateInterestAssumption(original: { value: number | null; [key: string]: unknown } | null | undefined, value: number | null) {
  if (original && original.value === value) return original;
  const base = original ? Object.fromEntries(Object.entries(original).filter(([key]) => key !== 'source_ref')) : { unit: 'bps_per_year' };
  return { ...base,
    value, as_of: new Date().toISOString().slice(0,10), status: value === null ? 'unknown' : 'assumed',
    note: value === null ? 'Unavailable.' : 'User-entered annual rate assumption.' };
}

function parseEvidenceNote(note: unknown): Record<string, unknown> | null {
  if (typeof note !== 'string' || !note.trim().startsWith('{')) return null;
  try {
    const parsed = JSON.parse(note);
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed as Record<string, unknown> : null;
  } catch {
    return null;
  }
}

function benchmarkCostLabel(key: unknown, percentile: unknown, classification: unknown) {
  const region = ({ seoul: '서울', non_seoul: '서울 외 지역', nationwide: '전국' } as Record<string, string>)[String(key)] ?? '';
  const statistic = percentile === 'p50' ? '중앙값' : percentile === 'p75' ? '75백분위수' : '벤치마크';
  return [region, '공사비', statistic].filter(Boolean).join(' ') + (classification === 'reference_only' ? ' (참고용)' : '');
}

function constructionProvenanceSummary(
  request: ReviewRequest,
  baseConstruction: Record<string, unknown> | undefined,
  explicitCost: boolean,
  appliedCost: string | number | null,
) {
  if (!explicitCost && appliedCost === null) {
    return { kindLabel: '미입력', sourceLabel: '공사비 단가 또는 총액이 아직 연결되지 않았습니다.' };
  }
  const p33 = request.p33_construction_total as Record<string, unknown> | null | undefined;
  const benchCost = (request.construction_benchmark as { cost?: Record<string, unknown> } | null | undefined)?.cost;
  const noteObj = parseEvidenceNote(p33?.note ?? baseConstruction?.note);
  const status = String(p33?.status ?? baseConstruction?.status ?? 'assumed');
  const sourceRef = String(p33?.source_ref ?? baseConstruction?.source_ref ?? '');
  const asOf = String(p33?.as_of ?? baseConstruction?.as_of ?? '');

  if (explicitCost) {
    const statusLabel = status === 'observed' ? '직접 관측 총액' : status === 'derived' ? '파생 합계 총액' : '사용자 총액 가정';
    return {
      kindLabel: (noteObj?.classification === 'direct_contract_evidence' || (noteObj?.confirmation === 'user' && noteObj?.document_id)) ? `도급계약 공시 (${statusLabel})` : statusLabel,
      sourceLabel: [noteObj?.document_id ? String(noteObj.document_id) : null, asOf || null, sourceRef || null].filter(Boolean).join(' · '),
    };
  }
  if (benchCost) {
    return {
      kindLabel: benchmarkCostLabel(benchCost.selected_key, benchCost.percentile, benchCost.classification),
      sourceLabel: '',
      benchmark: { sample: typeof benchCost.sample_n === 'number' ? `${benchCost.sample_n.toLocaleString('ko-KR')}건` : '—', date: typeof benchCost.reference_month === 'string' && benchCost.reference_month ? benchCost.reference_month : '—' },
    };
  }
  if (noteObj?.classification === 'direct_unit_rate_evidence' || (noteObj?.original_unit && noteObj?.converted_rate_krw_m2)) {
    const orig = noteObj.original_value && noteObj.original_unit
      ? `${groupNumber(String(noteObj.original_value))} ${String(noteObj.original_unit)} → ㎡ 환산`
      : null;
    return {
      kindLabel: `계약 공시 단가 (${status === 'assumed' ? '가정' : status === 'derived' ? '환산' : status === 'observed' ? '관측' : '미확인'})`,
      sourceLabel: [orig, noteObj.document_id ? String(noteObj.document_id) : null, asOf || null].filter(Boolean).join(' · '),
    };
  }
  if (sourceRef && sourceRef !== 'user-input-construction' && sourceRef !== 'catalog-only') {
    return { kindLabel: '사업지 근거 단가 가정', sourceLabel: [asOf || null, sourceRef].filter(Boolean).join(' · ') };
  }
  return { kindLabel: '직접 입력', sourceLabel: asOf || '직접 입력' };
}

function constructionEvidenceView(request: ReviewRequest) {
  const appliedCost = projectFinance.safeParse(request).data?.scenario.construction_rate_krw_m2 ?? null;
  const p33Total = request.p33_construction_total as { value?: string | number; status?: string } | null | undefined;
  const explicitCost = !!p33Total;
  const plan = request.plan as Record<string, any>;
  const observedGfa = (plan.areas?.observed_total_gfa_m2 ?? plan.areas?.assumed_total_gfa_m2) as string | null | undefined;
  const baseConstruction = (request.budget?.base_evidence as Record<string, Record<string, unknown> | undefined> | undefined)?.construction;
  const existingFinanceScope = (request.semantic_scope as { cost_finance?: { construction?: { includes_finance?: unknown } } } | undefined)?.cost_finance?.construction?.includes_finance;
  const provenance = constructionProvenanceSummary(request, baseConstruction, explicitCost, appliedCost);
  return { appliedCost, p33Total, explicitCost, plan, observedGfa, baseConstruction, existingFinanceScope, provenance };
}

function ConstructionProvenance({ request, label }: { request: ReviewRequest; label: string }) {
  const { appliedCost, p33Total, explicitCost, plan, observedGfa, baseConstruction, existingFinanceScope, provenance } = constructionEvidenceView(request);
  return <details className="pf-construction-provenance" aria-label={label}>
        <summary className="muted">{label} · {provenance.kindLabel}</summary>
        <div className="pf-provenance-compact muted">
          {provenance.benchmark && <p>{provenance.benchmark.sample} · {provenance.benchmark.date}</p>}
          {explicitCost && p33Total?.value != null && <p>적용 총액 {groupNumber(String(p33Total.value))}원</p>}
          {provenance.sourceLabel && <p>{provenance.sourceLabel}</p>}
          {(appliedCost !== null || explicitCost) && <p>
            {!explicitCost && <>{plan.construction_basis === 'total_gfa_m2' ? `${(parseEvidenceNote(baseConstruction?.note)?.area_basis === 'total_gfa_m2' || parseEvidenceNote(baseConstruction?.note)?.area_basis_assumption === 'total_gfa_confirmed') ? '총연면적 기준' : '총연면적 기준 (가정)'}${observedGfa ? ` · ${groupNumber(observedGfa)}㎡` : ''}` : plan.construction_basis_area_m2 ? `지정면적 ${groupNumber(String(plan.construction_basis_area_m2))}㎡` : '기준면적 미지정'} · </>}
            {baseConstruction?.vat_basis === 'excluded' && existingFinanceScope === false ? '부가세 및 금융비용 별도' : `부가세 ${baseConstruction?.vat_basis === 'excluded' ? '별도' : baseConstruction?.vat_basis === 'included' ? '포함' : '미확인'} · 금융비용 ${existingFinanceScope === false ? '별도' : existingFinanceScope === true ? '포함' : '미확인'}`}
          </p>}
        </div>
  </details>;

}

export function ProjectFinanceInputs({ session, project, benchmark, busy, blocked, onDraftChange, onCalculate, onEdit, onApplyBenchmark, formId, baseline, externalSubmit }: {
  session: Session; project?: ProjectReview; benchmark?: BenchmarkRecommendation | null;
  busy: boolean; blocked: boolean; formId?: string; baseline?: ReviewRequest | null; externalSubmit?: boolean;
  onDraftChange: (value: CompositionDraft) => void;
  onCalculate: (request: ReviewRequest, changed: boolean) => void;
  onEdit?: (request: ReviewRequest) => void;
  onApplyBenchmark?: (percentile: 'p50' | 'p75') => void;
}) {
  const request = session.view.request;
  const current = projectFinance.safeParse(request).data;
  const [explicitAreaDraft, setExplicitAreaDraft] = useState('');
  const localGfaHelpId = useId();
  if (!current) return <p>자금조달 조건 입력을 불러올 수 없습니다.</p>;
  const appliedCost = current.scenario.construction_rate_krw_m2;
  const p33Total = request.p33_construction_total as { value?: string | number; status?: string } | null | undefined;
  const explicitCost = !!p33Total;
  const appliedRate = current.finance.loan.annual_rate_bps?.value ?? null;
  const plan = request.plan as Record<string, any>;
  const observedGfa = (plan.areas?.observed_total_gfa_m2 ?? plan.areas?.assumed_total_gfa_m2) as string | null | undefined;
  const missingBasisArea = !explicitCost && plan.construction_basis === 'explicit' && !plan.construction_basis_area_m2;
  const missingTotalGfaForBasis = !explicitCost && plan.construction_basis === 'total_gfa_m2' && !observedGfa;
  const baseConstruction = (request.budget?.base_evidence as Record<string, Record<string, unknown> | undefined> | undefined)?.construction;
  const constructionVatUnknown = !baseConstruction?.vat_basis || baseConstruction.vat_basis === 'unknown';
  const existingFinanceScope = (request.semantic_scope as { cost_finance?: { construction?: { includes_finance?: unknown } } } | undefined)?.cost_finance?.construction?.includes_finance;
  const constructionFinanceUnknown = typeof existingFinanceScope !== 'boolean';
  const observedConstruction = (request as unknown as { construction_observed_evidence?: Record<string, unknown> }).construction_observed_evidence;
  const inlineBusy = busy || blocked;
  function read(form: HTMLFormElement) {
    const cost = form.elements.namedItem('cost') as HTMLInputElement;
    const values = { cost: rawNumber(cost.value) || null };
    return { values, valid: numericValid(cost.value,{decimals:3}) && cost.validity.valid &&
      (values.cost === null || Number.isFinite(Number(rawNumber(cost.value)))),
      dirty: (values.cost === null) !== (appliedCost === null) ||
        Number(values.cost) !== Number(appliedCost) };
  }
  const base = projectFinance.safeParse(baseline).data;
  const baseTotal = (baseline?.p33_construction_total as { value?: string | number } | null | undefined)?.value ?? null;
  const baselineHasCost = baseTotal != null || base?.scenario.construction_rate_krw_m2 != null;
  const evidenceSignature = (input: ReviewRequest) => {
    const view = constructionEvidenceView(input);
    return JSON.stringify([view.provenance, view.explicitCost, view.plan.construction_basis, view.plan.construction_basis_area_m2, view.baseConstruction?.vat_basis, view.existingFinanceScope]);
  };
  const differentCostEvidence = !!baseline && evidenceSignature(baseline) !== evidenceSignature(request);
  return <form id={formId} onInput={event => {
    const draft = read(event.currentTarget);
    onDraftChange({ dirty: draft.dirty || !draft.valid, valid: draft.valid });
  }} onSubmit={event => {
    event.preventDefault();
    const { values, valid, dirty } = read(event.currentTarget);
    if (blocked || !valid) return;
    const next = dirty
      ? applyConstructionRateInput(request, {
          rate: values.cost,
          sourceRef: 'user-input-construction',
          note: '사용자가 직접공사비 단가 가정을 입력했습니다.',
        })
      : request;
    onCalculate(next, dirty);
  }}>
    <fieldset disabled={busy}>
      <legend>대안 사업비 가정</legend>
      <div className="pf-condition-grid">
        <ConditionHead/>
        <ConditionRow label="공사비 단가 (원/㎡)" baseline={base?.scenario.construction_rate_krw_m2} value={appliedCost}><GroupedNumberInput aria-label="공사비 단가 (원/㎡)" name="cost" min={0} decimals={3} disabled={explicitCost} defaultValue={appliedCost ?? ''}/></ConditionRow>
        {(explicitCost || baseTotal != null) && <ConditionRow label="공사비 총액 (원)" baseline={baseTotal} value={p33Total?.value ?? null}><span className="pf-condition-base">{formatBaseline(p33Total?.value)}</span></ConditionRow>}
      </div>
      {baseline && baselineHasCost ? <ConstructionProvenance request={baseline} label="기준안 근거" /> : null}
      {(!baselineHasCost || differentCostEvidence) && <ConstructionProvenance request={request} label="대안 근거" />}
      {observedConstruction && <div className="pf-construction-provenance" aria-label="보존된 원천 공사비 관측 근거">
        <p className="muted"><strong>원천 관측 근거(계산 가정과 별도 보존)</strong> · 상태 {String(observedConstruction.status ?? '미확인')} · 출처 {String(observedConstruction.source_ref ?? '미확인')} · 기준일 {String(observedConstruction.as_of ?? '미확인')} · VAT {String(observedConstruction.vat_basis ?? 'unknown')}</p>
        <p className="muted">위 관측값의 확인 상태는 사용자 VAT·면적·금융비 가정 채택으로 확정되지 않습니다. 적용 가정과 원천은 서로 다른 정보입니다.</p>
      </div>}
      {!explicitCost && appliedCost === null && <div className="pf-inline-confirm">
        <p className="muted">공사비 단가가 입력되지 않았습니다. 위 입력란에 단가를 입력하거나 상세 조건에서 근거를 선택하세요.</p>
        {onApplyBenchmark && benchmark?.cost.classification === 'supported_benchmark' && benchmark.cost.unit_rate_p50_krw_m2 != null && (
          <Button disabled={inlineBusy} onClick={() => onApplyBenchmark('p50')}>
            {benchmarkCostLabel(benchmark.cost.selected_key, 'p50', benchmark.cost.classification)} 적용 ({groupNumber(benchmark.cost.unit_rate_p50_krw_m2)}원/㎡)
          </Button>
        )}
      </div>}
      {missingTotalGfaForBasis && <div className="pf-inline-confirm" aria-label="총연면적 확인 필요" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginBottom: 10 }}>
        <style>{`
        .pf-gfa-help > .pf-gfa-help-text { display:none; position:absolute; top:calc(100% + 6px); left:0; z-index:20; width:max-content; max-width:min(280px,70vw); padding:9px 12px; background:#fff; color:#5f5e56; border:1px solid #dedbd5; border-radius:6px; box-shadow:0 4px 12px #26251e15; font-size:12px; font-weight:400; line-height:1.6; white-space:normal; }
        .pf-gfa-help:hover > .pf-gfa-help-text, .pf-gfa-help:focus > .pf-gfa-help-text { display:block; }
      `}</style>
        <span className="pf-gfa-help" tabIndex={0} aria-describedby={formId ? formId + '-gfa-help' : localGfaHelpId} style={{ position: 'relative', cursor: 'help' }}>
          <strong>총연면적 미입력</strong>
          <span id={formId ? formId + '-gfa-help' : localGfaHelpId} role="tooltip" className="pf-gfa-help-text">총연면적은 각 층의 바닥면적 합계입니다. 현재 공사비 단가를 곱해 직접공사비를 산정하는 데 필요합니다.</span>
        </span> <a className="cv-link-button" style={{ border: 0, background: 'transparent', whiteSpace: 'nowrap', textDecoration: 'none', color: 'inherit', font: 'inherit', fontWeight: 600, padding: '8px 12px' }} href="#/spatial">입력하기 <span aria-hidden="true">→</span></a>
      </div>}
      {missingBasisArea && <div className="pf-inline-confirm" aria-label="공사비 기준면적 확인">
        <p className="muted">공사비 기준면적이 지정되지 않아 직접공사비(C)가 산정되지 않습니다. 계약 기준면적이 불명확할 경우 공시 총연면적을 명시적 가정으로 채택하거나 직접 면적을 입력하세요.{observedGfa ? ` (공시 총연면적 ${groupNumber(observedGfa)}㎡)` : ''}</p>
        {onEdit && <div className="actions">
          {observedGfa && <Button disabled={inlineBusy} onClick={() => onEdit(applyConstructionRateInput(request, {
            basis: 'total_gfa_m2',
            basisAreaM2: null,
            preserveIncludesFinance: true,
          }))}>공시 총연면적({groupNumber(observedGfa)}㎡)을 기준면적으로 확인 적용</Button>}
          <label>직접 면적(㎡) <input type="text" inputMode="decimal" aria-label="직접 공사비 기준면적(㎡)" value={explicitAreaDraft}
            onChange={e => setExplicitAreaDraft(e.target.value)} placeholder="예: 147240.4031" /></label>
          <Button disabled={inlineBusy || !/^\d{1,16}(\.\d{1,8})?$/.test(explicitAreaDraft.trim()) || Number(explicitAreaDraft.trim()) <= 0}
            onClick={() => onEdit(applyConstructionRateInput(request, {
              basis: 'explicit',
              basisAreaM2: explicitAreaDraft.trim(),
              preserveIncludesFinance: true,
            }))}>입력 면적 적용</Button>
        </div>}
      </div>}
      {(appliedCost !== null || explicitCost) && (constructionVatUnknown || constructionFinanceUnknown) && <div className="pf-inline-confirm" aria-label="공사비 VAT 및 금융비 포함 여부 확인">
        <p className="muted">직접공사비의 {constructionVatUnknown && constructionFinanceUnknown ? 'VAT 기준과 금융비 포함 여부' : constructionVatUnknown ? 'VAT 기준' : '금융비 포함 여부'}가 미확인입니다. 아래에서 직접 확인해야 직접공사비 합계가 산정됩니다.</p>
        {onEdit && <div className="actions">
          {constructionVatUnknown && <>
            <Button disabled={inlineBusy} onClick={() => onEdit(applyConstructionRateInput(request, {
              vatBasis: 'excluded',
              preserveIncludesFinance: true,
            }))}>부가세 별도(excluded) 확인</Button>
            <Button disabled={inlineBusy} onClick={() => onEdit(applyConstructionRateInput(request, {
              vatBasis: 'included',
              preserveIncludesFinance: true,
            }))}>부가세 포함(included) 확인</Button>
          </>}
          {constructionFinanceUnknown && <Button disabled={inlineBusy} onClick={() => onEdit(applyConstructionRateInput(request, {
            includesFinance: false,
            preserveIncludesFinance: false,
          }))}>금융비용 별도(미포함) 확인</Button>}
        </div>}
      </div>}
      {appliedRate !== null && <p className="muted">참고 저장 연 금리 {groupNumber(appliedRate)} bps (현재 모형 계산 미반영 · 이자는 월별 일정에서만 반영)</p>}
      {explicitCost && <p>총액 가정이 적용 중입니다.{!project && ' 아래 공사비 산정 기준에서 단가 방식으로 변경할 수 있습니다.'}</p>}
      {!externalSubmit && <Button kind="primary" type="submit" disabled={blocked} loading={busy} loadingLabel="재계산 중…">재계산</Button>}
    </fieldset>
  </form>;
}

const fields = [
  { name: 'price', label: '일반분양 단가 (원/세대)', step: '1' },
  { name: 'cost', label: '공사비 단가 (원/㎡)', step: '0.001' },
  { name: 'footprint', label: '기준 건축면적 가정 (㎡)', step: '0.1' },
] as const;

export type CompositionDraft = {
  valid: boolean;
  dirty: boolean;
};

export function Composition({ session, busy, formId, footprint, onFootprint, onDraftChange, onEdit, onUndo, recalculate = false, recalculateDisabled = false, baseline, externalSubmit, onOpenPriceRows }: {
  /** 복수 가격 행의 행별 편집(상세 조건 → 일반분양 주택형별 가격)을 연다. */
  onOpenPriceRows?: () => void;
  baseline?: ReviewRequest | null;
  externalSubmit?: boolean;
  recalculate?: boolean;
  recalculateDisabled?: boolean;
  session: Session;
  busy: boolean;
  formId?: string;
  footprint: string;
  onFootprint: (value: string) => void;
  onDraftChange?: (draft: CompositionDraft) => void;
  onEdit: (request: ReviewRequest, recalculate: boolean) => void;
  onUndo: () => void;
}) {
  const errorId = useId();
  const request = session.view.request;
  const current = compositionInputs(request);
  if (!current) return <p className="bad">조건 입력 형식 미지원 · 미산정</p>;
  const values = {
    price: current.scenario.price_rows[0].price_krw,
    cost: current.scenario.construction_rate_krw_m2,
  };

  const base = baseline ? compositionInputs(baseline) : null;
  const baseValues = {price: base?.scenario.price_rows[0].price_krw, cost: base?.scenario.construction_rate_krw_m2, footprint: base?.plan.areas.building_footprint_m2};
  const adoption = priceAdoptionFor(request, current.scenario.price_rows[0].row_id);
  const approved = z.object({ row_id: z.string(), price_krw: integer, approval_ref: z.string().min(1) })
    .safeParse(adoption).data;
  const priceAdopted = approved && approved.row_id === current.scenario.price_rows[0].row_id && approved.price_krw === values.price;
  const selectedMarket = z.object({ row_id: z.string(), price_krw: integer,
    method: z.literal('user_assumption_with_market_observation'),
    observation: z.object({ id: z.string(), date: z.string() }),
  }).safeParse(adoption).data;
  const marketAssumed = selectedMarket && selectedMarket.row_id === current.scenario.price_rows[0].row_id
    && selectedMarket.price_krw === values.price;
  const invalidFootprint = footprint !== '' && !validFootprint(footprint);

  return <form id={formId} key={session.event_version} onSubmit={event => {
    event.preventDefault();
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    if (recalculateDisabled && submitter?.hasAttribute('data-recalculate')) return;
    const form = new FormData(event.currentTarget);
    const price = rawNumber(String(form.get('price') ?? ''));
    const cost = rawNumber(String(form.get('cost') ?? ''));
    const footprint = rawNumber(String(form.get('footprint') ?? ''));
    if (!validFootprint(footprint) || !numericValid(footprint,{required:true,min:0.1,decimals:1}) ||
        !numericValid(price,{required:true}) || !numericValid(cost,{required:true,decimals:3})) {
      const priceInput = event.currentTarget.elements.namedItem('price');
      if (priceInput instanceof HTMLInputElement) {
        priceInput.setCustomValidity('유효한 입력이 필요합니다.');
        priceInput.reportValidity();
      }
      return;
    }

    const costChanged = values.cost === null || Number(cost) !== Number(values.cost);
    const baseEdited = costChanged
      ? applyConstructionRateInput(request, {
          rate: cost,
          sourceRef: 'user-input-construction',
          note: '사용자가 직접공사비 단가 가정을 입력했습니다.',
        })
      : request;
    const edited = {
      ...baseEdited,
      plan: { ...baseEdited.plan, areas: { ...(baseEdited.plan.areas as Record<string, unknown>), building_footprint_m2: footprint } },
      scenario: {
        ...baseEdited.scenario,
        price_rows: [{ ...current.scenario.price_rows[0], price_krw: Number(price) }, ...current.scenario.price_rows.slice(1)],
      },
    };
    onEdit(edited, submitter?.hasAttribute('data-recalculate') === true);
  }} onInput={event => {
    const controls = (['price', 'cost'] as const).map(name =>
      ({ name, input: event.currentTarget.elements.namedItem(name) as HTMLInputElement }));
    const [price] = controls;
    price.input.setCustomValidity('');
    onDraftChange?.({
      valid: controls.every(({ input,name }) => input.validity.valid && numericValid(input.value,{required:true,decimals:name==='cost'?3:0})),
      dirty: controls.some(({ input, name }) => {
        const applied = values[name];
        if (applied == null) return input.value !== '' || input.validity.badInput;
        return input.value === '' || Number(rawNumber(input.value)) !== Number(applied);
      }),
    });
  }}>
    <fieldset disabled={busy}>
      <legend>대안 사업비 조건</legend>
      <p className="cv-input-provenance">{priceAdopted
        ? <>첫 일반분양 단가 · 채택한 시장 근거 {approved.approval_ref}. 단가를 직접 바꾸면 새 가정으로 계산합니다.</>
        : marketAssumed ? <>첫 일반분양 단가 · 사용자 가정 · 참고 거래 {selectedMarket.observation.date} ({selectedMarket.observation.id}).</>
        : '아래 단가는 검토용 가정입니다. 사업지의 관측 가격이나 금융 일정은 별도로 확인하세요.'}
        {current.scenario.price_rows.length > 1 && <> 일반분양 가격 행이 {current.scenario.price_rows.length}개입니다. 이 단가는 첫 번째 행의 값이며 전체 일반분양 가격이 아닙니다. 행별 가격은 상세 조건의 '일반분양 주택형별 가격'에서 편집하세요.
          {onOpenPriceRows && <> <button type="button" onClick={onOpenPriceRows}>행별 가격 편집</button></>}</>}</p>
      <div className="pf-condition-grid"><ConditionHead/>{fields.map(({name,label}) => <ConditionRow key={name} label={label} baseline={baseValues[name]} value={name==='footprint'?footprint:values[name]}>
        {name === 'footprint' ? <GroupedNumberInput aria-label={label} name={name} min={0.1} decimals={1} required value={footprint}
            onRawChange={onFootprint} aria-invalid={invalidFootprint || undefined} aria-describedby={invalidFootprint ? errorId : undefined} />
          : <GroupedNumberInput aria-label={label} name={name} min={0} decimals={name==='cost'?3:0} required defaultValue={values[name] ?? ''}/>}
      </ConditionRow>)}</div>
      {invalidFootprint && <p id={errorId} className="bad field-error" role="alert">건축면적을 0㎡보다 크게 입력하세요.</p>}
      <div className="actions">
        {!externalSubmit && <Button kind="primary" type="submit" disabled={recalculateDisabled} data-recalculate={recalculate ? true : undefined} loading={busy} loadingLabel={recalculate ? '재계산 중…' : '적용 중…'}>{recalculate ? '재계산' : '조건 적용'}</Button>}
        <Button onClick={onUndo}>되돌리기</Button>
      </div>
    </fieldset>
  </form>;
}
