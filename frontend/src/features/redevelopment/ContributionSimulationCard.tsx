import { useEffect, useMemo, useState } from 'react';
import { createApiClient, ApiError } from '../../api';
import type { Session } from '../../contracts';
import { StatusBadge } from '../../shared/ui/StatusBadge';
import { exactWon } from '../finance/money-format';
import { GroupedNumberInput } from '../finance/GroupedNumberInput';
import type { ContributionAssumptions, ContributionSimulationReply } from './simulation-contract';

const missingFieldLabels: Record<string, string> = {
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

interface DraftInputs {
  ratioPct: string;
  pricingMode: 'representative' | 'by_type';
  selectedType: string;
  representativePrice: string;
  reservedUnits: string;
  confirmedMemberUnits: string;
  typeMemberUnits: Record<string, string>;
  individualValuation: string;
  useOfficialAggregate: boolean;
  aggregateValuation: string;
  otherRevenue: string;
  otherCosts: string;
  fallbackGeneralSaleRevenue: string;
  fallbackDirectConstructionCost: string;
  fallbackFinancingCost: string;
}

const initialDraft = (): DraftInputs => ({
  ratioPct: '80',
  pricingMode: 'representative',
  selectedType: '',
  representativePrice: '',
  reservedUnits: '',
  confirmedMemberUnits: '',
  typeMemberUnits: {},
  individualValuation: '',
  useOfficialAggregate: true,
  aggregateValuation: '',
  otherRevenue: '',
  otherCosts: '',
  fallbackGeneralSaleRevenue: '',
  fallbackDirectConstructionCost: '',
  fallbackFinancingCost: '',
});

function parseIntField(raw: string): number | null {
  const trimmed = raw.trim();
  if (trimmed === '') return null;
  if (!/^\d+$/.test(trimmed)) return NaN;
  const num = Number(trimmed);
  return Number.isSafeInteger(num) ? num : NaN;
}

function seedDraftFromReply(reply: ContributionSimulationReply, current: DraftInputs): DraftInputs {
  const next = { ...current };
  if (!next.selectedType && reply.c1.housing_types.length > 0) {
    next.selectedType = reply.c1.housing_types[0].type_id;
  }
  const selectedHt = reply.c1.housing_types.find(ht => ht.type_id === next.selectedType);
  if (!next.representativePrice && selectedHt?.general_sale_price_krw != null) {
    next.representativePrice = String(selectedHt.general_sale_price_krw);
  }
  if (!next.individualValuation && reply.market_reference.suggested_individual_prior_asset_valuation_krw != null) {
    next.individualValuation = String(reply.market_reference.suggested_individual_prior_asset_valuation_krw);
  }
  return next;
}

export function ContributionSimulationCard({
  session,
  pendingInput,
  fallbackStatus,
  fallbackNote,
  api: providedApi,
  onReplyChange,
}: {
  session: Session | null;
  pendingInput: boolean;
  fallbackStatus: string;
  fallbackNote: string;
  api?: ReturnType<typeof createApiClient>;
  onReplyChange?: (reply: ContributionSimulationReply | null) => void;
}) {
  const api = useMemo(() => providedApi ?? createApiClient(), [providedApi]);
  const [reply, setReply] = useState<ContributionSimulationReply | null>(null);
  const [draft, setDraft] = useState<DraftInputs>(initialDraft);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [geoLoading, setGeoLoading] = useState(false);
  const [geoPriceNote, setGeoPriceNote] = useState('');

  const sitePlanKey = session
    ? `${session.session_id}:${session.view.mapping.site_id}:${session.view.mapping.site_version}:${session.view.snapshot_id}:${session.view.request.plan.plan_id}:${session.view.request.plan.version}:${session.view.request.scenario.scenario_id}:${session.view.request.scenario.version}`
    : '';

  const bindingKey = session
    ? `${sitePlanKey}:${session.event_version}:${session.view.calculation_state}:${session.view.result?.binding.input_hash ?? 'none'}:${pendingInput}`
    : '';

  useEffect(() => {
    setDraft(initialDraft());
    setGeoPriceNote('');
    setError('');
  }, [sitePlanKey]);

  useEffect(() => {
    onReplyChange?.(reply);
  }, [reply, onReplyChange]);

  useEffect(() => {
    if (!session || pendingInput || fallbackStatus === '이전 판본' || fallbackStatus === '원천 장애') {
      setReply(null);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError('');
    api
      .redevelopmentSimulation(session, controller.signal)
      .then(data => {
        if (controller.signal.aborted) return;
        setReply(data);
        setDraft(prev => seedDraftFromReply(data, prev));
        setLoading(false);
      })
      .catch(err => {
        if (controller.signal.aborted || (err as { name?: string })?.name === 'AbortError') return;
        setReply(null);
        setLoading(false);
        setError(err instanceof ApiError ? err.message : '시뮬레이션 초기 상태를 불러오지 못했습니다.');
      });
    return () => controller.abort();
  }, [api, bindingKey, fallbackStatus]);

  function buildAssumptions(): ContributionAssumptions | null {
    const ratioTrim = draft.ratioPct.trim();
    if (ratioTrim && !/^\d+(?:\.\d{1,4})?$/.test(ratioTrim)) {
      setError('조합원 분양가 비율(%)은 0 이상 숫자로 입력하세요.');
      return null;
    }
    const individualVal = parseIntField(draft.individualValuation);
    const aggVal = parseIntField(draft.aggregateValuation);
    const otherRev = parseIntField(draft.otherRevenue);
    const otherCosts = parseIntField(draft.otherCosts);
    const reserved = parseIntField(draft.reservedUnits);
    const confirmed = parseIntField(draft.confirmedMemberUnits);
    const repPrice = parseIntField(draft.representativePrice);
    const fbGs = parseIntField(draft.fallbackGeneralSaleRevenue);
    const fbCon = parseIntField(draft.fallbackDirectConstructionCost);
    const fbFin = parseIntField(draft.fallbackFinancingCost);

    const parsedFields = [individualVal, aggVal, otherRev, otherCosts, reserved, confirmed, repPrice, fbGs, fbCon, fbFin];
    if (parsedFields.some(v => typeof v === 'number' && Number.isNaN(v))) {
      setError('금액과 세대수는 0 이상의 정수로 입력하세요.');
      return null;
    }

    const assumptions: ContributionAssumptions = {
      member_sale_price_ratio_pct: ratioTrim === '' ? null : ratioTrim,
      selected_housing_type: draft.selectedType || null,
      individual_prior_asset_valuation_krw: individualVal,
      use_official_aggregate_valuation: draft.useOfficialAggregate,
      other_revenue_krw: otherRev,
      other_project_costs_krw: otherCosts,
    };

    if (!draft.useOfficialAggregate || !reply?.official_evidence.pre_development_valuation?.value) {
      assumptions.aggregate_prior_asset_valuation_krw = aggVal;
    }
    if (reserved !== null) assumptions.reserved_units = reserved;
    if (confirmed !== null) assumptions.confirmed_member_units = confirmed;

    if (draft.pricingMode === 'by_type' && reply?.c1.housing_types.length) {
      const mapping: Record<string, number | null> = {};
      for (const ht of reply.c1.housing_types) {
        const val = parseIntField(draft.typeMemberUnits[ht.type_id] ?? '');
        if (typeof val === 'number' && Number.isNaN(val)) {
          setError(`${ht.type_id} 조합원 세대수는 0 이상의 정수로 입력하세요.`);
          return null;
        }
        mapping[ht.type_id] = val;
      }
      assumptions.housing_type_member_units = mapping;
      if (repPrice !== null) assumptions.representative_general_sale_price_krw = repPrice;
    } else {
      assumptions.representative_general_sale_price_krw = repPrice;
    }

    if (reply?.finance.general_sale_revenue_krw == null && fbGs !== null) {
      assumptions.general_sale_revenue_krw = fbGs;
    }
    if (reply?.finance.direct_construction_cost_krw == null && fbCon !== null) {
      assumptions.direct_construction_cost_krw = fbCon;
    }
    if (reply?.finance.financing_cost_krw == null && fbFin !== null) {
      assumptions.financing_cost_krw = fbFin;
    }
    return assumptions;
  }

  async function handleRun(event: React.FormEvent) {
    event.preventDefault();
    if (!session || pendingInput) return;
    setError('');
    const assumptions = buildAssumptions();
    if (!assumptions) return;
    setLoading(true);
    try {
      const next = await api.runRedevelopmentSimulation(session, assumptions);
      setReply(next);
    } catch (err) {
      if (err instanceof ApiError && err.code === 'member_units_exceed_c1_allocation') {
        setError('조합원 분양 세대수와 보류지 세대수 합계가 C1 조합원·보류지 총 세대수를 초과합니다.');
      } else if (err instanceof ApiError && err.code === 'reserved_units_exceed_c1_allocation') {
        setError('보류지 세대수가 C1 조합원·보류지 총 세대수를 초과합니다.');
      } else if (err instanceof ApiError && err.code === 'member_type_units_mismatch_confirmed_units') {
        setError('주택형별 조합원 세대수 합계가 확정 조합원 분양 세대수와 다릅니다.');
      } else {
        setError(err instanceof ApiError ? `시뮬레이션 실행 실패 (${err.message})` : '시뮬레이션을 실행하지 못했습니다.');
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleLookupGeographicMarket() {
    if (!session) return;
    const fields = session.view.source.project_review?.basic_information?.fields;
    const province = fields?.['시도'];
    const sigungu = fields?.['시군구'];
    const region = province && sigungu ? `${province} ${sigungu}` : province ?? '';
    if (!region) {
      setGeoPriceNote('행정구역 정보가 없어 주변 실거래가를 조회할 수 없습니다.');
      return;
    }
    setGeoLoading(true);
    setGeoPriceNote('');
    try {
      const params = new URLSearchParams({ region, scope: 'district', months: '24' });
      const geo = await api.geographicMarket(params);
      const medPerM2 = (geo.analysis.summary as Record<string, unknown> | null)
        ?.transaction_weighted_krw_per_exclusive_m2 as { median?: number } | undefined;
      const selectedHt = reply?.c1.housing_types.find(ht => ht.type_id === draft.selectedType) ?? reply?.c1.housing_types[0];
      const areaM2 = selectedHt?.private_m2 ? Number(selectedHt.private_m2) : NaN;
      if (medPerM2?.median && Number.isFinite(areaM2) && areaM2 > 0) {
        const estimated = Math.round(medPerM2.median * areaM2);
        setDraft(prev => ({ ...prev, individualValuation: String(estimated) }));
        setGeoPriceNote(
          `${region} 기존 아파트 ㎡당 중위 실거래가(${exactWon(medPerM2.median)}/㎡) × ${areaM2}㎡ 참고 적용 · 공식 감정평가액 아님`,
        );
      } else if (geo.analysis.observations.length > 0) {
        const sample = geo.analysis.observations[0];
        setDraft(prev => ({ ...prev, individualValuation: String(sample.price_krw) }));
        setGeoPriceNote(`${region} 실거래 표본(${sample.exclusive_m2}㎡, ${exactWon(sample.price_krw)}) 참고 적용 · 공식 감정평가액 아님`);
      } else {
        setGeoPriceNote('해당 지역의 최근 실거래 표본이 없습니다.');
      }
    } catch {
      setGeoPriceNote('주변 실거래 자료를 조회할 수 없습니다. 직접 금액을 입력하세요.');
    } finally {
      setGeoLoading(false);
    }
  }

  const sim = reply?.simulation ?? null;
  const outputs = sim?.status === 'calculated' ? sim.outputs : null;
  const blockedBySession = !session || pendingInput || fallbackStatus === '이전 판본' || fallbackStatus === '원천 장애';

  const statusBadgeLabel = blockedBySession
    ? fallbackStatus
    : reply?.status === 'stale' || reply?.status === 'source_stale'
      ? '이전 판본'
      : reply?.status === 'source_error'
        ? '원천 장애'
        : outputs
          ? '가정 시뮬레이션'
          : sim?.status === 'uncalculable'
            ? '산정 불가'
            : loading
              ? '계산 중'
              : '가정 입력 필요';

  const contributionHint = outputs
    ? outputs.contribution_direction === 'refund_direction'
      ? '환급 방향 추정 차액 · 확정 환급금 아님'
      : outputs.contribution_direction === 'zero'
        ? '추정 차액 없음 (0 원)'
        : '추가 납부 방향 추정'
    : undefined;

  const c1MemberIncl = reply?.c1.member_including_reserved_units ?? null;
  const derivedConfirmedFromReserved =
    c1MemberIncl != null && draft.reservedUnits.trim() !== '' && /^\d+$/.test(draft.reservedUnits.trim())
      ? Math.max(0, c1MemberIncl - Number(draft.reservedUnits.trim()))
      : null;

  return (
    <div className="d11-sim-card">
      <div className="d11-sim-header">
        <StatusBadge label={statusBadgeLabel} />
        <span className="d11-sim-tag">
          {outputs ? '가정 기반 시뮬레이션 · 법적 확정 아님' : blockedBySession ? fallbackNote : 'C1·Finance·시장 참고 연동'}
        </span>
      </div>

      <div className="d11-sim-outputs" aria-label="F10 주요 시뮬레이션 결과">
        <div className="d11-sim-output">
          <span>추정 권리가액</span>
          <strong>
            {blockedBySession
              ? fallbackStatus === '원천 장애' || fallbackStatus === '이전 판본'
                ? '표시 보류'
                : '계산 대기'
              : outputs
                ? exactWon(outputs.estimated_rights_value_krw)
                : '산정 불가'}
          </strong>
        </div>
        <div className="d11-sim-output">
          <span>추정 분담금</span>
          <strong>
            {blockedBySession
              ? fallbackStatus === '원천 장애' || fallbackStatus === '이전 판본'
                ? '표시 보류'
                : '계산 대기'
              : outputs
                ? exactWon(outputs.estimated_member_contribution_krw)
                : '산정 불가'}
          </strong>
          {contributionHint && <small>{contributionHint}</small>}
        </div>
      </div>

      {!blockedBySession && outputs && (
        <div className="d11-sim-supporting">
          <span>추정 조합원 분양가: <b>{exactWon(outputs.association_member_sale_price_krw)}</b></span>
          <span>
            추정 비례율: <b>{outputs.estimated_proportional_rate_pct}%</b>
            {outputs.is_project_shortfall && ' (가정 사업수지 부족 · 법적 권리 산정 아님)'}
          </span>
        </div>
      )}

      {!blockedBySession && sim?.status === 'uncalculable' && (
        <p className="d11-sim-notice">
          {sim.reason === 'non_positive_aggregate_prior_asset_valuation'
            ? '종전자산 평가총액이 0 이하이므로 비례율을 산정할 수 없습니다.'
            : `산정 불가 · 미입력 항목: ${sim.missing_inputs.map(k => missingFieldLabels[k] ?? k).join(', ')}`}
        </p>
      )}

      {!blockedBySession && session && (
        <details className="d11-sim-details">
          <summary>시뮬레이션 가정 및 연동 근거 설정</summary>

          <div className="d11-sim-context">
            <p>
              <strong>C1 물량 연동:</strong> 총 {reply?.c1.total_units ?? '미확인'}세대 · 일반분양 {reply?.c1.general_sale_units ?? '미확인'}세대 · 조합원·보류지 {c1MemberIncl ?? '미확인'}세대 · 임대 {reply?.c1.rental_units ?? '미확인'}세대(분양 합산 제외)
            </p>
            <p>
              <strong>Finance 연동 ({reply?.finance.status ?? '미확인'}):</strong> 일반분양 수입 {reply?.finance.general_sale_revenue_krw != null ? exactWon(reply.finance.general_sale_revenue_krw) : '미산정'} · 직접공사비 {reply?.finance.direct_construction_cost_krw != null ? exactWon(reply.finance.direct_construction_cost_krw) : '미산정'} · 금융비용 {reply?.finance.financing_cost_krw != null ? exactWon(reply.finance.financing_cost_krw) : '미산정'}
            </p>
            {reply?.official_evidence.pre_development_valuation && (
              <p>
                <strong>공식 종전자산 평가총액:</strong>{' '}
                {reply.official_evidence.pre_development_valuation.value != null
                  ? exactWon(Number(reply.official_evidence.pre_development_valuation.value))
                  : String(reply.official_evidence.pre_development_valuation.raw_value)}{' '}
                ({reply.official_evidence.pre_development_valuation.document_id})
              </p>
            )}
            {(reply?.official_evidence.association_revenue || reply?.official_evidence.association_expenditure) && (
              <p>
                <strong>공식 조합 수입·사업비 범위 안내:</strong> 공식 총액은 일반분양·공사비·금융비를 포함하므로 중복 계상을 막기 위해 기타 수입·사업비에 자동 합산하지 않습니다.
              </p>
            )}
          </div>

          <form className="d11-sim-form" onSubmit={handleRun}>
            <div className="d11-sim-grid">
              <label>
                <span>조합원 분양가 비율 (%)</span>
                <input
                  type="text"
                  inputMode="decimal"
                  value={draft.ratioPct}
                  onChange={e => setDraft(prev => ({ ...prev, ratioPct: e.target.value }))}
                />
                <small>초기값 80%는 편집 가능한 시뮬레이션 가정이며 시장 평균 실증값이 아닙니다.</small>
              </label>

              {reply && reply.c1.housing_types.length > 0 && (
                <label>
                  <span>조합원 분양가 적용 방식</span>
                  <select
                    value={draft.pricingMode}
                    onChange={e =>
                      setDraft(prev => ({
                        ...prev,
                        pricingMode: e.target.value as 'representative' | 'by_type',
                      }))
                    }
                  >
                    <option value="representative">대표 주택형 분양가 적용</option>
                    <option value="by_type">주택형별 조합원 세대 직접 배분</option>
                  </select>
                </label>
              )}

              {reply && reply.c1.housing_types.length > 0 && (
                <label>
                  <span>적용 주택형 (일반분양가 기준)</span>
                  <select
                    value={draft.selectedType}
                    onChange={e => {
                      const nextType = e.target.value;
                      const ht = reply.c1.housing_types.find(item => item.type_id === nextType);
                      setDraft(prev => ({
                        ...prev,
                        selectedType: nextType,
                        representativePrice:
                          ht?.general_sale_price_krw != null ? String(ht.general_sale_price_krw) : prev.representativePrice,
                      }));
                    }}
                  >
                    <option value="">직접 입력</option>
                    {reply.c1.housing_types.map(ht => (
                      <option key={ht.type_id} value={ht.type_id}>
                        {ht.type_id} ({ht.general_sale_price_krw != null ? exactWon(ht.general_sale_price_krw) : '가격 미입력'})
                      </option>
                    ))}
                  </select>
                </label>
              )}

              {draft.pricingMode === 'representative' && (
                <label>
                  <span>대표 일반분양가 (원/세대)</span>
                  <GroupedNumberInput
                    placeholder="미입력"
                    value={draft.representativePrice}
                    onRawChange={v => setDraft(prev => ({ ...prev, representativePrice: v }))}
                  />
                </label>
              )}

              <label>
                <span>보류지 세대수 (조합원 세대수와 구분)</span>
                <GroupedNumberInput
                  placeholder="예: 0 또는 확인된 보류지 수"
                  value={draft.reservedUnits}
                  onRawChange={v => {
                    const parsed = parseIntField(v);
                    setDraft(prev => ({
                      ...prev,
                      reservedUnits: v,
                      confirmedMemberUnits:
                        c1MemberIncl != null && parsed != null && !Number.isNaN(parsed) && parsed <= c1MemberIncl
                          ? String(c1MemberIncl - parsed)
                          : prev.confirmedMemberUnits,
                    }));
                  }}
                />
              </label>

              {draft.pricingMode === 'representative' && (
                <label>
                  <span>확정 조합원 분양 세대수</span>
                  <GroupedNumberInput
                    placeholder={derivedConfirmedFromReserved != null ? String(derivedConfirmedFromReserved) : '미입력'}
                    value={draft.confirmedMemberUnits}
                    onRawChange={v => setDraft(prev => ({ ...prev, confirmedMemberUnits: v }))}
                  />
                </label>
              )}

              <label>
                <span>개별 종전자산 추정액 (원 · 공식 감정평가 아님)</span>
                <GroupedNumberInput
                  placeholder="직접 입력 또는 시장 참고값 적용"
                  value={draft.individualValuation}
                  onRawChange={v => setDraft(prev => ({ ...prev, individualValuation: v }))}
                />
                {reply?.market_reference.state === 'available' && reply.market_reference.suggested_individual_prior_asset_valuation_krw != null && (
                  <small>
                    시장 참고: {exactWon(reply.market_reference.suggested_individual_prior_asset_valuation_krw)} ({reply.market_reference.suggested_basis})
                  </small>
                )}
                {session.view.source.project_review?.basic_information?.fields?.['시군구'] && (
                  <button
                    type="button"
                    className="d11-link"
                    disabled={geoLoading}
                    onClick={handleLookupGeographicMarket}
                  >
                    {geoLoading ? '실거래가 조회 중...' : '주변 실거래 참고값 불러오기'}
                  </button>
                )}
                {geoPriceNote && <small>{geoPriceNote}</small>}
              </label>

              <label>
                <span>종전자산 평가총액 (원)</span>
                {reply?.official_evidence.pre_development_valuation?.value != null && (
                  <div className="d11-sim-check">
                    <input
                      type="checkbox"
                      checked={draft.useOfficialAggregate}
                      onChange={e => setDraft(prev => ({ ...prev, useOfficialAggregate: e.target.checked }))}
                    />
                    <span>공식 근거 우선 사용 ({exactWon(Number(reply.official_evidence.pre_development_valuation.value))})</span>
                  </div>
                )}
                {(!reply?.official_evidence.pre_development_valuation?.value || !draft.useOfficialAggregate) && (
                  <GroupedNumberInput
                    placeholder="미입력 (0 초과 정수)"
                    value={draft.aggregateValuation}
                    onRawChange={v => setDraft(prev => ({ ...prev, aggregateValuation: v }))}
                  />
                )}
              </label>

              <label>
                <span>기타 수입 (원 · 사용자 가정)</span>
                <GroupedNumberInput
                  placeholder="미입력 (0 포함 직접 입력)"
                  value={draft.otherRevenue}
                  onRawChange={v => setDraft(prev => ({ ...prev, otherRevenue: v }))}
                />
              </label>

              <label>
                <span>기타 사업비 (원 · 사용자 가정)</span>
                <GroupedNumberInput
                  placeholder="미입력 (0 포함 직접 입력)"
                  value={draft.otherCosts}
                  onRawChange={v => setDraft(prev => ({ ...prev, otherCosts: v }))}
                />
              </label>

              {reply?.finance.general_sale_revenue_krw == null && (
                <label>
                  <span>일반분양 수입 가정 (원 · Finance 미산정 보완)</span>
                  <GroupedNumberInput
                    placeholder="Finance 미산정 시 직접 입력"
                    value={draft.fallbackGeneralSaleRevenue}
                    onRawChange={v => setDraft(prev => ({ ...prev, fallbackGeneralSaleRevenue: v }))}
                  />
                </label>
              )}

              {reply?.finance.direct_construction_cost_krw == null && (
                <label>
                  <span>직접공사비 가정 (원 · Finance 미산정 보완)</span>
                  <GroupedNumberInput
                    placeholder="Finance 미산정 시 직접 입력"
                    value={draft.fallbackDirectConstructionCost}
                    onRawChange={v => setDraft(prev => ({ ...prev, fallbackDirectConstructionCost: v }))}
                  />
                </label>
              )}

              {reply?.finance.financing_cost_krw == null && (
                <label>
                  <span>금융비용 가정 (원 · Finance 미산정 보완)</span>
                  <GroupedNumberInput
                    placeholder="Finance 미산정 시 직접 입력"
                    value={draft.fallbackFinancingCost}
                    onRawChange={v => setDraft(prev => ({ ...prev, fallbackFinancingCost: v }))}
                  />
                </label>
              )}
            </div>

            {draft.pricingMode === 'by_type' && reply && reply.c1.housing_types.length > 0 && (
              <div className="d11-sim-types">
                <span>주택형별 조합원 분양 세대수 배분</span>
                {reply.c1.housing_types.map(ht => (
                  <label key={ht.type_id}>
                    <span>
                      {ht.type_id} (일반분양가 {ht.general_sale_price_krw != null ? exactWon(ht.general_sale_price_krw) : '미입력'})
                    </span>
                    <GroupedNumberInput
                      placeholder="0 이상 정수"
                      value={draft.typeMemberUnits[ht.type_id] ?? ''}
                      onRawChange={v =>
                        setDraft(prev => ({
                          ...prev,
                          typeMemberUnits: { ...prev.typeMemberUnits, [ht.type_id]: v },
                        }))
                      }
                    />
                  </label>
                ))}
              </div>
            )}

            {reply?.provenance && (
              <div className="d11-sim-provenance">
                <span>입력 출처 구분:</span>{' '}
                {Object.entries(reply.provenance).map(([key, item]) => (
                  <small key={key}>
                    {missingFieldLabels[key] ?? key}: {provenanceLabels[item.source_kind] ?? item.source_kind}
                  </small>
                ))}
              </div>
            )}

            {error && <p className="d11-sim-error" role="alert">{error}</p>}

            <div className="d11-sim-actions">
              <button type="submit" className="d11-primary" disabled={loading}>
                {loading ? '계산 중...' : '시뮬레이션 실행'}
              </button>
              <button
                type="button"
                className="d11-secondary"
                disabled={loading}
                onClick={() => {
                  const reset = initialDraft();
                  setDraft(reply ? seedDraftFromReply(reply, reset) : reset);
                  setError('');
                }}
              >
                가정 초기화
              </button>
            </div>
          </form>
        </details>
      )}
    </div>
  );
}
