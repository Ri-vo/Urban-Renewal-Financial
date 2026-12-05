import { ScopedFinanceResults } from '../finance/FinanceResults';
import { PfAssumptionSummary } from '../finance/PfEvidenceSearch';
import { displayWon, exactWon, groupedDecimal } from '../finance/money-format';
import { quantityForPlan } from '../spatial-studio/studio-model';
import { modeLabel, sourceName } from '../screening/evidence-copy';
import type { ReactNode } from 'react';
import { StressResult } from '../fixed-stress/FixedStress';
import type { StressState } from '../fixed-stress/useFixedStress';
import { registerManagement } from '../../api';
import { UnsupportedHint } from '../../shared/ui/StateBlock';
import { useRef, useState } from 'react';
import { reviewState } from '../../state';
import type { JudgmentEvidence, StoredReviewRead } from '../../state';
import { briefEvidenceState } from '../evidence/evidence-reader';
import { ClaimBoundary } from '../screening/ClaimBoundary';
import { ComparisonSummary, comparisonAmount } from '../scenario-comparison/ScenarioComparison';
import type { ComparisonView } from '../scenario-comparison/ScenarioComparison';
import type { ProjectReview, ReviewRequest, Session } from '../../contracts';
import { Button } from '../../previews/evidence-and-claims/primitives';
import { reviewInterestRate } from '../finance/FinanceAssumptionForm';
import { priceSummary } from '../finance/price-rows';
import { FinanceSafetyDisclosure, fundingSummary, semanticReasonText } from '../finance/FinanceResults';
import { SalesTimingAssumptions } from '../scenario-comparison/SalesTiming';
import type { TimingReply } from '../scenario-comparison/sales-timing-contract';

const KEY = 'urban-review-react-context';
const PREVIOUS_DRAFT_KEY = 'urban-review-context';

export function readReview(storageKey = KEY) {
  const read = readReviewState(storageKey);
  return read.state === 'ok' || read.state === 'version_mismatch' ? read.inputs ?? null : null;
}

/** 없음·정상·저장 형식 판본 불일치·손상을 구분해 읽는다(#303). */
export function readReviewState(storageKey = KEY): StoredReviewRead {
  try {
    const raw = sessionStorage.getItem(storageKey) ?? (storageKey === KEY ? sessionStorage.getItem(PREVIOUS_DRAFT_KEY) : null);
    return reviewState.readInputs(raw);
  } catch {
    return { state: 'none' };
  }
}

export function saveReview(review: Parameters<typeof reviewState.saveInputs>[0], sourceSnapshot?: string, storageKey = KEY) {
  sessionStorage.setItem(storageKey, reviewState.saveInputs({ ...review, sourceSnapshot }));
}

export type Decision = NonNullable<ReturnType<typeof readReview>>['decision'];
export type ReviewNote = { decision: Decision; note: string; judgmentEvidence?: JudgmentEvidence | null };

// 업무 항목은 생산자가 붙인 안정 키(field)로 고른다(#294). 키가 없는 행은 이미 적재된 검토 packet 등
// 키 도입 전 기록이므로, 그 행에 한해서만 표시 문구로 보조한다.
const BOUNDARY_FIELDS = new Set(['lot_area_total', 'lot_area_1']);
type ProjectObservation = ProjectReview['spatial'][number];
function recorded(rows: ProjectObservation[] | undefined, field: (key: string) => boolean, legacyLabel: (label: string) => boolean) {
  return rows?.filter(row => row.field ? field(row.field) : legacyLabel(row.label)) ?? [];
}

function priceAssumption(request: ReviewRequest | undefined) {
  const price = request ? priceSummary(request) : { kind: 'none' as const };
  if (price.kind === 'weighted') return ['세대수 가중 평균 분양가', price.price, '원/세대', '가정', undefined] as const;
  if (price.kind === 'single') return ['분양가', price.price, '원/세대', '가정', undefined] as const;
  if (price.kind === 'multiple') return ['분양가', null, '원/세대', '가정', `복수 가격 · 평균 미산정 (${price.rows}행, ${
    price.min == null ? '가격 미입력' : price.min === price.max ? displayWon(price.min)
      : displayWon(price.min) + '~' + displayWon(price.max)})`] as const;
  return ['분양가', null, '원/세대', '미확인', price.kind === 'invalid' ? '가격 행 형식 확인 필요' : undefined] as const;
}

