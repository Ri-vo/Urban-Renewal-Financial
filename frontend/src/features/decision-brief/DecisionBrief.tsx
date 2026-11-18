import { useRef, useState } from 'react';
import { reviewState } from '../../state';
import type { JudgmentEvidence } from '../../state';
import { briefEvidenceState } from '../evidence/evidence-reader';
import { ClaimBoundary } from '../screening/ClaimBoundary';
import { ComparisonSummary, comparisonAmount } from '../scenario-comparison/ScenarioComparison';
import type { ComparisonView } from '../scenario-comparison/ScenarioComparison';
import type { Session } from '../../contracts';
import { FinanceSafetyDisclosure } from '../finance/FinanceResults';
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
  historicalDecision, onReconfirm, evidencePending, storageUnavailable, onRetrySave }: {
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

  return <section className="card" aria-labelledby="decision-brief-heading">
    <h2 id="decision-brief-heading" tabIndex={-1}>검토 판단을 남기세요</h2>
    <nav className="actions" aria-label="검토 판단에서 돌아가기">
      <a href="#scenario-comparison-heading">A/B 비교로 돌아가기</a>
      <a href="#run-validity-heading">계산 결과 유효성 확인</a>
      <a href="#finance-inputs">조건 수정</a>
      <a href="#workspace-entry-heading">Workspace로 돌아가기</a>
    </nav>
    <p>Observed · 선택 사업지의 원천과 관측 범위는 후보 화면에서 확인하세요.</p>
    <p>Assumed · 개발 면적·세대수·가격·공사비·금융 조건은 미검증 가정입니다.</p>
    <p>Derived · {result ? '현재 가정에서 계산된 월별 수지는 Finance에 표시됩니다.' : '현재 입력의 월별 수지는 미산정입니다.'}</p>
    <ComparisonSummary brief comparison={currentPair} a={a} b={currentPair ? result : null} />
    {!currentPair && <p className="muted">선택한 대안 B의 현재 A/B 비교가 필요합니다.</p>}
    <p>Unknown · 공식 구역·법정 면적·최신 인가와 금융약정·실제 법규 적용은 미확인입니다. needs_expert 유지.</p>
    <p>다음 확인 · 승인 면적과 변경대비표, 비용 범위·VAT, 수납 일정, 차주·인출·상환·금리 근거.</p>
    {timing && <section aria-label="일반분양 수납 검토 근거">
      <h3>일반분양 수납 검토 근거</h3>
      <p>scenario_only · 첫 월말 부족 {timing.scenarios.baseline.first_shortfall_month ?? '없음'} / {timing.scenarios.alternative.first_shortfall_month ?? '없음'}
        {' · '}최대 부족액 차이 {comparisonAmount(timing.metrics.maximum_cash_deficit.delta)}원</p>
      <SalesTimingAssumptions reply={timing} />
      <h4>실사에서 확인할 자료</h4>
      <p>월별 계약·수납 실적 미확인. 39세대와 1세대 재공급 공고는 각 시점의 모집 물량입니다.</p>
      <ul>{timing.diligence.map(item => <li key={item}>{item}</li>)}</ul>
    </section>}
    <ClaimBoundary session={session} readerEntry="brief" />
    {review.decision && <>
      <BriefEvidence title="판단 당시 근거" evidence={recordedEvidence} />
      <BriefEvidence title="현재 근거" evidence={currentEvidence} />
      {recheck === 'evidence_changed' && <p role="status">판단 당시와 현재의 원천이 다릅니다. 현재 근거를 열어 출처와 판본을 다시 확인하세요.</p>}
      {recheck === 'current_unavailable' && <p role="status">현재 원천을 다시 조회해 판단 당시 근거와 대조하세요.</p>}
    </>}
    <FinanceSafetyDisclosure session={session} current={!!result} />
    <fieldset disabled={busy || !editable}>
      <legend>수동 검토</legend>
      <div className="fields">
        <div>
          <label>수동 판단<select value={review.decision} onChange={event => {
            const value = event.target.value;
            if (!Object.hasOwn(decisions, value)) return;
            saveHistory();
            onChange({ ...review, decision: value as Decision, judgmentEvidence: value ? currentEvidence : null });
          }}>{Object.entries(decisions).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
          {needsRecheck && <div className="judgment-status">
            <p role="status">이전 조건에서 기록한 판단</p>
            {onReconfirm && <button type="button" className="secondary" onClick={() => { saveHistory(); onReconfirm(); }}>현재 조건으로 재확인</button>}
          </div>}
          {review.decision && !needsRecheck && result && <p className="muted" role="status">현재 조건에서 확인한 판단</p>}
        </div>
        <label>검토 메모<textarea value={review.note} maxLength={2000} rows={3}
          onBlur={() => { noteEditing.current = false; }} onChange={event => {
            if (!noteEditing.current) saveHistory();
            noteEditing.current = true;
            onChange({ ...review, note: event.target.value });
          }} /></label>
      </div>
      <button className="secondary" disabled={!history.length} onClick={() => {
        const previous = history.at(-1);
        if (previous) {
          onChange(previous, 'undo');
          setHistory(history.slice(0, -1));
        }
      }}>직전 판단·메모 되돌리기</button>
    </fieldset>
    {storageUnavailable && <div className="judgment-status">
      <p role="status" className="bad">판단과 메모를 저장하지 못했습니다. 현재 화면에서 판단과 메모를 확인하고 다시 저장하세요.</p>
      <button type="button" className="secondary" disabled={busy} onClick={onRetrySave}>판단·메모 다시 저장</button>
    </div>}
    <p className="muted">동일 탭에 입력·선택·메모를 저장합니다. 세션 재구성 후 현재 입력으로 다시 계산하세요.</p>
  </section>;
}
