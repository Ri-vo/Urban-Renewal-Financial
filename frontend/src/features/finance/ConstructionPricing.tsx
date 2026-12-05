import { GroupedNumberInput } from './GroupedNumberInput';
import { useEffect, useState } from 'react';
import type { ProjectReview, RedevelopmentObservation, ReviewRequest } from '../../contracts';
import { ConstructionObservation } from './RetainedConstructionEvidence';
import { evidenceUrl } from '../evidence/evidence-reader';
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

function explicitConstructionAmount(item: RedevelopmentObservation) {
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
  const next = structuredClone(request); next.scenario.construction_rate_krw_m2 = null;
  next.p33_construction_total = {unit:'KRW',status:'assumed',value:amount,as_of:item.reference_date,source_ref:item.source_url,
    note:JSON.stringify({confirmation:'user',document_id:item.document_id,edition:item.edition,kind:item.kind,scope:item.scope,unit:item.unit,vat_basis:item.vat_basis,source_sha256:item.source_sha256,source_refs:item.source_refs ?? []})};
  const budget = next.budget as any; budget.base_evidence.construction = {...budget.base_evidence.construction,vat_basis:item.vat_basis};
  const scope = next.semantic_scope as any;
  if (scope?.cost_finance?.construction) scope.cost_finance.construction.vat_basis = item.vat_basis;
  return next;
}

