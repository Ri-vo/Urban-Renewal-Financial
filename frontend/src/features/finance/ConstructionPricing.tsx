import { useDraftSnapshot, type DraftProps } from './editor-drafts';
import { GroupedNumberInput, groupNumber, numericValid } from './GroupedNumberInput';
import { ConditionHead, ConditionRow, ConstructionProvenance, constructionEvidenceView, compositionInputs } from './FinanceAssumptionForm';
import { developmentDraft, farSubtotalAssumption } from '../spatial-studio/development-draft';
import { validFootprint } from '../spatial-studio/studio-model';
import { useEffect, useRef, useState } from 'react';
import type { ProjectReview, RedevelopmentObservation, ReviewRequest } from '../../contracts';
import { ConstructionObservation } from './RetainedConstructionEvidence';
import { evidenceUrl } from '../evidence/evidence-reader';
import {
  applyConstructionRateInput,
  applyConstructionTotalInput,
  pyeongRateToKrwPerM2,
} from './construction-input';
import {
  classificationLabels,
  formatBenchmarkWarning,
  type BenchmarkRecommendation,
} from './construction-benchmark-contract';

function retainedTotals(project: ProjectReview | undefined): RedevelopmentObservation[] {
  return (project?.external_evidence?.contracts ?? []).flatMap(contract => {
    const row = contract.observation;
    const whole = row.total_amount_krw;
    const derived = row.derived_total_amount_krw;
    const isDerived = whole == null && derived != null && row.participation_ratio != null && !!row.contractor_share_evidence;
    const value = isDerived ? derived : whole;
    const url = typeof row.public_disclosure_url === 'string' ? evidenceUrl(row.public_disclosure_url) : undefined;
    const reference = typeof row.contract_date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(row.contract_date)
      ? row.contract_date : contract.publication_date;
    if (!['verified', 'supported', 'candidate'].includes(contract.relationship ?? '') ||
        !['disclosure_available', 'observed'].includes(contract.status) ||
        row.is_latest_valid === false ||
        !['initial', 'corrected', 'amendment'].includes(String(row.classification)) ||
        (typeof value !== 'string' && typeof value !== 'number') ||
        !url || !reference || (row.vat_basis !== 'included' && row.vat_basis !== 'excluded')) return [];
    const pct = isDerived ? Math.round(Number(row.participation_ratio) * 10000) / 100 : undefined;
    return [{
      field: 'construction_contract',
      label: isDerived ? `공시 지분(${pct}%) 역산 전체 계약액` : '공시 전체 계약액',
      value, unit: '원',
      document_id: contract.receipt_no ?? contract.record_id, edition: contract.edition,
      reference_date: reference, source_url: url, source_sha256: contract.source_sha256,
      scope: isDerived ? `지분율(${pct}%) 역산 전체 계약 범위 (${contract.relationship})` : `공시된 전체 계약 범위 (${contract.relationship})`,
      verification: isDerived ? 'derived' : 'reviewed',
      kind: isDerived ? 'derived' : (row.classification === 'initial' ? 'initial_contract' : 'contract_amendment'),
      classification: isDerived ? 'initial_consortium_total' : 'disclosed_whole_contract',
      vat_basis: row.vat_basis,
    }];
  });
}

interface UnitRateSource {
  field: 'construction_contract' | 'construction_cost_amendment';
  label: string;
  value: string;
  unit: '원/평' | '원/㎡';
  version: string;
  referenceDate: string;
  sourceUrl: string;
  status: 'observed' | 'derived';
  classification?: string | null;
  is_latest_valid?: boolean | null;
  area_basis?: string | null;
}

const financeStatusLabels: Record<UnitRateSource['status'], string> = {
  observed: '기록 관측치',
  derived: '산출치',
};

function isExcludedConstructionObs(obs: {
  classification?: string | null;
  is_latest_valid?: boolean | null;
  status?: string | null;
}): boolean {
  return (
    obs.classification === 'prior' ||
    obs.classification === 'termination' ||
    obs.classification === 'superseded' ||
    obs.is_latest_valid === false ||
    obs.status === 'estimate' ||
    obs.status === 'invalid' ||
    obs.status === 'superseded'
  );
}