const decisions: Record<Decision, string> = {
  '': '미선택', continue: '검토 계속', revise: '조건 수정', hold: '보류',
};

function BriefEvidence({ title, evidence }: { title: string; evidence: JudgmentEvidence | null }) {
  return <section>
    <h3>{title}</h3>
    {evidence ? <>
      <p>원천 판본 {evidence.sourceVersion} · 자료 방식 {modeLabel(evidence.mode)}</p>
      {evidence.references.length > 0 ? <div className="evidence-table"><table aria-label={title}>
        <thead><tr><th scope="col">출처</th><th scope="col">자료 판본</th><th scope="col">기준일</th></tr></thead>
        <tbody>{evidence.references.map(reference => <tr key={JSON.stringify(reference)}>
          <td>{sourceName(reference.sourceId)}</td><td>{reference.version ?? '미확인'}</td>
          <td>{reference.referenceDate ?? '미확인'}</td>
        </tr>)}</tbody>
      </table></div> : <p>출처·자료 판본·기준일 미확인</p>}
    </> : <p>근거를 확인할 수 없습니다.</p>}
  </section>;
}

export function DecisionBrief({ proposalId, onCaptureProposal, onRegistered, session, baseline, comparison, timing, review, onChange, busy, editable,
  historicalDecision, onReconfirm, evidencePending, storageUnavailable, onRetrySave, restoredRequest, stress = { state: 'idle', reply: null }, policySlot }: {
  stress?: StressState;
  policySlot?: ReactNode;
  proposalId?: string;
  onCaptureProposal?: () => void;
  onRegistered?: () => void;
  restoredRequest?: ReviewRequest;
  session: Session | null;
  baseline: Session | null;
  comparison: ComparisonView | null;
  timing?: TimingReply | null;
  review: ReviewNote;
  onChange: (review: ReviewNote, reason?: 'undo') => void;
  historicalDecision?: boolean;
  evidencePending?: boolean;
  onReconfirm?: () => void;
  busy: boolean;
  editable: boolean;
  storageUnavailable: boolean;
  onRetrySave: () => void;
}) {
  const [history, setHistory] = useState<ReviewNote[]>([]);
  const noteEditing = useRef(false);
  const result = reviewState.currentResult(session);
  const a = reviewState.currentResult(baseline);
  const scoped = result ? null : reviewState.currentScopedResult(session);
  // #295: same gate as ScenarioComparison: current partial runs are comparable, stale/error runs are not.
  const currentPair = (a || reviewState.currentScopedResult(baseline)) && (result || scoped) &&
    comparison?.state === 'comparable' ? comparison : null;
  // Partial run: show only X1 scoped values with the same definition (no finance_cost→paid interest mapping).
  const scopedAmount = (key: 'revenue' | 'scoped_margin_after_finance' | 'peak_debt_before_repayment') => {
    const value = scoped?.scoped_metrics?.[key];
    return typeof value === 'number' ? value : null;
  };
  const { historical: recordedEvidence, current: currentEvidence, recheck } =
    briefEvidenceState(review.judgmentEvidence, evidencePending ? null : session);
  const needsRecheck = historicalDecision || recheck !== null;
  const saveHistory = () => setHistory(previous => [...previous.slice(-29), review]);

  const request = session?.view.request ?? restoredRequest;
  const funding = result && fundingSummary(result.periods);
  const amount = (value: number | null | undefined) => displayWon(value);
  const siteRecord = session?.view.source.records?.find(row => row.site_id === session.view.mapping.site_id);
  const siteNameValue = siteRecord?.fields.site_name?.value;
  const siteName = typeof siteNameValue === 'string' ? siteNameValue.trim() : '';
  const siteLabel = siteName || (session || restoredRequest ? '사업지 이름 미확인' : '미연결');
  const project = session?.view.source.project_review;
  const appliedFootprint = request && (request.plan.areas as { building_footprint_m2?: unknown } | undefined)?.building_footprint_m2;
  const footprint = typeof appliedFootprint === 'string' || typeof appliedFootprint === 'number' ? appliedFootprint : null;
  const totalUnits = request?.plan.total_units;
  const quantitySummary = project && typeof totalUnits === 'number'
    ? '기록 총세대 ' + totalUnits.toLocaleString('ko-KR') + '세대'
    : footprint == null ? '건축면적 미확인' : '건축면적 ' + Number(footprint).toLocaleString('ko-KR') + ' m²';
  const facts = [
    ['사업지', siteLabel, session ? modeLabel(session.view.mode) : '출처·판본 미확인'],
    ['개발안', request ? `개발안 ${request.plan.version}판` : '미확인', quantitySummary],
    [project ? '사업수지 자료' : '계산에 사용한 가정', project ? (project.status === 'catalog_only' ? '미확인' : '부분 자료') : request ? '분양가·공사비·대출 금리' : '미확인',
      project ? '금융 약정·사업비 확인 필요' : '아래 가정 항목에서 입력값을 확인할 수 있습니다'],
  ];
  const rateBps = request && reviewInterestRate(request);
  const unitCost = request?.scenario.construction_rate_krw_m2;
  const recordedSaleUnits = recorded(project?.spatial, key => key === 'general_sale_units', label => label === '일반분양')[0];
  const constructionPeriod = recorded(project?.finance, key => key === 'construction_period_months', label => label.includes('공사기간'))[0];
  const boundaryEvidence = recorded(project?.spatial, key => BOUNDARY_FIELDS.has(key), label => /필지|경계|획지/.test(label));
  const recordedFootprint = recorded(project?.spatial, key => key === 'building_footprint_m2', label => label === '건축면적');
  const assumptions: readonly (readonly [string, unknown, string, string, string?])[] = [
    ...(project ? [] : [priceAssumption(request)]),
    ['공사비 단가', typeof unitCost === 'string' || typeof unitCost === 'number' ? unitCost : null, '원/m²', '가정'],
    ['PF 금리', rateBps == null ? null : String(Number(rateBps) / 100), '%', '가정'],
    ['공사기간', constructionPeriod?.value, constructionPeriod?.unit ?? '개월', constructionPeriod ? '공시 기록' : '미확인'],
    ['일반분양 세대수', quantityForPlan(session)?.values.general_sale_units ?? recordedSaleUnits?.value, '세대', recordedSaleUnits ? '기록·계산 물량' : '계산 물량'],
    ['건축면적', footprint, 'm²', recordedFootprint.some(row => row.applied &&
      Number(row.value) === Number(footprint)) ? '기록' : '가정'],
  ];
  const baselineResults = [
    ['일반분양 수입', amount(result ? result.economics.revenue : scopedAmount('revenue')), exactWon(result ? result.economics.revenue : scopedAmount('revenue'))], ['금융 후 부분 수지', amount(result ? result.economics.scoped_margin_after_finance : scopedAmount('scoped_margin_after_finance')), exactWon(result ? result.economics.scoped_margin_after_finance : scopedAmount('scoped_margin_after_finance'))],
    ['상환 전 최대 차입잔액', amount(funding ? funding.peakDebt : scopedAmount('peak_debt_before_repayment')), exactWon(funding ? funding.peakDebt : scopedAmount('peak_debt_before_repayment'))], ['누적 지급 이자', amount(funding?.paidInterest), exactWon(funding?.paidInterest)],
    ['최대 월말 부족액', amount(result?.maximum_cash_deficit), exactWon(result?.maximum_cash_deficit)],
    ['첫 월말 자금 부족', result ? result.periods.find(period => period.cash_deficit > 0)?.month ?? '계산 기간 내 없음' : '미산정'],
  ];
  const hasStress = stress.state === 'calculated' && stress.reply.result.state === 'calculated';
  const [steps, setSteps] = useState<boolean[]>([false, false, false]);
  const [register, setRegister] = useState<'idle' | 'form' | 'saving' | 'done'>('idle');
  const [registeredId, setRegisteredId] = useState<string | null>(null);
  const [registrationError, setRegistrationError] = useState('');
  const [managementStart, setManagementStart] = useState(() => {
    const today = new Date();
    return new Date(today.getTime() - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  });
  const [managementOwner, setManagementOwner] = useState('');
  const inFlight = useRef(false);
  const decisionRun = result ?? reviewState.currentScopedResult(session);
  const partialRegistration = !!session && !result && !!currentEvidence;
  const readyToRegister = !!session && (!!result || partialRegistration) && !!review.decision && !!review.note.trim() &&
    !busy && editable && !needsRecheck && !evidencePending && !storageUnavailable;
  const eligible = readyToRegister && !!proposalId;
  // 등록 버튼이 막힌 이유를 버튼 옆에 하나만 보여준다
  const registerWhy = eligible ? '' : !session || (!result && !partialRegistration) ? '현재 사업지와 자료 판본을 먼저 확인하세요'
    : needsRecheck ? '입력이 바뀌었습니다 · 사업수지에서 다시 계산하세요'
    : !proposalId ? '제안으로 보관한 검토에서만 등록할 수 있습니다'
    : !review.decision ? '판단을 먼저 고르세요' : !review.note.trim() ? '판단 메모를 적어 주세요'
    : evidencePending ? '근거 확인이 끝난 뒤 등록할 수 있습니다'
    : storageUnavailable ? '이 탭의 임시 보관을 쓸 수 없어 등록할 수 없습니다'
    : busy ? '처리 중입니다' : '지금은 편집할 수 없습니다';
  async function registerProject() {
    if (!eligible || !session || (!result && !partialRegistration) || !review.decision || !proposalId || !managementStart || inFlight.current) return;
    inFlight.current = true;
    setRegister('saving');
    setRegistrationError('');
    const { view } = session;
    const { plan, scenario } = view.request;
    try {
      const project = await registerManagement({
          proposal_id: proposalId, site: { id: plan.site_id, ...(siteName ? { name: siteName } : {}) },
          plan_ref: plan.plan_id, scenario_ref: scenario.scenario_id,
          source_snapshot: { source_version: view.source.source_version, snapshot_id: view.snapshot_id },
          provenance: { source: 'manual_registration', decision: review.decision, judgment_evidence: review.judgmentEvidence ?? currentEvidence,
            ...(result ? {} : { calculation_status: 'not_calculated' }) },
          management_start_date: managementStart, owner: managementOwner.trim() || null,
          ...(decisionRun && (result || Object.keys(decisionRun.scoped_metrics ?? {}).length) ? { decision_reference: {
            decision: review.decision, note: review.note, session_id: session.session_id,
            event_version: session.event_version, input_hash: decisionRun.binding.input_hash,
          } } : {}),
          baseline: { request: view.request, finance_input: view.request, decision: review.decision,
            note: review.note, source_snapshot: view.snapshot_id },
      });
      setRegisteredId(project.id);
      setRegister('done');
      onRegistered?.();
    } catch (error) {
      setRegistrationError(error instanceof Error && error.message === 'management_unconfigured'
        ? '사업관리 저장소 미설정 · 등록할 수 없습니다'
        : error instanceof Error && error.message === 'management_register_409'
          ? '같은 제안의 다른 기준계획이 이미 등록되었습니다 · 업무 홈에서 확인하세요'
          : '등록 확인 실패 · 업무 홈에서 현재 등록을 확인하세요');
      setRegister('form');
    } finally { inFlight.current = false; }
  }
  return <section aria-labelledby="decision-brief-heading" className="peak-stack">
    <h2 id="decision-brief-heading" tabIndex={-1} className="peak-sr-only">판단 요약</h2>
    {project && !result && !decisionRun && !needsRecheck && <div className="peak-notice" role="status">
      <strong>기록 자료로 검토 중 · 사업수지 미산정</strong>
      <p>공사비·월별 지출과 금융 약정이 미확인입니다. 판단 사유와 필요한 자료를 아래에 기록할 수 있습니다.</p>
      <a className="peak-button" href="#/finance">사업수지와 미입력 항목 확인</a>
    </div>}
    {(!decisionRun || needsRecheck) && (!project || needsRecheck) && <div className="peak-notice" role="status"><strong>{needsRecheck ? '이전 조건에서 기록한 판단입니다' : '현재 계산 결과가 없습니다'}</strong><p>입력이 바뀌면 이전 결과를 현재 결과로 표시하지 않습니다</p><p>사업수지에서 현재 조건으로 다시 계산하세요</p><a className="peak-button" href="#/finance">사업수지에서 재계산</a></div>}
    <div className="cv-decision-grid">
      <div className="cv-decision-main">
        <section aria-labelledby="dc-target" className="cv-stack"><h3 id="dc-target" className="cv-h2">대상</h3>
          <div className="cv-surface cv-decision-target">{facts.map(([label, value, sub]) => <div key={label}><span className="cv-small">{label}</span><strong>{value}</strong><span className="cv-small">{sub}</span></div>)}</div>
          <p className="cv-tech">자료 이름과 확인할 수 있는 내용은 자료 확인에서 볼 수 있습니다. 공식 사업 경계는 별도로 확인해야 합니다.</p>{boundaryEvidence.length > 0 && <details><summary>필지·획지 관련 자료</summary><ul>{boundaryEvidence.map(row => <li key={row.label + row.version}>{row.label} · {row.value} {row.unit} · {row.date} · <a href={row.url}>원문</a></li>)}</ul></details>}
        </section>
        <section aria-labelledby="dc-assume" className="cv-stack"><h3 id="dc-assume" className="cv-h2">가정</h3>
          {!session && restoredRequest && <p className="cv-tech">임시 보관한 입력입니다. 세션 재구성 후 현재 입력으로 재계산하세요.</p>}
          <div className="cv-surface" style={{ padding: 8 }}>{assumptions.map(([label, value, unit, status, text], index) => <div key={label} className={`cv-decision-assume${index % 2 ? '' : ' is-alt'}`}><span className="cv-muted">{label}</span><strong className="cv-num" title={unit.startsWith('원/') && !text ? exactWon(value) : undefined}>{text ?? (value == null ? '미입력' : unit.startsWith('원/') ? displayWon(value) + unit.slice(1) : groupedDecimal(value) + ' ' + unit)}</strong><span><span className="cv-badge cv-b-sand">{value == null && !text ? '미확인' : status}</span></span></div>)}</div>
          <details><summary>금융 가정 출처와 원 단위 확인</summary>{request && <PfAssumptionSummary request={request} />}<dl>{assumptions.filter(([, , unit]) => unit.startsWith('원/')).map(([label, value, unit, , text]) => <div key={label}><dt>{label}</dt><dd>{text ?? exactWon(value) + unit.slice(1)}</dd></div>)}</dl></details>
          <p className="cv-tech">공사기간은 공시된 공사 계약 기간이며 금융 계산 기간과 다릅니다. 금융 계산 기간 {result?.periods[0]?.month ?? '미확인'} ~ {result?.periods.at(-1)?.month ?? '미확인'}.</p>
          <p className="cv-tech">{project ? '최초 공고 가격과 계약 공시 등 기록 자료는 사업수지에서 확인할 수 있습니다.' : '개발 물량·가격·공사비·대출 조건은 검토를 위해 입력한 가정입니다. 건축면적과 공사비 기준면적을 구분합니다.'}</p>
        </section>
        <section aria-labelledby="dc-result" className="cv-stack">
          <div className="cv-head-row"><h3 id="dc-result" className="cv-h2">결과</h3><span className="cv-sub">{result ? '현재 가정으로 계산한 결과' : scoped ? '현재 입력으로 산출 가능한 지표만 · 부분 범위' + (scoped.semantic_reason ? ' · ' + semanticReasonText(scoped.semantic_reason) : '') : '현재 입력의 결과 미산정'}</span></div>
          {!hasStress && <div className="cv-surface" style={{ padding: 8, overflowX: 'auto' }}>
            <table className="cv-table cv-decision-result"><caption>현재 기준 결과</caption>
              <thead><tr><th scope="col">항목</th><th scope="col">기준</th></tr></thead>
              <tbody>{baselineResults.map(([label, value, exact]) => <tr key={label}><th scope="row">{label}</th><td title={exact}>{value}</td></tr>)}</tbody>
            </table>
            <details><summary>기준 결과 정확한 금액</summary><dl>{baselineResults.filter(([, , exact]) => exact).map(([label, , exact]) => <div key={label}><dt>{label}</dt><dd>{exact}</dd></div>)}</dl></details>
          </div>}
          <StressResult value={stress} />
          <details><summary>같은 사업지 기준안과 수정안 비교 결과</summary><ComparisonSummary brief comparison={currentPair} a={a} b={currentPair ? result : null} />{!currentPair && <p className="muted">현재 수정안으로 비교를 실행해 주세요.</p>}</details>
          {timing && <details><summary>일반분양 수납 검토 근거</summary><p>가정에 따른 계산 · 첫 월말 부족 {timing.scenarios.baseline.first_shortfall_month ?? '없음'} / {timing.scenarios.alternative.first_shortfall_month ?? '없음'} · 최대 부족액 차이 {comparisonAmount(timing.metrics.maximum_cash_deficit.delta)}원</p><SalesTimingAssumptions reply={timing} /><p>월별 계약·수납 실적 미확인. 39세대와 1세대 재공급 공고는 각 시점의 모집 물량입니다.</p><ul>{timing.diligence.map(item => <li key={item}>{item}</li>)}</ul></details>}
        </section>
        {policySlot}
        <section aria-labelledby="dc-limit" className="cv-stack"><h3 id="dc-limit" className="cv-h2">제약</h3>
          <details>
            <summary>항목별 제약·근거 열람</summary>
            <ClaimBoundary session={session} readerEntry="brief" />
            <FinanceSafetyDisclosure session={session} current={!!result} />
            {session && <p className="muted">현재 계산 범위에 IRR과 DSCR은 포함되지 않습니다.</p>}
          </details>
          {review.decision && <details open={!!needsRecheck}><summary>판단 당시·현재 근거 비교</summary><BriefEvidence title="판단 당시 근거" evidence={recordedEvidence} /><BriefEvidence title="현재 근거" evidence={currentEvidence} />{recheck === 'evidence_changed' && <p role="status">판단 당시와 현재의 원천이 다릅니다. 출처와 판본을 다시 확인하세요.</p>}{recheck === 'current_unavailable' && <p role="status">현재 원천을 다시 조회해 판단 당시 근거와 대조하세요.</p>}</details>}
        </section>
        <section aria-labelledby="dc-next" className="cv-stack cv-decision-next"><h3 id="dc-next" className="cv-h2">다음 행동</h3>{[
          ['시공사 공사비 확정안 받기', '공사비 +10% 스트레스 조건에서 PF 한도 초과 여부 확인'],
          [project ? '공식 필지 소속과 법정 대지 범위 확인' : '공식 사업 식별·대지 범위 확인', '자료 확인에서 사업지와 대지 관련 항목을 살펴보세요'],
          ['법적 적용 근거 전문가 검토', '자동 판정 꺼짐 · 상한 미확인'],
        ].map(([title, description], index) => <label key={title}><input type="checkbox" checked={steps[index]} onChange={() => setSteps(steps.map((done, i) => i === index ? !done : done))} /><span><strong>{title}</strong><span>{description}</span></span></label>)}</section>
      </div>
      <aside className="cv-panel cv-decision-form" aria-labelledby="dc-form"><span className="cv-eyebrow">판단</span><h3 id="dc-form" className="cv-decision-title">결정 지원</h3><fieldset disabled={busy || !editable}><legend className="peak-sr-only">수동 검토</legend>
        <div className="cv-decision-choices">{[
          ['continue', '검토 계속', '현재 조건으로 다음 단계 검토를 이어갑니다'], ['revise', '조건 수정', '공사비·일정 같은 조건을 바꿔 다시 계산합니다'], ['hold', '보류', '자료가 갖춰질 때까지 멈춥니다\n부적합 판정이 아닙니다'],
        ].map(([key, label, detail]) => <label className="peak-decision-choice cv-decision-choice" key={key}><input type="radio" name="review-decision" value={key} checked={review.decision === key} onChange={() => { saveHistory(); onChange({ ...review, decision: key as Decision, judgmentEvidence: currentEvidence }); }} /><span><strong>{label}</strong><small>{detail}</small></span></label>)}</div>
        <label className="cv-label cv-decision-memo">판단 메모<textarea value={review.note} maxLength={2000} rows={4} placeholder="판단 이유와 확인할 조건을 적어 주세요" onBlur={() => { noteEditing.current = false; }} onChange={event => { if (!noteEditing.current) saveHistory(); noteEditing.current = true; onChange({ ...review, note: event.target.value }); }} /></label>
        <Button kind="primary" disabled={!review.decision} onClick={onRetrySave}>판단 저장</Button>
        <div className="cv-decision-secondary"><Button disabled={!history.length} onClick={() => { const previous = history.at(-1); if (previous) { onChange(previous, 'undo'); setHistory(history.slice(0, -1)); } }}>되돌리기</Button>
        {review.decision && <Button onClick={() => { saveHistory(); onChange({ ...review, decision: '', judgmentEvidence: null }); }}>판단 선택 해제</Button>}</div>
        {!review.decision && <span className="cv-sub">판단을 먼저 골라 주세요</span>}
        {needsRecheck && <div className="judgment-status"><p role="status">이전 조건에서 기록한 판단</p>{onReconfirm && <Button onClick={() => { saveHistory(); onReconfirm(); }}>현재 조건으로 재확인</Button>}</div>}
        {review.decision && !needsRecheck && result && <p className="cv-sub" role="status">현재 조건에서 확인한 판단</p>}
      </fieldset>
      {storageUnavailable ? <div className="peak-notice peak-error"><p role="status">판단과 메모를 저장하지 못했습니다. 현재 화면 입력을 확인하고 다시 저장하세요.</p><Button disabled={busy} onClick={onRetrySave}>판단·메모 다시 저장</Button></div> : <p className="cv-small">입력·판단·메모는 동일 탭에 자동 임시 보관됩니다. 세션 재구성 후 현재 입력으로 다시 계산하세요.</p>}
      <p className="cv-small">이 판단은 법적·금융 판단을 대신하지 않습니다. 이전 판단과 현재 계산을 구분하며 영구 보관·공식 승인 이력은 제공하지 않습니다.</p>
      </aside>
    </div>
    <section id="register" aria-labelledby="dc-register" className="cv-surface cv-register">
      <div className="cv-register-head"><div><span className="cv-eyebrow">다음 단계 · 사업관리</span><h3 id="dc-register" className="cv-decision-title">관리 사업으로 등록하기</h3><p className="cv-muted">검토 계속은 예비 판단입니다<br />관리 사업은 여기서 직접 등록할 때만 만들어지고, 지금 선택한 안이 기준계획 v1로 저장됩니다</p></div>
        <ScopedFinanceResults session={session} />
        {register === 'idle' && <span className="cv-register-cta">{readyToRegister && !proposalId && onCaptureProposal && <Button onClick={onCaptureProposal}>제안으로 보관하고 등록 준비</Button>}{registerWhy && <UnsupportedHint id="register-why">{registerWhy}</UnsupportedHint>}<Button disabled={!eligible} aria-describedby={registerWhy ? 'register-why' : undefined} onClick={() => setRegister('form')}>관리 사업으로 등록</Button></span>}</div>
      {(register === 'form' || register === 'saving') && <>
        {!result && <p role="status">사업수지 미산정 상태로 등록합니다. 금액과 금융 조건은 미확인으로 유지됩니다.</p>}
        <div className="cv-panel" style={{ padding: 8 }}>{[
          ['사업지', siteLabel, '확인'], ['개발안', request ? `개발안 ${request.plan.version}판` : '미확인', '선택한 안'], ['계산에 사용한 가정', request ? '현재 분양가·공사비·대출 금리' : '미확인', '등록 시 함께 저장'],
          ['판단', decisions[review.decision], review.decision ? '선택됨' : '미선택'], ['메모', review.note || '없음', review.note ? '입력됨' : '선택'],
          ['사업지 자료 판본', session?.view.source.source_version ?? '미확인', '등록 시 함께 저장'],
        ].map(([label, value, tag], index) => <div key={label} className={`cv-decision-assume${index % 2 ? '' : ' is-alt'}`}><span className="cv-muted">{label}</span><span>{value}</span><span><span className="cv-badge cv-b-neutral">{tag}</span></span></div>)}</div>
        <div className="fields">
          <label>관리 시작일<input type="date" min="0001-01-01" max="9999-12-31" required value={managementStart} disabled={register === 'saving'}
            onChange={event => setManagementStart(event.target.validity.valid ? event.target.value : '')} /></label>
          <label>책임자 (선택)<input value={managementOwner} disabled={register === 'saving'}
            onChange={event => setManagementOwner(event.target.value)} /></label>
        </div>
        <div className="cv-register-actions"><span style={{ flex: 1 }} /><Button disabled={register === 'saving'} onClick={() => setRegister('idle')}>취소</Button><Button kind="primary" loading={register === 'saving'} loadingLabel="등록 중…" disabled={!eligible || !managementStart} onClick={() => void registerProject()}>기준계획 v1로 등록</Button></div>
        <p className="cv-tech" role="status">{registrationError || <>필수 금융 조건이 미확정이어도 일정·위험 관리는 시작할 수 있습니다<br />해당 금액은 미산정으로 표시됩니다</>}</p>
      </>}
      {register === 'done' && <div className="cv-panel cv-register-done"><strong>{`등록됨 · ${siteLabel} · 기준계획 v1`}</strong><div><a className="peak-button peak-button--primary" href={registeredId ? `#/manage/${registeredId}` : undefined}>정비 사업 관리 열기</a></div><p className="cv-tech">같은 요청을 다시 보내도 기존 관리 사업을 엽니다<br />이후에는 업무 홈의 관리 중인 사업에서 다시 엽니다</p></div>}
    </section>
  </section>;
}