export function ConstructionPricing({ request, disabled, onEdit, onDirtyChange, project, benchmark, onApplyBenchmark }: {
  request: ReviewRequest; disabled: boolean; onEdit: (request: ReviewRequest) => void;
  onDirtyChange?: (dirty: boolean) => void;
  project?: ProjectReview;
  benchmark?: BenchmarkRecommendation | null;
  onApplyBenchmark?: (percentile: 'p50' | 'p75') => void;
}) {
  const record = request.p33_construction_total;
  const explicit = !!record && typeof record === 'object' && 'value' in record;
  const [mode,setMode] = useState(explicit ? 'total' : 'rate');
  const original = String((explicit ? record.value : request.scenario.construction_rate_krw_m2) ?? '');
  const baseConstruction = (request.budget.base_evidence as Record<string, Record<string, unknown>>).construction;
  const initialVat = String(baseConstruction?.vat_basis ?? 'not_applicable');
  const initialFinance = String((request.semantic_scope as any)?.cost_finance?.construction?.includes_finance ?? 'unknown');
  const [value,setValue] = useState(original);
  const [note,setNote] = useState('');
  const [vatBasis, setVatBasis] = useState(initialVat);
  const [includesFinance, setIncludesFinance] = useState(initialFinance);
  const dirty = mode !== (explicit ? 'total' : 'rate') || value !== original || Boolean(note.trim()) || vatBasis !== initialVat || includesFinance !== initialFinance;
  useEffect(() => { onDirtyChange?.(dirty); }, [dirty, onDirtyChange]);
  const amountChanged = mode !== (explicit ? 'total' : 'rate') || value !== original;
  const canSave = mode === 'total'
    ? /^(0|[1-9]\d{0,14})$/.test(value) && (Boolean(note.trim()) || !amountChanged)
    : (!amountChanged || /^\d{1,12}(\.\d{1,6})?$/.test(value)) && (amountChanged ? (explicit || value !== original) : dirty);
  return <details>
    <summary>공사비 산정 기준</summary>
    <p>현재 {explicit ? '입력한 공사비 총액' : '면적 × 단가'} 방식을 사용합니다. 저장 후 재계산하면 새 기준 Run에서 역산할 수 있습니다.</p>
    {[...(project?.observations ?? []).filter(item => ['construction_contract', 'construction_cost_amendment'].includes(item.field)),
      ...retainedTotals(project)].map((item, i) => {
      const eligible = explicitConstructionAmount(item) != null;
      return <section key={item.document_id + i}><ConstructionObservation item={item} />
        {eligible && <button type="button" disabled={disabled || dirty} onClick={() => {
          if (!window.confirm('이 공시 범위의 과거 계약 총액을 현재 공사비 총액 가정으로 사용합니다. 후속 변경과 실제 공사비는 확인되지 않았습니다. 기존 공사비를 대체할까요?')) return;
          onEdit(adoptConstructionReference(request, item));
        }}>이 총액을 가정으로 채택</button>}
      </section>;
    })}
    {benchmark?.cost && <section aria-label="R1-R3 공사비 단가 벤치마크">
      <p><strong>R1–R3 지역 공사비 단가 권고</strong> · <span>{classificationLabels[benchmark.cost.classification]}</span></p>
      {benchmark.cost.classification === 'direct_contract_evidence' && <p>검증된 직접 도급계약 공시 근거가 존재하므로 벤치마크보다 우선 적용됩니다.</p>}
      {benchmark.cost.classification === 'insufficient_data' && <p className="bad">벤치마크 적용 차단: {benchmark.cost.reason ?? '지원하지 않는 사업유형 또는 입력 미비'}</p>}
      {(benchmark.cost.classification === 'supported_benchmark' || benchmark.cost.classification === 'reference_only') && <>
        <p>구분: {benchmark.cost.selected_key} · 표본 n={benchmark.cost.sample_n ?? '—'} · 기준시점 {benchmark.cost.reference_month ?? '2026-10'} (KICT {benchmark.cost.reference_index_value ?? '136.31'}) · 총연면적(total_gfa_m2)·부가세 별도(excluded) 기준</p>
        <p>P50: <strong>{benchmark.cost.unit_rate_p50_krw_m2?.toLocaleString('ko-KR') ?? '—'}원/㎡</strong> ({benchmark.cost.p50_man_pyeong ?? '—'}만원/평) · P25–P75: {benchmark.cost.unit_rate_p25_krw_m2?.toLocaleString('ko-KR') ?? '—'}–{benchmark.cost.unit_rate_p75_krw_m2?.toLocaleString('ko-KR') ?? '—'}원/㎡</p>
        {benchmark.cost.total_construction_cost_krw != null && <p>총연면적 기준 환산 직접공사비(P50): {benchmark.cost.total_construction_cost_krw.toLocaleString('ko-KR')}원</p>}
        {onApplyBenchmark && <div className="actions">
          <button type="button" disabled={disabled || dirty} onClick={() => {
            const refWarn = benchmark.cost.classification === 'reference_only' ? ' [참고용: 표본 제한 또는 지역 미상 경고 확인 필수]' : '';
            if (!window.confirm(`R1–R3 공사비 단가 벤치마크(P50 ${benchmark.cost.unit_rate_p50_krw_m2?.toLocaleString('ko-KR')}원/㎡, 부가세 별도, 총연면적 기준)를 가정으로 채택할까요?${refWarn}`)) return;
            onApplyBenchmark('p50');
          }}>벤치마크 P50 단가 채택</button>
          {benchmark.cost.unit_rate_p75_krw_m2 != null && <button type="button" className="secondary" disabled={disabled || dirty} onClick={() => {
            if (!window.confirm(`고난도·보수적 검토용 P75 단가(${benchmark.cost.unit_rate_p75_krw_m2?.toLocaleString('ko-KR')}원/㎡, 부가세 별도)를 가정으로 채택할까요?`)) return;
            onApplyBenchmark('p75');
          }}>P75 스트레스 단가 채택</button>}
        </div>}
      </>}
      {benchmark.cost.warnings.length > 0 && <ul>{benchmark.cost.warnings.map(w => <li className={benchmark.cost.classification === 'reference_only' || benchmark.cost.classification === 'insufficient_data' ? 'bad' : 'muted'} key={w}>{formatBenchmarkWarning(w)}</li>)}</ul>}
    </section>}
    <fieldset disabled={disabled}>
      <legend>시나리오 공사비</legend><div className="p33-form">
        <label>산정 기준<select value={mode} onChange={e=>{setMode(e.target.value);setValue('');}}>
          <option value="rate">면적 × 단가</option><option value="total">공사비 총액 가정</option></select></label>
        <label>{mode==='total'?'공사비 총액 (원)':'공사비 단가 (원/㎡)'}<GroupedNumberInput decimals={mode==='total'?0:6}
          value={value} onRawChange={setValue}/></label>
        {mode==='total' && <label>가정 또는 출처 메모<input value={note} maxLength={200} onChange={e=>setNote(e.target.value)}/></label>}
        <label>직접공사비 VAT 기준<select value={vatBasis} onChange={e=>setVatBasis(e.target.value)}>
          <option value="not_applicable">해당 없음</option>
          <option value="included">VAT 포함</option>
          <option value="excluded">VAT 별도</option>
        </select></label>
        <label>직접공사비 금융비 포함 여부<select value={includesFinance} onChange={e=>setIncludesFinance(e.target.value)}>
          <option value="unknown">미확인</option>
          <option value="false">금융비 제외</option>
          <option value="true">금융비 포함</option>
        </select></label>
        <button type="button" disabled={!canSave} onClick={()=>{
          const next = structuredClone(request) as any;
          const today = new Date().toISOString().slice(0,10);
          if (amountChanged) {
            if (mode==='total') {
              next.scenario.construction_rate_krw_m2=null;
              next.p33_construction_total={unit:'KRW',status:'assumed',value:Number(value),
                as_of:today,note:note.trim()};
            } else {
              delete next.p33_construction_total;
              next.scenario.construction_rate_krw_m2=value;
            }
          }
          const prevEv = next.budget.base_evidence.construction;
          next.budget.base_evidence.construction = {
            ...prevEv,
            vat_basis: vatBasis,
            ...(prevEv.status === 'unknown' || prevEv.vat_basis !== vatBasis ? {
              status: 'assumed', source_ref: 'user-confirmed-construction', as_of: today,
              note: '사용자가 확인한 직접공사비 산정 범위',
            } : {}),
          };
          const periods = Array.isArray(next.scenario.periods) ? next.scenario.periods : [];
          const scope = structuredClone(next.semantic_scope ?? {
            version: 'x1-finance-input-1', source_ref: 'user-confirmed-construction-scope',
            revenue_kinds: {}, cost_finance: {},
          });
          scope.revenue_kinds = {};
          scope.cost_finance = {
            construction: {
              includes_finance: includesFinance === 'unknown' ? null : includesFinance === 'true',
              evidence_ref: 'user-confirmed-construction',
              periods,
              vat_basis: vatBasis,
            },
          };
          next.semantic_scope = scope;
          onEdit(next);
        }}>공사비 기준 저장</button>
      </div>
    </fieldset>
  </details>;
}
