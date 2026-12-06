import { useEffect, useMemo, useRef, useState } from 'react';
import { ApiError, createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { StatusBadge } from '../../shared/ui/StatusBadge';
import { GroupedNumberInput } from '../finance/GroupedNumberInput';
import { exactWon } from '../finance/money-format';
import { quantityForPlan } from '../spatial-studio/studio-model';
import {
  isCurrentSimulationReply,
  simulationBindingKey,
  type ContributionAssumptions,
  type ContributionSimulationReply,
} from './simulation-contract';

const missingLabels: Record<string, string> = {
  member_sale_price_ratio_pct: '조합원 분양가 비율(%)',
  confirmed_member_units: '조합원 분양 세대수',
  housing_type_member_units: '주택형별 조합원 세대수',
  housing_type_general_sale_price_krw: '주택형별 일반분양가',
  selected_housing_type: '적용 주택형 선택',
  selected_housing_type_general_sale_price_krw: '적용 주택형 일반분양가',
  representative_general_sale_price_krw: '대표 일반분양가',
  general_sale_revenue_krw: '일반분양 수입(Finance)',
  other_revenue_krw: '기타 수입',
  direct_construction_cost_krw: '직접공사비(Finance)',
  financing_cost_krw: '금융비용(Finance)',
  other_project_costs_krw: '기타 사업비',
  aggregate_prior_asset_valuation_krw: '종전자산 평가총액',
  individual_prior_asset_valuation_krw: '개별 종전자산 추정액',
};

const provenanceLabels: Record<string, string> = {
  official_evidence: '공식 근거',
  derived_finance: 'Finance 연동',
  derived_c1: 'C1 연동',
  market_reference: '시장 실거래 참고',
  user_assumption: '사용자 가정',
  unknown: '미확인',
};

const errorMessages: Record<string, string> = {
  member_units_exceed_c1_allocation: '조합원 분양 세대수가 C1 조합원·보류지 총 세대수를 초과합니다.',
  reserved_units_exceed_c1_allocation: '보류지 세대수가 C1 조합원·보류지 총 세대수를 초과합니다.',
  member_allocation_conservation_mismatch: '확정 조합원 세대수와 보류지 세대수의 합이 C1 조합원·보류지 총 세대수와 일치해야 합니다.',
  member_type_units_mismatch_confirmed_units: '주택형별 조합원 세대수 합계가 확정 조합원 세대수와 다릅니다.',
};

interface DraftInputs {
  ratioPct: string;
  pricingMode: 'representative' | 'by_type';
  selectedType: string;
  representativePrice: string;
  reservedUnits: string;
  confirmedMemberUnits: string;
  typeMemberUnits: Record<string, string>;
  existingReferenceAreaM2: string;
  individualValuation: string;
  useOfficialAggregate: boolean;
  aggregateValuation: string;
  otherRevenue: string;
  otherCosts: string;
  fallbackGeneralSaleRevenue: string;
  fallbackDirectConstructionCost: string;
  fallbackFinancingCost: string;
}

const makeDraft = (hasC1Member: boolean, typePrices: Record<string, number | null>): DraftInputs => {
  const firstType = Object.keys(typePrices)[0] ?? '';
  return {
    ratioPct: '80',
    pricingMode: 'representative',
    selectedType: firstType,
    representativePrice: firstType && typePrices[firstType] != null ? String(typePrices[firstType]) : '',
    reservedUnits: hasC1Member ? '0' : '',
    confirmedMemberUnits: '',
    typeMemberUnits: {},
    existingReferenceAreaM2: '',
    individualValuation: '',
    useOfficialAggregate: true,
    aggregateValuation: '',
    otherRevenue: '',
    otherCosts: '',
    fallbackGeneralSaleRevenue: '',
    fallbackDirectConstructionCost: '',
    fallbackFinancingCost: '',
  };
};

function parseIntField(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if (!/^\d+$/.test(trimmed)) return NaN;
  const num = Number(trimmed);
  return Number.isSafeInteger(num) ? num : NaN;
}

function readC1Summary(session: Session | null) {
  if (!session) return { total: null, generalSale: null, memberIncl: null, rental: null };
  const q = quantityForPlan(session)?.values as Record<string, unknown> | undefined;
  const plan = session.view.request.plan as Record<string, unknown>;
  const alloc = (plan.allocations as Record<string, unknown> | null) ?? {};
  const num = (v: unknown) => (typeof v === 'number' && Number.isSafeInteger(v) ? v : null);
  return {
    total: num(q?.total_units) ?? num(plan.total_units),
    generalSale: num(q?.general_sale_units) ?? num(alloc.general_sale),
    memberIncl: num(q?.member_units) ?? num(alloc.member_including_reserved),
    rental: num(q?.rental_units) ?? num(alloc.rental),
  };
}

export function ContributionSimulationCard({
  session, pendingInput, fallbackStatus, fallbackNote, api: providedApi, onReplyChange,
}: {
  session: Session | null;
  pendingInput: boolean;
  fallbackStatus: string;
  fallbackNote: string;
  api?: ReturnType<typeof createApiClient>;
  onReplyChange?: (reply: ContributionSimulationReply | null) => void;
}) {
  const api = useMemo(() => providedApi ?? createApiClient(), [providedApi]);
  const c1 = useMemo(() => readC1Summary(session), [session]);
  const sitePlanKey = session
    ? `${session.session_id}:${session.view.mapping.site_id}:${session.view.mapping.site_version}:${session.view.snapshot_id}:${session.view.request.plan.plan_id}:${session.view.request.plan.version}:${session.view.request.scenario.scenario_id}:${session.view.request.scenario.version}`
    : '';
  const bindingKey = simulationBindingKey(session);
  const blockedBySession = !session || pendingInput || fallbackStatus === '이전 판본' || fallbackStatus === '원천 장애';

  const [reply, setReply] = useState<ContributionSimulationReply | null>(null);
  const [appliedSignature, setAppliedSignature] = useState('');
  const [draft, setDraft] = useState<DraftInputs>(() => makeDraft(c1.memberIncl != null, {}));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [geoLoading, setGeoLoading] = useState(false);
  const [geoNote, setGeoNote] = useState('');

  const epochRef = useRef(0);
  const geoEpochRef = useRef(0);
  const activeBindingRef = useRef(bindingKey);
  activeBindingRef.current = bindingKey;
  const activeSitePlanRef = useRef(sitePlanKey);
  activeSitePlanRef.current = sitePlanKey;
  const latestDraftRef = useRef(draft);
  latestDraftRef.current = draft;
  const actionAbortRef = useRef<AbortController | null>(null);
  const geoAbortRef = useRef<AbortController | null>(null);

  const currentSignature = `${bindingKey}|${JSON.stringify(draft)}`;
  const validReply = isCurrentSimulationReply(reply, session, pendingInput, appliedSignature, currentSignature) ? reply : null;

  useEffect(() => {
    actionAbortRef.current?.abort();
    geoAbortRef.current?.abort();
    epochRef.current += 1;
    geoEpochRef.current += 1;
    setDraft(makeDraft(c1.memberIncl != null, {}));
    setAppliedSignature('');
    setReply(null);
    setGeoLoading(false);
    setGeoNote('');
    setError('');
  }, [sitePlanKey]);

  useEffect(() => {
    onReplyChange?.(validReply?.simulation?.status === 'calculated' ? validReply : null);
  }, [validReply, onReplyChange]);

  useEffect(() => {
    actionAbortRef.current?.abort();
    const epoch = ++epochRef.current;
    const expectedBinding = bindingKey;
    setAppliedSignature('');
    setReply(null);
    setError('');
    if (!session || blockedBySession) { setLoading(false); return; }

    const controller = new AbortController();
    setLoading(true);
    api.redevelopmentSimulation(session, controller.signal)
      .then(data => {
        if (controller.signal.aborted || epochRef.current !== epoch || activeBindingRef.current !== expectedBinding) return;
        setReply(data);
        setDraft(prev => {
          const nextType = prev.selectedType || Object.keys(data.housing_type_prices)[0] || '';
          const nextPrice = !prev.representativePrice && nextType && data.housing_type_prices[nextType] != null
            ? String(data.housing_type_prices[nextType]) : prev.representativePrice;
          return { ...prev, selectedType: nextType, representativePrice: nextPrice };
        });
        setLoading(false);
      })
      .catch(err => {
        if (controller.signal.aborted || (err as { name?: string })?.name === 'AbortError') return;
        if (epochRef.current !== epoch || activeBindingRef.current !== expectedBinding) return;
        setLoading(false);
        setError(err instanceof ApiError ? err.message : '시뮬레이션 상태를 불러오지 못했습니다.');
      });
    return () => controller.abort();
  }, [api, bindingKey, blockedBySession]);

  function buildAssumptions(): ContributionAssumptions | null {
    const ratioTrim = draft.ratioPct.trim();
    if (ratioTrim && !/^\d+(?:\.\d{1,4})?$/.test(ratioTrim)) {
      setError('조합원 분양가 비율(%)은 0 이상 숫자로 입력하세요.');
      return null;
    }
    const areaTrim = draft.existingReferenceAreaM2.trim();
    if (areaTrim && (!/^\d{1,3}(?:\.\d{1,4})?$/.test(areaTrim) || Number(areaTrim) < 10 || Number(areaTrim) > 500)) {
      setError('기존 주택 참고 전용면적은 10~500㎡ 범위의 숫자로 입력하세요.');
      return null;
    }
    const intKeys = ['individualValuation', 'aggregateValuation', 'otherRevenue', 'otherCosts', 'reservedUnits',
      'confirmedMemberUnits', 'representativePrice', 'fallbackGeneralSaleRevenue', 'fallbackDirectConstructionCost', 'fallbackFinancingCost'] as const;
    const nums = Object.fromEntries(intKeys.map(k => [k, parseIntField(draft[k])])) as Record<typeof intKeys[number], number | null>;
    if (Object.values(nums).some(v => typeof v === 'number' && Number.isNaN(v))) {
      setError('금액과 세대수는 0 이상의 정수로 입력하세요.');
      return null;
    }

    const assumptions: ContributionAssumptions = {
      member_sale_price_ratio_pct: ratioTrim || null,
      selected_housing_type: draft.selectedType || null,
      use_official_aggregate_valuation: draft.useOfficialAggregate,
      existing_reference_area_m2: areaTrim || null,
      other_revenue_krw: nums.otherRevenue,
      other_project_costs_krw: nums.otherCosts,
    };
    if (nums.individualValuation !== null) assumptions.individual_prior_asset_valuation_krw = nums.individualValuation;
    if (!draft.useOfficialAggregate || reply?.official_valuation.status !== 'eligible') assumptions.aggregate_prior_asset_valuation_krw = nums.aggregateValuation;
    if (nums.reservedUnits !== null) assumptions.reserved_units = nums.reservedUnits;
    if (c1.memberIncl == null && nums.confirmedMemberUnits !== null) assumptions.confirmed_member_units = nums.confirmedMemberUnits;

    const types = Object.keys(reply?.housing_type_prices ?? {});
    if (draft.pricingMode === 'by_type' && types.length) {
      const mapping: Record<string, number | null> = {};
      for (const tid of types) {
        const val = parseIntField(draft.typeMemberUnits[tid] ?? '');
        if (typeof val === 'number' && Number.isNaN(val)) { setError(`${tid} 조합원 세대수는 0 이상의 정수로 입력하세요.`); return null; }
        mapping[tid] = val;
      }
      assumptions.housing_type_member_units = mapping;
      if (nums.representativePrice !== null) assumptions.representative_general_sale_price_krw = nums.representativePrice;
    } else {
      assumptions.representative_general_sale_price_krw = nums.representativePrice;
    }
    if (reply?.finance_values.general_sale_revenue_krw == null && nums.fallbackGeneralSaleRevenue !== null) assumptions.general_sale_revenue_krw = nums.fallbackGeneralSaleRevenue;
    if (reply?.finance_values.direct_construction_cost_krw == null && nums.fallbackDirectConstructionCost !== null) assumptions.direct_construction_cost_krw = nums.fallbackDirectConstructionCost;
    if (reply?.finance_values.financing_cost_krw == null && nums.fallbackFinancingCost !== null) assumptions.financing_cost_krw = nums.fallbackFinancingCost;
    return assumptions;
  }

  async function handleRun(event: React.FormEvent) {
    event.preventDefault();
    if (!session || blockedBySession) return;
    setError('');
    const assumptions = buildAssumptions();
    if (!assumptions) return;
    actionAbortRef.current?.abort();
    const controller = new AbortController();
    actionAbortRef.current = controller;
    const epoch = ++epochRef.current;
    const expectedBinding = bindingKey;
    const expectedSignature = currentSignature;

    setLoading(true);
    try {
      const next = await api.runRedevelopmentSimulation(session, assumptions, controller.signal);
      if (controller.signal.aborted || epochRef.current !== epoch || activeBindingRef.current !== expectedBinding) return;
      setReply(next);
      setAppliedSignature(expectedSignature);
      if (next.market_reference.state === 'eligible' && next.market_reference.suggested_krw != null && draft.individualValuation.trim() === '') {
        const filled = String(next.market_reference.suggested_krw);
        setDraft(prev => ({ ...prev, individualValuation: filled }));
        setAppliedSignature(`${expectedBinding}|${JSON.stringify({ ...draft, individualValuation: filled })}`);
      }
    } catch (err) {
      if (controller.signal.aborted || (err as { name?: string })?.name === 'AbortError') return;
      if (epochRef.current !== epoch || activeBindingRef.current !== expectedBinding) return;
      const code = err instanceof ApiError ? err.code : undefined;
      setError((code && errorMessages[code]) || (err instanceof ApiError ? `시뮬레이션 실행 실패 (${err.message})` : '시뮬레이션을 실행하지 못했습니다.'));
    } finally {
      if (epochRef.current === epoch && activeBindingRef.current === expectedBinding) setLoading(false);
    }
  }

  async function handleLookupGeographicMarket() {
    if (!session) return;
    const areaTrim = draft.existingReferenceAreaM2.trim();
    if (!areaTrim || !/^\d{1,3}(?:\.\d{1,4})?$/.test(areaTrim) || Number(areaTrim) < 10 || Number(areaTrim) > 500) {
      setGeoNote('기존 주택 전용면적(10~500㎡)을 먼저 입력하세요. 계획 신축 면적을 자동 적용하지 않습니다.');
      return;
    }
    const fields = session.view.source.project_review?.basic_information?.fields;
    const region = fields?.['시도'] && fields?.['시군구'] ? `${fields['시도']} ${fields['시군구']}` : fields?.['시도'] ?? '';
    if (!region) { setGeoNote('행정구역 정보가 없어 주변 실거래가를 조회할 수 없습니다.'); return; }

    geoAbortRef.current?.abort();
    const controller = new AbortController();
    geoAbortRef.current = controller;
    const expectedGeoEpoch = ++geoEpochRef.current;
    const expectedSitePlan = sitePlanKey;
    const expectedArea = areaTrim;
    const expectedIndiv = draft.individualValuation;
    setGeoLoading(true);
    setGeoNote('');
    try {
      const geo = await api.geographicMarket(new URLSearchParams({ region, scope: 'district', months: '24' }), controller.signal);
      if (
        controller.signal.aborted
        || geoEpochRef.current !== expectedGeoEpoch
        || activeSitePlanRef.current !== expectedSitePlan
        || latestDraftRef.current.existingReferenceAreaM2.trim() !== expectedArea
        || latestDraftRef.current.individualValuation !== expectedIndiv
      ) return;
      const summary = geo.analysis.summary as Record<string, unknown> | null;
      const medPerM2 = (summary?.transaction_weighted_krw_per_exclusive_m2 as { median?: number } | undefined)?.median;
      const complexCount = typeof summary?.complex_count === 'number' ? summary.complex_count : 0;
      if (geo.analysis.state !== 'observed' || complexCount < 3 || typeof medPerM2 !== 'number') {
        setGeoNote('비교 가능한 단지 표본이 부족하여(최소 3개 단지 필요) 시장 가격을 자동 채우지 않았습니다. 직접 입력하세요.');
        return;
      }
      setDraft(prev => ({ ...prev, individualValuation: String(Math.round(medPerM2 * Number(areaTrim))) }));
      setGeoNote(`${region} 기존 아파트 ㎡당 중위 실거래가(${exactWon(medPerM2)}/㎡) × 입력 전용 ${areaTrim}㎡ 참고 적용 · 공식 감정평가액 아님`);
    } catch (err) {
      if (controller.signal.aborted || (err as { name?: string })?.name === 'AbortError') return;
      if (geoEpochRef.current === expectedGeoEpoch && activeSitePlanRef.current === expectedSitePlan) {
        setGeoNote('주변 실거래 자료를 조회할 수 없습니다. 직접 금액을 입력하세요.');
      }
    } finally {
      if (geoEpochRef.current === expectedGeoEpoch && activeSitePlanRef.current === expectedSitePlan) setGeoLoading(false);
    }
  }

  const sim = validReply?.simulation ?? null;
  const outputs = sim?.status === 'calculated' ? sim.outputs : null;
  const isDirtySinceCalc = Boolean(appliedSignature && appliedSignature !== currentSignature);
  const badgeLabel = blockedBySession ? fallbackStatus
    : reply?.status === 'stale' || reply?.status === 'source_stale' ? '이전 판본'
    : reply?.status === 'source_error' ? '원천 장애'
    : isDirtySinceCalc ? '재계산 필요'
    : outputs ? '가정 시뮬레이션'
    : sim?.status === 'uncalculable' ? '산정 불가'
    : loading ? '계산 중' : '가정 입력 필요';

  const typePrices = reply?.housing_type_prices ?? {};
  const types = Object.keys(typePrices);
  const parsedReserved = parseIntField(draft.reservedUnits);
  const derivedConfirmed = c1.memberIncl != null && parsedReserved != null && !Number.isNaN(parsedReserved)
    ? Math.max(0, c1.memberIncl - parsedReserved) : null;
  const typeSum = draft.pricingMode === 'by_type' && types.length
    ? types.reduce((acc, tid) => acc + (parseIntField(draft.typeMemberUnits[tid] ?? '') || 0), 0) : null;

  const numericInputs: Array<{ key: keyof DraftInputs; label: string; placeholder: string }> = [
    { key: 'individualValuation', label: '개별 종전자산 추정액 (원 · 공식 감정평가 아님)', placeholder: '직접 입력 또는 실거래 참고 적용' },
    { key: 'otherRevenue', label: '기타 수입 (원 · 사용자 가정)', placeholder: '미입력 (0 포함 직접 입력)' },
    { key: 'otherCosts', label: '기타 사업비 (원 · 사용자 가정)', placeholder: '미입력 (0 포함 직접 입력)' },
  ];
  if (reply?.finance_values.general_sale_revenue_krw == null) numericInputs.push({ key: 'fallbackGeneralSaleRevenue', label: '일반분양 수입 가정 (원 · Finance 보완)', placeholder: 'Finance 미산정 시 입력' });
  if (reply?.finance_values.direct_construction_cost_krw == null) numericInputs.push({ key: 'fallbackDirectConstructionCost', label: '직접공사비 가정 (원 · Finance 보완)', placeholder: 'Finance 미산정 시 입력' });
  if (reply?.finance_values.financing_cost_krw == null) numericInputs.push({ key: 'fallbackFinancingCost', label: '금융비용 가정 (원 · Finance 보완)', placeholder: 'Finance 미산정 시 입력' });

  return (
    <div className="d11-sim-card">
      <div className="d11-sim-header">
        <StatusBadge label={badgeLabel} />
        <span className="d11-sim-tag">
          {outputs ? '가정 기반 시뮬레이션 · 법적 확정 아님' : blockedBySession ? fallbackNote : isDirtySinceCalc ? '가정이 변경되었습니다. 다시 실행하세요.' : 'C1·Finance·시장 참고 연동'}
        </span>
      </div>

      <div className="d11-sim-outputs" aria-label="F10 주요 시뮬레이션 결과">
        <div className="d11-sim-output">
          <span>추정 권리가액</span>
          <strong>{blockedBySession ? (fallbackStatus === '원천 장애' || fallbackStatus === '이전 판본' ? '표시 보류' : '계산 대기') : outputs ? exactWon(outputs.estimated_rights_value_krw) : '산정 불가'}</strong>
        </div>
        <div className="d11-sim-output">
          <span>추정 분담금</span>
          <strong>{blockedBySession ? (fallbackStatus === '원천 장애' || fallbackStatus === '이전 판본' ? '표시 보류' : '계산 대기') : outputs ? exactWon(outputs.estimated_member_contribution_krw) : '산정 불가'}</strong>
          {outputs && <small>{outputs.contribution_direction === 'refund_direction' ? '환급 방향 추정 차액 · 확정 환급금 아님' : outputs.contribution_direction === 'zero' ? '추정 차액 없음 (0 원)' : '추가 납부 방향 추정'}</small>}
        </div>
      </div>

      {!blockedBySession && outputs && (
        <div className="d11-sim-supporting">
          <span>추정 조합원 분양가: <b>{exactWon(outputs.association_member_sale_price_krw)}</b></span>
          <span>추정 비례율: <b>{outputs.estimated_proportional_rate_pct}%</b>{outputs.is_project_shortfall && ' (가정 사업수지 부족 · 법적 권리 산정 아님)'}</span>
        </div>
      )}

      {!blockedBySession && sim?.status === 'uncalculable' && (
        <p className="d11-sim-notice">
          {sim.reason === 'non_positive_aggregate_prior_asset_valuation'
            ? '종전자산 평가총액이 0 이하이므로 비례율을 산정할 수 없습니다.'
            : `산정 불가 · 미입력 항목: ${sim.missing_inputs.map(k => missingLabels[k] ?? k).join(', ')}`}
        </p>
      )}

      {!blockedBySession && session && (
        <details className="d11-sim-details">
          <summary>시뮬레이션 가정 및 연동 근거 설정</summary>
          <div className="d11-sim-context">
            <p><strong>C1 물량 연동:</strong> 총 {c1.total ?? '미확인'}세대 · 일반분양 {c1.generalSale ?? '미확인'}세대 · 조합원·보류지 {c1.memberIncl ?? '미확인'}세대 · 임대 {c1.rental ?? '미확인'}세대(분양 제외)</p>
            <p>
              <strong>Finance 연동 ({reply?.finance_status ?? '미확인'}):</strong>{' '}
              일반분양 수입 {reply?.finance_values.general_sale_revenue_krw != null ? exactWon(reply.finance_values.general_sale_revenue_krw) : '미산정'} ·{' '}
              직접공사비 {reply?.finance_values.direct_construction_cost_krw != null ? exactWon(reply.finance_values.direct_construction_cost_krw) : '미산정'} ·{' '}
              금융비용 {reply?.finance_values.financing_cost_krw != null ? exactWon(reply.finance_values.financing_cost_krw) : '미산정'}
            </p>
            {reply?.official_valuation.status === 'eligible' && reply.official_valuation.value != null && <p><strong>공식 종전자산 평가총액:</strong> {exactWon(reply.official_valuation.value)} ({reply.official_valuation.document_id})</p>}
            {reply?.official_valuation.status === 'ambiguous' && <p><strong>공식 종전자산 평가총액:</strong> 판본별 상충 관측이 있어 자동 적용하지 않았습니다. 직접 입력하세요.</p>}
            {reply?.official_valuation.has_aggregate_totals && <p><strong>공식 조합 총액 범위 안내:</strong> 공식 수입·사업비 총액은 중복 계상을 막기 위해 기타 항목에 자동 합산하지 않습니다.</p>}
          </div>

          <form className="d11-sim-form" onSubmit={handleRun}>
            <div className="d11-sim-grid">
              <label>
                <span>조합원 분양가 비율 (%)</span>
                <input type="text" inputMode="decimal" value={draft.ratioPct} onChange={e => setDraft(p => ({ ...p, ratioPct: e.target.value }))} />
                <small>초기값 80%는 편집 가능한 가정이며 시장 평균 실증값이 아닙니다.</small>
              </label>

              {types.length > 0 && (
                <label>
                  <span>조합원 분양가 적용 방식</span>
                  <select value={draft.pricingMode} onChange={e => setDraft(p => ({ ...p, pricingMode: e.target.value as 'representative' | 'by_type' }))}>
                    <option value="representative">대표 주택형 분양가 적용</option>
                    <option value="by_type">주택형별 조합원 세대 직접 배분</option>
                  </select>
                </label>
              )}

              {types.length > 0 && (
                <label>
                  <span>적용 주택형 (일반분양가 기준)</span>
                  <select value={draft.selectedType} onChange={e => {
                    const tid = e.target.value;
                    setDraft(p => ({ ...p, selectedType: tid, representativePrice: typePrices[tid] != null ? String(typePrices[tid]) : p.representativePrice }));
                  }}>
                    <option value="">직접 입력</option>
                    {types.map(tid => <option key={tid} value={tid}>{tid} ({typePrices[tid] != null ? exactWon(typePrices[tid]!) : '가격 미입력'})</option>)}
                  </select>
                </label>
              )}

              {draft.pricingMode === 'representative' && (
                <label><span>대표 일반분양가 (원/세대)</span><GroupedNumberInput placeholder="미입력" value={draft.representativePrice} onRawChange={v => setDraft(p => ({ ...p, representativePrice: v }))} /></label>
              )}

              <label>
                <span>보류지 세대수 (조합원 분양과 구분)</span>
                <GroupedNumberInput placeholder="0 이상 정수" value={draft.reservedUnits} onRawChange={v => setDraft(p => ({ ...p, reservedUnits: v }))} />
                {c1.memberIncl != null && <small>실제 보류지 수 미확인 시 초기 가정 0세대 · 확정 조합원 {derivedConfirmed ?? '확인 불가'}세대 자동 산출</small>}
              </label>

              {c1.memberIncl == null && draft.pricingMode === 'representative' && (
                <label><span>확정 조합원 분양 세대수</span><GroupedNumberInput placeholder="미입력" value={draft.confirmedMemberUnits} onRawChange={v => setDraft(p => ({ ...p, confirmedMemberUnits: v }))} /></label>
              )}

              <label>
                <span>기존 주택 참고 전용면적 (㎡ · 실거래 참고용)</span>
                <input type="text" inputMode="decimal" placeholder="예: 59.9 (계획 신축면적과 별도)" value={draft.existingReferenceAreaM2} onChange={e => setDraft(p => ({ ...p, existingReferenceAreaM2: e.target.value }))} />
                {session.view.source.project_review?.basic_information?.fields?.['시군구'] && (
                  <button type="button" className="d11-link" disabled={geoLoading} onClick={handleLookupGeographicMarket}>
                    {geoLoading ? '실거래가 조회 중...' : '입력 면적 기준 주변 실거래 참고값 불러오기'}
                  </button>
                )}
                {geoNote && <small>{geoNote}</small>}
              </label>

              <label>
                <span>종전자산 평가총액 (원)</span>
                {reply?.official_valuation.status === 'eligible' && reply.official_valuation.value != null && (
                  <div className="d11-sim-check">
                    <input type="checkbox" checked={draft.useOfficialAggregate} onChange={e => setDraft(p => ({ ...p, useOfficialAggregate: e.target.checked }))} />
                    <span>공식 근거 우선 사용 ({exactWon(reply.official_valuation.value)})</span>
                  </div>
                )}
                {(reply?.official_valuation.status !== 'eligible' || !draft.useOfficialAggregate) && (
                  <GroupedNumberInput placeholder="0 초과 정수 입력" value={draft.aggregateValuation} onRawChange={v => setDraft(p => ({ ...p, aggregateValuation: v }))} />
                )}
              </label>

              {numericInputs.map(item => (
                <label key={item.key}>
                  <span>{item.label}</span>
                  <GroupedNumberInput placeholder={item.placeholder} value={String(draft[item.key])} onRawChange={v => setDraft(p => ({ ...p, [item.key]: v }))} />
                </label>
              ))}
            </div>

            {draft.pricingMode === 'by_type' && types.length > 0 && (
              <div className="d11-sim-types">
                <span>주택형별 조합원 분양 세대수 배분{derivedConfirmed != null && typeSum != null && ` (합계 ${typeSum} / 확정 ${derivedConfirmed}세대)`}</span>
                {types.map(tid => (
                  <label key={tid}>
                    <span>{tid} (일반분양가 {typePrices[tid] != null ? exactWon(typePrices[tid]!) : '미입력'})</span>
                    <GroupedNumberInput placeholder="0 이상 정수" value={draft.typeMemberUnits[tid] ?? ''} onRawChange={v => setDraft(p => ({ ...p, typeMemberUnits: { ...p.typeMemberUnits, [tid]: v } }))} />
                  </label>
                ))}
              </div>
            )}

            {validReply?.provenance && (
              <div className="d11-sim-provenance">
                <span>입력 출처:</span>{' '}
                {Object.entries(validReply.provenance).map(([key, item]) => (
                  <small key={key}>{missingLabels[key] ?? key}: {provenanceLabels[item.source_kind] ?? item.source_kind}</small>
                ))}
              </div>
            )}

            {error && <p className="d11-sim-error" role="alert">{error}</p>}

            <div className="d11-sim-actions">
              <button type="submit" className="d11-primary" disabled={loading}>{loading ? '계산 중...' : '시뮬레이션 실행'}</button>
              <button type="button" className="d11-secondary" disabled={loading} onClick={() => {
                actionAbortRef.current?.abort();
                geoAbortRef.current?.abort();
                epochRef.current += 1;
                geoEpochRef.current += 1;
                setAppliedSignature('');
                setDraft(makeDraft(c1.memberIncl != null, typePrices));
                setGeoLoading(false);
                setGeoNote('');
                setError('');
              }}>가정 초기화</button>
            </div>
          </form>
        </details>
      )}
    </div>
  );
}
