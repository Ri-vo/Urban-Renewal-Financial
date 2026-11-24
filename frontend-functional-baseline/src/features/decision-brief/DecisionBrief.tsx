import { useRef, useState } from 'react';
import { reviewState } from '../../state';
import type { JudgmentEvidence } from '../../state';
import { briefEvidenceState } from '../evidence/evidence-reader';
import { ClaimBoundary } from '../screening/ClaimBoundary';
import { ComparisonSummary, comparisonAmount } from '../scenario-comparison/ScenarioComparison';
import type { ComparisonView } from '../scenario-comparison/ScenarioComparison';
import type { ReviewRequest, Session } from '../../contracts';
import { Decision165 } from '../peak-165/Decision165';
import { compositionInputs } from '../finance/FinanceAssumptionForm';
import { FinanceSafetyDisclosure, fundingSummary } from '../finance/FinanceResults';
import { SalesTimingAssumptions } from '../scenario-comparison/SalesTiming';
import type { TimingReply } from '../scenario-comparison/sales-timing-contract';

const KEY = 'urban-review-react-context';
const PREVIOUS_DRAFT_KEY = 'urban-review-context';

export function readReview(storageKey = KEY) {
  try {
    const raw = sessionStorage.getItem(storageKey) ?? (storageKey === KEY ? sessionStorage.getItem(PREVIOUS_DRAFT_KEY) : null);
    return reviewState.restoreInputs(raw);
  } catch {
    return null;
  }
}

export function saveReview(review: Parameters<typeof reviewState.saveInputs>[0], sourceSnapshot?: string, storageKey = KEY) {
  sessionStorage.setItem(storageKey, reviewState.saveInputs({ ...review, sourceSnapshot }));
}

export type Decision = NonNullable<ReturnType<typeof readReview>>['decision'];
export type ReviewNote = { decision: Decision; note: string; judgmentEvidence?: JudgmentEvidence | null };

const decisions: Record<Decision, string> = {
  '': '미선택', continue: '검토 계속', revise: '조건 수정', hold: '보류',
};

function BriefEvidence({ title, evidence }: { title: string; evidence: JudgmentEvidence | null }) {
  return <section>
    <h3>{title}</h3>
    {evidence ? <>
      <p>원천 판본 {evidence.sourceVersion} · 자료 모드 {evidence.mode}</p>
      <p className="muted">스냅샷 {evidence.snapshot}</p>
      {evidence.references.length > 0 ? <div className="evidence-table"><table aria-label={title}>
        <thead><tr><th scope="col">출처</th><th scope="col">자료 판본</th><th scope="col">기준일</th></tr></thead>
        <tbody>{evidence.references.map(reference => <tr key={JSON.stringify(reference)}>
          <td>{reference.sourceId ?? '미확인'}</td><td>{reference.version ?? '미확인'}</td>
          <td>{reference.referenceDate ?? '미확인'}</td>
        </tr>)}</tbody>
      </table></div> : <p>출처·자료 판본·기준일 미확인</p>}
    </> : <p>근거를 확인할 수 없습니다.</p>}
  </section>;
}

