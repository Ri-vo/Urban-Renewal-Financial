import { useRef, useState } from 'react';
import { reviewState } from './browser-state';
import { ClaimBoundary } from './candidate';
import { comparisonAmount } from './comparison';
import type { ComparisonView } from './comparison';
import type { Session } from './contracts';

const KEY = 'urban-review-react-context';
const LEGACY_KEY = 'urban-review-context';

export function readReview() {
  try {
    const raw = sessionStorage.getItem(KEY) ?? sessionStorage.getItem(LEGACY_KEY);
    const review = reviewState.restoreInputs(raw);
    if (!review || !raw) return null;
    const snapshot = (JSON.parse(raw) as { sourceSnapshot?: unknown }).sourceSnapshot;
    if (snapshot !== undefined && (typeof snapshot !== 'string' || !/^[a-f0-9]{64}$/.test(snapshot))) return null;
    return { ...review, sourceSnapshot: typeof snapshot === 'string' ? snapshot : undefined };
  } catch {
    return null;
  }
}

export function saveReview(review: Parameters<typeof reviewState.saveInputs>[0], sourceSnapshot?: string) {
  const data = JSON.parse(reviewState.saveInputs(review));
  sessionStorage.setItem(KEY, JSON.stringify({ ...data, sourceSnapshot }));
}

export type Decision = NonNullable<ReturnType<typeof readReview>>['decision'];
export type ReviewNote = { decision: Decision; note: string };

const decisions: Record<Decision, string> = {
  '': '미선택', continue: '검토 계속', revise: '조건 수정', hold: '보류',
};

export function DecisionBrief({ session, comparison, review, onChange, busy, editable }: {
  session: Session | null;
  comparison: ComparisonView | null;
  review: ReviewNote;
  onChange: (review: ReviewNote) => void;
  busy: boolean;
  editable: boolean;
}) {
  const [history, setHistory] = useState<ReviewNote[]>([]);
  const noteEditing = useRef(false);
  const result = reviewState.currentResult(session);
  const saveHistory = () => setHistory(previous => [...previous.slice(-29), review]);

  return <section className="card">
    <p className="eyebrow">04 / DECISION BRIEF</p><h2>검토 판단을 남기세요</h2>
    <p>Observed · 선택 사업지의 원천과 관측 범위는 후보 화면에서 확인하세요.</p>
    <p>Assumed · 개발 면적·세대수·가격·공사비·금융 조건은 미검증 가정입니다.</p>
    <p>Derived · {result ? '현재 가정에서 계산된 월별 수지는 Finance에 표시됩니다.' : '현재 입력의 월별 수지는 미산정입니다.'}</p>
    {comparison?.state === 'comparable' && <p>대안 최대 부족 {comparisonAmount(comparison.metrics.maximum_cash_deficit.alternative)}원
      {' · '}최종 현금 변화 {comparisonAmount(comparison.metrics.closing_cash.delta)}원
      {' · '}이익과 자금조달 충분성은 별도로 검토하세요.</p>}
    <p>Unknown · 공식 구역·법정 면적·최신 인가와 금융약정·실제 법규 적용은 미확인입니다. needs_expert 유지.</p>
    <p>다음 확인 · 승인 면적과 변경대비표, 비용 범위·VAT, 수납 일정, 차주·인출·상환·금리 근거.</p>
    <ClaimBoundary session={session} />
    <fieldset disabled={busy || !editable}>
      <legend>수동 검토</legend>
      <div className="fields">
        <label>수동 판단<select value={review.decision} onChange={event => {
          const value = event.target.value;
          if (!Object.hasOwn(decisions, value)) return;
          saveHistory();
          onChange({ ...review, decision: value as Decision });
        }}>{Object.entries(decisions).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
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
          onChange(previous);
          setHistory(history.slice(0, -1));
        }
      }}>직전 판단·메모 되돌리기</button>
    </fieldset>
    <p className="muted">동일 탭에 입력·선택·메모를 저장합니다. 세션 재구성 후 현재 입력으로 다시 계산하세요.</p>
  </section>;
}