function financeUnitRates(project: ProjectReview | undefined): UnitRateSource[] {
  const excludedKeys = new Set(
    (project?.observations ?? [])
      .filter(obs => isExcludedConstructionObs(obs))
      .map(obs => `${obs.source_url}::${obs.value}::${obs.unit}`),
  );
  const existingKeys = new Set(
    (project?.observations ?? []).map(obs => `${obs.source_url}::${obs.value}::${obs.unit}`),
  );
  return (project?.finance ?? []).flatMap(row => {
    const raw = String(row.value ?? '').trim();
    const field = row.field;
    const fieldOk = field === 'construction_contract' || field === 'construction_cost_amendment';
    if (
      !fieldOk ||
      (row.unit !== '원/평' && row.unit !== '원/㎡') ||
      (row.status !== 'observed' && row.status !== 'derived') ||
      isExcludedConstructionObs(row) ||
      !/^\d{1,12}(\.\d{1,6})?$/.test(raw) ||
      Number(raw) <= 0 ||
      !row.date ||
      !row.url
    ) {
      return [];
    }
    const dedupeKey = `${row.url}::${row.value}::${row.unit}`;
    if (existingKeys.has(dedupeKey) || excludedKeys.has(dedupeKey)) return [];
    existingKeys.add(dedupeKey);
    return [{
      field,
      label: row.label,
      value: raw,
      unit: row.unit,
      version: row.version || row.date,
      referenceDate: row.date,
      sourceUrl: row.url,
      status: row.status,
      classification: row.classification,
      is_latest_valid: row.is_latest_valid,
      area_basis: row.area_basis,
    }];
  });
}

function explicitConstructionAmount(item: RedevelopmentObservation) {
  if (isExcludedConstructionObs(item)) return null;
  const raw = String(item.value), amount = Number(raw);
  const wholeContract = item.classification === 'disclosed_whole_contract' ||
    (item.kind === 'derived' && item.classification === 'initial_consortium_total');
  if (item.field !== 'construction_contract' || !wholeContract || item.participation_pct != null ||
      item.unit !== '원' || !item.vat_basis || item.vat_basis === 'unknown' || !item.reference_date ||
      !/^\d+$/.test(raw) || !Number.isSafeInteger(amount)) return null;
  return amount;
}

export function adoptConstructionReference(request: ReviewRequest, item: RedevelopmentObservation): ReviewRequest {
  const amount = explicitConstructionAmount(item);
  if (amount == null) throw Error('호환되는 공시 총액이 아닙니다.');
  return applyConstructionTotalInput(request, {
    totalKrw: amount,
    vatBasis: item.vat_basis!,
    includesFinance: null,
    preserveIncludesFinance: false,
    isSourceAdoption: true,
    sourceRef: item.source_url,
    asOf: item.reference_date ?? undefined,
    note: JSON.stringify({
      confirmation: 'user',
      document_id: item.document_id,
      edition: item.edition,
      kind: item.kind,
      scope: item.scope,
      unit: item.unit,
      vat_basis: item.vat_basis,
      source_sha256: item.source_sha256,
      source_refs: item.source_refs ?? [],
    }),
    evidenceNote: `${item.label} (${item.edition}) 총액 가정 채택`,
  });
}

export function eligibleConstructionUnitRate(item: {
  field?: string | null;
  classification?: string | null;
  is_latest_valid?: boolean | null;
  status?: string | null;
  value: string | number;
  unit: string;
  reference_date?: string | null;
  referenceDate?: string | null;
  date?: string | null;
  source_url?: string;
  sourceUrl?: string;
}): boolean {
  const raw = String(item.value).trim();
  const validNum = /^\d{1,12}(\.\d{1,6})?$/.test(raw) && Number(raw) > 0;
  const fieldOk = item.field === 'construction_contract' || item.field === 'construction_cost_amendment';
  return (
    fieldOk &&
    !isExcludedConstructionObs(item) &&
    (item.unit === '원/평' || item.unit === '원/㎡') &&
    validNum &&
    Boolean(item.reference_date ?? item.referenceDate ?? item.date) &&
    Boolean(item.source_url ?? item.sourceUrl ?? (item as { url?: string }).url)
  );
}