export function DecisionBrief({ session, baseline, comparison, timing, review, onChange, busy, editable,
  historicalDecision, onReconfirm, evidencePending, storageUnavailable, onRetrySave, restoredRequest }: {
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
  const currentPair = a && result && comparison?.state === 'comparable' ? comparison : null;
  const { historical: recordedEvidence, current: currentEvidence, recheck } =
    briefEvidenceState(review.judgmentEvidence, evidencePending ? null : session);
  const needsRecheck = historicalDecision || recheck !== null;
  const saveHistory = () => setHistory(previous => [...previous.slice(-29), review]);

  const request = session?.view.request ?? restoredRequest;
  const values = request && compositionInputs(request);
  const funding = result && fundingSummary(result.periods);
  const amount = (value: number | null | undefined) => value == null ? '미산정' : `${value.toLocaleString('ko-KR')}원`;
  const facts = [
    ['사업지', session?.view.mapping.site_id ?? restoredRequest?.plan.site_id ?? '미연결'],
    ['개발안', request ? `Plan v${request.plan.version}` : '미확인'],
    ['금융 시나리오', request ? `${request.scenario.scenario_id} · v${request.scenario.version}` : '미확인'],
    ['출처·판본', session ? `${session.view.mode} · ${session.view.source.source_version}` : '미확인'],
  ];
  return <section aria-labelledby="decision-brief-heading">
    <h2 id="decision-brief-heading" className="peak-sr-only" tabIndex={-1}>Decision Brief</h2>
    <Decision165
      target={facts.slice(0, 3).map(([label, value]) => ({ label, value }))}
      assumptions={[
        { label: '일반분양 단가 (원/세대)', value: String(values?.scenario.price_rows[0].price_krw ?? '미입력') },
        { label: '공사비 단가 (원/㎡)', value: String(values?.scenario.construction_rate_krw_m2 ?? '미입력') },
        { label: '연 금리 (bps)', value: String(values?.finance.loan.annual_rate_bps.value ?? '미입력') },
        { label: '건축면적 (㎡)', value: String(values?.plan.areas.building_footprint_m2 ?? '미입력') },
        { label: '공사 기간', value: '미확인', status: '입력 계약 미지원' },
        { label: '출처·판본', value: facts[3][1], status: '기준일 별도 확인' },
      ]}
      results={[
        { label: '가정 매출', value: amount(result?.economics.revenue) },
        { label: '범위 내 사업이익', value: amount(result?.economics.project_profit) },
        { label: '상환 전 최대 차입잔액', value: amount(funding?.peakDebt) },
        { label: '누적 지급 이자', value: amount(funding?.paidInterest) },
        { label: '최대 월말 부족액', value: amount(result?.maximum_cash_deficit) },
        { label: '첫 월말 자금 부족', value: result ?
          result.periods.find(period => period.cash_deficit > 0)?.month ?? '계산 기간 내 없음' : '미산정' },
      ]}
      resultComparison={<>
        <ComparisonSummary brief comparison={currentPair} a={a} b={currentPair ? result : null} />
        {!currentPair && <p>선택한 대안 B와 동일 사업지의 현재 A/B 비교가 필요합니다</p>}
        {timing && <details><summary>일반분양 수납 검토 근거</summary>
          <p>첫 월말 부족 {timing.scenarios.baseline.first_shortfall_month ?? '없음'} /
            {timing.scenarios.alternative.first_shortfall_month ?? '없음'}</p>
          <p>최대 부족액 차이 {comparisonAmount(timing.metrics.maximum_cash_deficit.delta)}원</p>
          <SalesTimingAssumptions reply={timing} />
          <p>월별 계약·수납 실적과 실제 세대수는 별도 확인이 필요합니다</p>
          <ul>{timing.diligence.map(item => <li key={item}>{item}</li>)}</ul>
        </details>}
      </>}
      constraints={<>
        <ClaimBoundary session={session} readerEntry="brief" />
        <FinanceSafetyDisclosure session={session} current={!!result} />
        {review.decision && <>
          <BriefEvidence title="판단 당시 근거" evidence={recordedEvidence} />
          <BriefEvidence title="현재 근거" evidence={currentEvidence} />
          {recheck && <p role="status">근거를 다시 확인해야 합니다: {recheck}</p>}
        </>}
      </>}
      actions={[
        { key: 'site', title: '사업지·적용 판본 확인',
          description: '승인 면적과 변경대비표, 공식 식별·공간·인가판본 근거를 확인합니다.' },
        { key: 'finance', title: '금융 가정 재검토',
          description: '비용 범위·VAT, 수납 일정, 차주·인출·상환·금리 근거를 확인합니다.' },
        { key: 'decision', title: '검토 판단 기록',
          description: '검토 계속·조건 수정·보류 중 하나를 직접 고릅니다.' },
      ]}
      choices={[
        { key: 'continue', label: '검토 계속', description: '현재 조건을 바탕으로 추가 검토합니다.' },
        { key: 'revise', label: '조건 수정', description: '가정이나 개발안을 바꿔 다시 봅니다.' },
        { key: 'hold', label: '보류', description: '필요한 자료나 조건을 확인할 때까지 보류합니다.' },
      ]}
      selected={review.decision} note={review.note} busy={busy || !editable}
      onSelect={key => { saveHistory(); onChange({
        ...review, decision: key as Decision, judgmentEvidence: currentEvidence,
      }); }}
      onNote={value => {
        if (!noteEditing.current) saveHistory();
        noteEditing.current = true;
        onChange({ ...review, note: value });
      }}
      onSave={onRetrySave} onUndo={() => {
        const previous = history.at(-1);
        if (previous) { onChange(previous, 'undo'); setHistory(history.slice(0, -1)); }
      }}
      onClear={() => { saveHistory(); onChange({ ...review, decision: '', judgmentEvidence: null }); }}
      onReconfirm={onReconfirm ? () => { saveHistory(); onReconfirm(); } : undefined}
      canUndo={history.length > 0} canSave={!!review.decision && !!review.note.trim() && !busy && editable}
      warning={(!result || needsRecheck) && <div className="v165-warning" role="status">
        <strong>{needsRecheck ? '이전 조건에서 기록한 판단입니다' : '현재 계산 결과가 없습니다'}</strong>
        <p>입력이 바뀌면 이전 결과를 현재 결과로 표시하지 않습니다</p>
        <a href="#/finance">사업수지에서 재계산</a>
      </div>}
      stale={!!needsRecheck} storageError={storageUnavailable}
    />
  </section>;
}