export function adoptConstructionUnitRate(
  request: ReviewRequest,
  item: RedevelopmentObservation | UnitRateSource,
  declared?: {
    vatBasis?: 'included' | 'excluded' | 'not_applicable' | 'unknown';
    includesFinance?: boolean | null;
    basis?: 'total_gfa_m2' | 'explicit';
    basisAreaM2?: string | null;
  },
): ReviewRequest {
  const isObs = 'document_id' in item;
  const raw = String(item.value).trim();
  const sourceUrl = isObs ? item.source_url : item.sourceUrl;
  const refDate = isObs ? item.reference_date : item.referenceDate;
  if (!eligibleConstructionUnitRate(item)) throw Error('호환되는 공사비 단가 관측이 아닙니다.');
  const convertedRate = item.unit === '원/평' ? pyeongRateToKrwPerM2(raw) : raw;
  const sourceVat = isObs && (item.vat_basis === 'included' || item.vat_basis === 'excluded') ? item.vat_basis : 'unknown';
  const vatBasis = declared?.vatBasis ?? sourceVat;
  const areaBasis = item.area_basis || 'unknown';
  const compatibleBasis = ['total_gfa_m2', 'explicit_or_total_gfa_required', 'unknown'].includes(areaBasis);
  // Preserve an explicit area; an incompatible source must never inherit an active total-GFA basis.
  const existingExplicitArea = request.plan.construction_basis === 'explicit' && request.plan.construction_basis_area_m2 != null;
  const basis = !compatibleBasis
    ? 'explicit'
    : declared?.basis ?? (existingExplicitArea ? 'explicit' : 'total_gfa_m2');
  const basisAreaM2 = !compatibleBasis && declared?.basis !== 'explicit' && !existingExplicitArea
    ? null
    : declared?.basisAreaM2;
  const areaBasisAssumption = basis === 'total_gfa_m2'
    ? (areaBasis === 'total_gfa_m2' ? 'total_gfa_confirmed' : 'preliminary_total_gfa')
    : (compatibleBasis ? 'explicit_area' : 'incompatible_basis');
  return applyConstructionRateInput(request, {
    rate: convertedRate,
    vatBasis,
    includesFinance: declared?.includesFinance ?? null,
    preserveIncludesFinance: false,
    isSourceAdoption: true,
    basis,
    basisAreaM2,
    sourceRef: sourceUrl,
    asOf: refDate ?? undefined,
    note: JSON.stringify({
      label: item.label,
      field: item.field,
      source_status: isObs ? item.kind : item.status,
      ...(isObs ? { document_id: item.document_id, edition: item.edition } : { version: item.version }),
      original_value: item.value,
      original_unit: item.unit,
      converted_unit: 'KRW/m2',
      converted_rate_krw_m2: convertedRate,
      reference_date: refDate,
      vat_basis_source: isObs ? (item.vat_basis ?? 'unknown') : 'unknown',
      area_basis: areaBasis,
      area_basis_assumption: areaBasisAssumption,
    }),
  });
}

export function ConstructionCostReference({ benchmark }: {
  benchmark?: BenchmarkRecommendation | null;
}) {
  const cost = benchmark?.cost;
  const visibleWarnings = (cost?.warnings ?? []).filter(w => w !== 'total_gfa_m2_required_for_direct_construction_cost_krw');
  const regionLabel = ({ seoul: '서울 지역', non_seoul: '비서울 지역', nationwide: '전국' } as Record<string, string>)[cost?.selected_key ?? ''] ?? (cost?.selected_key ? cost.selected_key : '지역');
  const formatRate = (rate: number | null | undefined) => rate == null ? '—' : rate.toLocaleString('ko-KR');
  const low = cost?.unit_rate_p25_krw_m2, mid = cost?.unit_rate_p50_krw_m2, high = cost?.unit_rate_p75_krw_m2;
  const rangePosition = low != null && mid != null && high != null && high > low && mid >= low && mid <= high ? 100 * (mid - low) / (high - low) : null;
  return <div className="pf-construction-pricing">{benchmark?.cost && <section className="pf-cost-reference" aria-label="지역 참고 단가">
      <div className="pf-cost-reference-head"><strong>{regionLabel} 참고 단가</strong><small>표본 {benchmark.cost.sample_n ?? '—'}건</small></div>
      {benchmark.cost.classification !== 'supported_benchmark' && <p className="pf-cost-meta">{classificationLabels[benchmark.cost.classification]}</p>}
      {benchmark.cost.classification === 'direct_contract_evidence' && <p>검증된 직접 도급계약 공시 근거가 존재하므로 벤치마크보다 우선 적용됩니다.</p>}
      {benchmark.cost.classification === 'insufficient_data' && <p className="bad">벤치마크 적용 차단: {benchmark.cost.reason ?? '지원하지 않는 사업유형 또는 입력 미비'}</p>}
      {(benchmark.cost.classification === 'supported_benchmark' || benchmark.cost.classification === 'reference_only') && <>
        <div className="pf-cost-hero">{benchmark.cost.p50_man_pyeong ?? '—'} <span>만원/평</span></div>
        <p className="pf-cost-meta">{formatRate(benchmark.cost.unit_rate_p50_krw_m2)} 원/㎡</p>
        {rangePosition !== null && <div className="pf-cost-range" aria-hidden="true"><span style={{left: rangePosition + '%'}}/></div>}
        <div className="pf-cost-percentiles">
          {([['25%', benchmark.cost.unit_rate_p25_krw_m2], ['50%', benchmark.cost.unit_rate_p50_krw_m2], ['75%', benchmark.cost.unit_rate_p75_krw_m2]] as const).map(([label, rate]) => <div key={label}><small>{label}</small><strong>{formatRate(rate)}</strong></div>)}
        </div>
        <p className="pf-cost-meta">단위: 원/㎡ · 기준 {benchmark.cost.reference_month ?? '미확인'}</p>
        <p className="pf-cost-meta">총연면적 기준 · 부가세 별도</p>
      </>}
      {visibleWarnings.length > 0 && <ul>{visibleWarnings.map(w => <li className={benchmark.cost.classification === 'reference_only' || benchmark.cost.classification === 'insufficient_data' ? 'bad' : 'muted'} key={w}>{formatBenchmarkWarning(w)}</li>)}</ul>}
    </section>}</div>;
}

export function ConstructionPricing({ savedDraft, onDraftState, request, currentRequest = request, disabled, onEdit, onDirtyChange, project, onAdoptReference, onOpenDevelopment, inline }: DraftProps<'pricing'> & {
  request: ReviewRequest; currentRequest?: ReviewRequest; disabled: boolean; onEdit: (request: ReviewRequest) => void;
  onDirtyChange?: (dirty: boolean) => void;
  project?: ProjectReview;
  onAdoptReference?: (request: ReviewRequest) => void;
  onOpenDevelopment?: () => void;
  inline?: {
    formId: string; baseline: ReviewRequest | null; blocked: boolean;
    onDraftChange: (draft: { dirty: boolean; valid: boolean }) => void;
    onCalculate: (request: ReviewRequest, changed: boolean) => void;
    legacyComposition?: boolean; onApplyBenchmark?: () => void;
    benchmarkLabel?: string;
  };
}) {
  const record = request.p33_construction_total;
  const explicit = !!record && typeof record === 'object' && 'value' in record;
  const [mode,setMode] = useState(savedDraft?.mode ?? (explicit ? 'total' : 'rate'));
  const original = String((explicit ? record.value : request.scenario.construction_rate_krw_m2) ?? '');
  const baseConstruction = (request.budget.base_evidence as Record<string, Record<string, unknown>>).construction;
  const initialVat = String(baseConstruction?.vat_basis ?? 'unknown');
  const existingCostScope = (request.semantic_scope as any)?.cost_finance?.construction;
  const initialFinance = typeof existingCostScope?.includes_finance === 'boolean'
    ? String(existingCostScope.includes_finance)
    : 'unknown';
  const plan = request.plan as Record<string, any>;
  const initialBasis = plan.construction_basis === 'total_gfa_m2' ? 'total_gfa_m2' : 'explicit';
  const initialBasisArea = String(plan.construction_basis_area_m2 ?? '');
  const observedGfa = plan.areas?.observed_total_gfa_m2 as string | null | undefined;
  const assumedGfa = plan.areas?.assumed_total_gfa_m2 as string | null | undefined;
  const availableTotalGfa = observedGfa ?? assumedGfa ?? null;
  const [value,setValue] = useState(savedDraft?.value ?? original);
  const [note,setNote] = useState(savedDraft?.note ?? '');
  const [vatBasis, setVatBasis] = useState(savedDraft?.vatBasis ?? initialVat);
  const [includesFinance, setIncludesFinance] = useState(savedDraft?.includesFinance ?? initialFinance);
  const [basisMode, setBasisMode] = useState<'total_gfa_m2' | 'explicit'>(savedDraft?.basisMode ?? initialBasis);
  const [basisArea, setBasisArea] = useState(savedDraft?.basisArea ?? initialBasisArea);
  const legacy = inline?.legacyComposition ? compositionInputs(request) : null;
  const initialPrice = String(legacy?.scenario.price_rows[0].price_krw ?? '');
  const initialFootprint = String(legacy?.plan.areas.building_footprint_m2 ?? '');
  const [price, setPrice] = useState(savedDraft?.price ?? initialPrice);
  const [footprint, setFootprint] = useState(savedDraft?.footprint ?? initialFootprint);
  const legacyDirty = !!legacy && (price !== initialPrice || footprint !== initialFootprint);
  const legacyValid = !legacy || (numericValid(price, { required: true }) && numericValid(footprint, { required: true, min: 0.1, decimals: 1 }) && validFootprint(footprint));
  const inlineBaseline = inline?.baseline;
  const baseTotal = (inlineBaseline?.p33_construction_total as { value?: string | number } | null | undefined)?.value;
  const baseRate = inlineBaseline?.scenario.construction_rate_krw_m2 as string | number | null | undefined;
  const baseComposition = inlineBaseline ? compositionInputs(inlineBaseline) : null;
  const baseHasCost = baseTotal != null || baseRate != null;
  const signature = (input: ReviewRequest) => { const v = constructionEvidenceView(input); return JSON.stringify([v.provenance, v.explicitCost, v.plan.construction_basis, v.plan.construction_basis_area_m2, v.baseConstruction?.vat_basis, v.existingFinanceScope]); };
  const lowerBoundGfa = mode === 'rate' && initialBasis === 'total_gfa_m2' && observedGfa == null && assumedGfa != null && farSubtotalAssumption(developmentDraft(request)) === String(assumedGfa);
  const firstReset = useRef(true);
  useEffect(() => {
    if (firstReset.current) { firstReset.current = false; return; }
    setMode(explicit ? 'total' : 'rate');
    setValue(original);
    setNote('');
    setVatBasis(initialVat);
    setIncludesFinance(initialFinance);
    setBasisMode(initialBasis);
    setBasisArea(initialBasisArea);
    setPrice(initialPrice);
    setFootprint(initialFootprint);
  }, [explicit, original, initialVat, initialFinance, initialBasis, initialBasisArea, initialPrice, initialFootprint]);
  const basisChanged = mode === 'rate' && (basisMode !== initialBasis || (basisMode === 'explicit' && basisArea !== initialBasisArea));
  const dirty = mode !== (explicit ? 'total' : 'rate') || value !== original || Boolean(note.trim()) || vatBasis !== initialVat || includesFinance !== initialFinance || basisChanged;
  useEffect(() => { onDirtyChange?.(dirty); }, [dirty, onDirtyChange]);
  const amountChanged = mode !== (explicit ? 'total' : 'rate') || value !== original;
  const basisAreaValid = mode !== 'rate' || basisMode !== 'explicit' || basisArea === '' || /^\d{1,16}(\.\d{1,8})?$/.test(basisArea) && Number(basisArea) > 0;
  const canSave = basisAreaValid && (mode === 'total'
    ? /^(0|[1-9]\d{0,14})$/.test(value) && (Boolean(note.trim()) || !amountChanged)
    : (!amountChanged || value === '' || /^\d{1,12}(\.\d{1,6})?$/.test(value)) && (amountChanged ? (explicit || value !== original) : dirty));
  const inlineValid = legacyValid && (!dirty || canSave);
  useDraftSnapshot({ mode, value, note, vatBasis, includesFinance, basisMode, basisArea, price, footprint }, dirty || legacyDirty, onDraftState);
  const notifyDraft = inline?.onDraftChange;
  useEffect(() => { notifyDraft?.({ dirty: dirty || legacyDirty, valid: inlineValid }); }, [notifyDraft, dirty, legacyDirty, inlineValid]);
  function buildRequest(): ReviewRequest {
    if (!dirty) return request;
    const parsedFinance = includesFinance === 'unknown' ? null : includesFinance === 'true';
    const prevEv = baseConstruction ?? {};
    const today = new Date().toISOString().slice(0, 10);
    const preservedSource = !amountChanged && prevEv.source_ref
      ? { sourceRef: String(prevEv.source_ref), asOf: String(prevEv.as_of || today), note: note.trim() || String(prevEv.note || '사용자가 확인한 직접공사비 산정 범위') }
      : { sourceRef: 'user-input-construction', asOf: today, note: note.trim() || '사용자가 확인한 직접공사비 산정 범위' };
    if (mode === 'total') return applyConstructionTotalInput(request, {
      ...(amountChanged ? { totalKrw: Number(value), sourceRef: 'user-confirmed-construction', asOf: today, note: note.trim() } : preservedSource),
      vatBasis, includesFinance: parsedFinance, preserveIncludesFinance: false,
    });
    return applyConstructionRateInput(request, {
      rate: value === '' ? null : value, vatBasis, includesFinance: parsedFinance, preserveIncludesFinance: false,
      ...(!inline ? { basis: basisMode, basisAreaM2: basisMode === 'explicit' ? (basisArea || null) : null, markPlanAssumed: basisChanged } : {}),
      ...preservedSource,
    });
  }
  const appliedPlan = currentRequest.plan as Record<string, any>;
  const previewBasis = basisChanged ? basisMode : appliedPlan.construction_basis;
  const currentArea = previewBasis === 'total_gfa_m2'
    ? appliedPlan.areas?.observed_total_gfa_m2 ?? appliedPlan.areas?.assumed_total_gfa_m2 ?? null
    : basisChanged ? basisArea : appliedPlan.construction_basis_area_m2;
  const rateNumber = value.trim() ? Number(value) : NaN;
  const areaNumber = currentArea == null || String(currentArea).trim() === '' ? NaN : Number(currentArea);
  const preview = Number.isFinite(rateNumber) && rateNumber >= 0 && (mode === 'total' || (Number.isFinite(areaNumber) && areaNumber > 0))
    ? Math.round(mode === 'total' ? rateNumber : rateNumber * areaNumber) : null;
  const hasReferences = (project?.observations ?? []).some(item => ['construction_contract', 'construction_cost_amendment'].includes(item.field ?? '')) || retainedTotals(project).length > 0 || financeUnitRates(project).length > 0;
  const content = <div className="pf-cost-body">
    {inline && <h3 style={{margin:0,fontSize:15}}>공사비 {mode === 'total' ? '총액' : '단가'} 선정</h3>}
    {inline && <fieldset disabled={disabled} className="pf-cost-inputs">
      <div className="pf-condition-grid"><ConditionHead/>
        {legacy && <ConditionRow label="일반분양 단가 (원/세대)" baseline={baseComposition?.scenario.price_rows[0].price_krw} value={price}><GroupedNumberInput aria-label="일반분양 단가 (원/세대)" value={price} onRawChange={setPrice} required/></ConditionRow>}
        {legacy && <ConditionRow label="기준 건축면적 가정 (㎡)" baseline={baseComposition?.plan.areas.building_footprint_m2} value={footprint}><GroupedNumberInput aria-label="기준 건축면적 가정 (㎡)" value={footprint} onRawChange={setFootprint} decimals={1} min={0.1} required/></ConditionRow>}
        <ConditionRow key={mode} label={mode==='total'?'공사비 총액 (원)':'공사비 단가 (원/㎡)'} baseline={mode==='total'?baseTotal:baseRate} value={value}><GroupedNumberInput aria-label={mode==='total'?'공사비 총액 (원)':'공사비 단가 (원/㎡)'} decimals={mode==='total'?0:6} value={value} onRawChange={setValue}/></ConditionRow>
      </div>
      {mode==='rate' && <div className="pf-basis-row"><span className="muted">기준면적</span><strong>{Number.isFinite(areaNumber) && areaNumber > 0 ? groupNumber(String(currentArea))+'㎡' : '미확인'}</strong>{onOpenDevelopment && <button type="button" className="pf-basis-edit" title="물량 편집으로 이동" aria-label="물량 편집으로 이동" disabled={disabled} onClick={onOpenDevelopment}>수정 <span aria-hidden="true">↗</span></button>}</div>}
      {mode==='rate' && !value && inline.onApplyBenchmark && <button type="button" className="cv-link-button" disabled={dirty || legacyDirty} onClick={inline.onApplyBenchmark}>{inline.benchmarkLabel ?? '참고 단가 적용'}</button>}
      {lowerBoundGfa && <p className="muted">미확인 면적이 제외되어 공사비가 과소 산정될 수 있습니다.</p>}
      {mode==='total' && <label style={{gridColumn:'1 / -1'}}>가정 또는 출처 메모<input value={note} maxLength={200} onChange={e=>setNote(e.target.value)}/></label>}
      <details style={{marginTop:8}}>
        <summary style={{cursor:'pointer'}}>세부 조건 · {mode === 'total' ? '공사비 총액' : '면적 × 단가'}</summary>
        <div className="pf-cost-grid">
          <label>산정 방식<select aria-label="산정 방식" disabled={disabled} value={mode} onChange={e=>{setMode(e.target.value);setValue(e.target.value === (explicit ? 'total' : 'rate') ? original : '');}}><option value="rate">면적 × 단가</option><option value="total">공사비 총액</option></select></label>
          <label>부가세<select value={vatBasis} onChange={e=>setVatBasis(e.target.value)}><option value="unknown">미확인</option><option value="not_applicable">해당 없음</option><option value="included">VAT 포함</option><option value="excluded">VAT 별도</option></select></label>
          <label>공사비 내 금융비용<select value={includesFinance} onChange={e=>setIncludesFinance(e.target.value)}><option value="unknown">미확인</option><option value="false">금융비 제외</option><option value="true">금융비 포함</option></select></label>
        </div>
      </details>
      {mode==='total' && amountChanged && !note.trim() && <p className="muted">총액 가정의 출처 또는 메모를 입력하세요.</p>}
    </fieldset>}
    {!inline && <fieldset disabled={disabled} className="pf-cost-inputs">
      <div className="pf-cost-grid">
        <label>산정 방식<select value={mode} onChange={e=>{setMode(e.target.value);setValue('');}}>
          <option value="rate">면적 × 단가</option><option value="total">공사비 총액 가정</option></select></label>
        <label>{mode==='total'?'공사비 총액 (원)':'공사비 단가 (원/㎡)'}<GroupedNumberInput decimals={mode==='total'?0:6}
          value={value} onRawChange={setValue}/></label>
      </div>
    </fieldset>}
    {!inline && <div className="pf-cost-total"><span>예상 직접공사비 <small>입력 조건 기준 · 추정</small></span><strong>{preview != null && Number.isSafeInteger(preview) ? preview.toLocaleString('ko-KR') + '원' : '—'}</strong></div>}
    {!inline && mode === 'rate' && !(Number.isFinite(areaNumber) && areaNumber > 0) && <div className="pf-cost-missing">
      <span>{basisMode === 'total_gfa_m2' ? '총연면적 입력이 필요합니다.' : '별도 기준면적 입력이 필요합니다.'}</span>
      {basisMode === 'total_gfa_m2' && onOpenDevelopment && <button type="button" className="cv-link-button" disabled={disabled} onClick={onOpenDevelopment}>개발 계획 확인 ↗</button>}
    </div>}
    {!inline && <fieldset disabled={disabled} className="pf-cost-inputs">
      <details className="pf-cost-advanced" open={mode === 'total' || basisMode === 'explicit' ? true : undefined}>
        <summary>상세 산정 조건</summary>
        <div className="pf-cost-grid">
        {mode==='rate' && <label>기준면적<select value={basisMode} onChange={e=>setBasisMode(e.target.value as 'total_gfa_m2' | 'explicit')}>
          <option value="explicit">별도 공사비 기준면적 (㎡)</option>
          <option value="total_gfa_m2">총연면적 기준{availableTotalGfa ? ` (${Number(availableTotalGfa).toLocaleString('ko-KR', {maximumFractionDigits: 4})}㎡ 가정)` : ''}</option>
        </select></label>}
        {mode==='rate' && basisMode==='explicit' && <label>별도 공사비 기준면적 (㎡)<GroupedNumberInput decimals={8}
          value={basisArea} onRawChange={setBasisArea}/></label>}
        {mode==='total' && <label>가정 또는 출처 메모<input value={note} maxLength={200} onChange={e=>setNote(e.target.value)}/></label>}
        <label>부가세<select value={vatBasis} onChange={e=>setVatBasis(e.target.value)}>
          <option value="unknown">미확인</option>
          <option value="not_applicable">해당 없음</option>
          <option value="included">VAT 포함</option>
          <option value="excluded">VAT 별도</option>
        </select></label>
        <label>금융비용<select value={includesFinance} onChange={e=>setIncludesFinance(e.target.value)}>
          <option value="unknown">미확인</option>
          <option value="false">금융비 제외</option>
          <option value="true">금융비 포함</option>
        </select></label>
        </div>
      </details>
      <div className="pf-cost-save">
        <button type="button" disabled={!canSave} onClick={()=>onEdit(buildRequest())}>산정 기준 저장</button>
      </div>
    </fieldset>}
    {inline && inlineBaseline && baseHasCost && <ConstructionProvenance request={inlineBaseline} label="기준안 근거" compactBenchmark={constructionEvidenceView(inlineBaseline).provenance.benchmark?.percentile === "p50" && signature(inlineBaseline) === signature(request)} />}
    {inline && (!baseHasCost || (inlineBaseline && signature(inlineBaseline) !== signature(request))) && <ConstructionProvenance request={request} label="대안 근거" />}
    {hasReferences && <details className="pf-cost-advanced"><summary>사업지 공사비 근거</summary>
    {[...(project?.observations ?? []).filter(item => ['construction_contract', 'construction_cost_amendment'].includes(item.field ?? '')),
      ...retainedTotals(project)].map((item, i) => {
      const eligible = explicitConstructionAmount(item) != null;
      const eligibleRate = eligibleConstructionUnitRate(item);
      const convertedPreview = eligibleRate && item.unit === '원/평' ? pyeongRateToKrwPerM2(item.value) : null;
      return <section key={item.document_id + i}><ConstructionObservation item={item} />
        {eligible && <button type="button" disabled={disabled || dirty || legacyDirty} onClick={() => {
          if (!window.confirm('이 공시 범위의 과거 계약 총액을 현재 공사비 총액 가정으로 사용합니다. 후속 변경과 실제 공사비는 확인되지 않았습니다. 기존 공사비를 대체할까요?')) return;
          (onAdoptReference ?? onEdit)(adoptConstructionReference(request, item));
        }}>이 총액을 가정으로 채택</button>}
        {eligibleRate && <button type="button" disabled={disabled || dirty || legacyDirty} onClick={() => {
          const convText = convertedPreview ? ` (㎡ 환산 ${Number(convertedPreview).toLocaleString('ko-KR')}원/㎡)` : '';
          if (!window.confirm(`문서상 단가(${item.value}${item.unit}${convText})를 출처가 연결된 사용자 가정으로 채택할까요? 계약상 공사비 산정 기준면적과 VAT·금융비 포함 여부는 별도 확인이 필요합니다.`)) return;
          (onAdoptReference ?? onEdit)(adoptConstructionUnitRate(request, item));
        }}>이 단가를 가정으로 채택</button>}
      </section>;
    })}
    {financeUnitRates(project).map((item, i) => {
      const convertedPreview = item.unit === '원/평' ? pyeongRateToKrwPerM2(item.value) : null;
      const url = evidenceUrl(item.sourceUrl);
      return <section key={item.version + item.referenceDate + i}>
        <p>{item.label}: {item.value} {item.unit} · {financeStatusLabels[item.status]} · 기준일 {item.referenceDate} · {item.version} · VAT·금융비 미확인{url && <> · <a href={url} target="_blank" rel="noreferrer">출처</a></>}</p>
        <button type="button" disabled={disabled || dirty || legacyDirty} onClick={() => {
          const convText = convertedPreview ? ` (㎡ 환산 ${Number(convertedPreview).toLocaleString('ko-KR')}원/㎡)` : '';
          if (!window.confirm(`사업지 금융 근거 단가(${item.value}${item.unit}${convText})를 사용자 가정으로 채택할까요? 산정 기준면적과 VAT·금융비 포함 여부가 미확인이면 아래에서 명시 후 계산됩니다.`)) return;
          (onAdoptReference ?? onEdit)(adoptConstructionUnitRate(request, item));
        }}>이 단가를 가정으로 채택</button>
      </section>;
    })}
    </details>}
    </div>;
  if (!inline) return <details className="pf-construction-pricing"><summary>공사비 산정 기준</summary>{content}</details>;
  return <form id={inline.formId} className="pf-construction-pricing" onSubmit={event=>{
    event.preventDefault();
    if (disabled || inline.blocked || !inlineValid) return;
    let next = buildRequest();
    if (legacy && legacyDirty) next = { ...next, plan: { ...next.plan, areas: { ...(next.plan.areas as Record<string, unknown>), building_footprint_m2: footprint } }, scenario: { ...next.scenario, price_rows: [{ ...legacy.scenario.price_rows[0], price_krw: Number(price) }, ...legacy.scenario.price_rows.slice(1)] } };
    inline.onCalculate(next, dirty || legacyDirty);
  }}>{content}</form>;
}
