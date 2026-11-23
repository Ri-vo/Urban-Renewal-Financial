import { useRef, useState } from 'react';
import { reviewState } from '../../state';
import type { JudgmentEvidence } from '../../state';
import { briefEvidenceState } from '../evidence/evidence-reader';
import { ClaimBoundary } from '../screening/ClaimBoundary';
import { ComparisonSummary, comparisonAmount } from '../scenario-comparison/ScenarioComparison';
import type { ComparisonView } from '../scenario-comparison/ScenarioComparison';
import type { ReviewRequest, Session } from '../../contracts';
import { Button } from '../../previews/evidence-and-claims/primitives';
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
  const [actionChecked, setActionChecked] = useState<Record<string, boolean>>({});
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

  ];
  return <section aria-labelledby="decision-brief-heading" className="peak-stack">
    <h2 id="decision-brief-heading" tabIndex={-1} className="peak-sr-only">Decision Brief</h2>
    {(!result || needsRecheck) && <div className="peak-notice" role="status"><strong>{needsRecheck ? '이전 조건에서 기록한 판단입니다.' : '현재 계산 결과가 없습니다.'}</strong><p>입력이 바뀌면 이전 결과를 현재 결과로 표시하지 않습니다. Finance에서 현재 조건으로 다시 계산하세요.</p><a className="peak-button" href="#/finance">Finance에서 재계산</a></div>}
    <div className="peak-decision-grid">
      <div className="peak-decision-context">
        <section className="card peak-decision-block"><h3>대상</h3><dl>{facts.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl><p className="muted" style={{ marginTop: 20 }}>Observed · 사업지 원천과 관측 범위는 근거에서 확인하세요. 선택한 사업지의 공식 관계가 확인되었다는 뜻은 아닙니다.</p></section>
        <section className="card peak-decision-block"><h3>가정</h3>{!session && restoredRequest && <p className="muted">임시 보관한 입력입니다. 세션 재구성 후 현재 입력으로 재계산하세요.</p>}<dl>{[
          ['일반분양 단가 (원/세대)', values?.scenario.price_rows[0].price_krw],
          ['공사비 단가 (원/m²)', values?.scenario.construction_rate_krw_m2],
          ['연 금리 (bps)', values?.finance.loan.annual_rate_bps.value],
          ['건축면적 (m²)', values?.plan.areas.building_footprint_m2],
          ['공사 기간', '미확인 · 계산 기간과 별도'],
          ['일반분양 물량', request?.plan.products.length === 1 ? request.plan.products[0].units : '복수 주택형 · 개별 확인'],
          ['필지 경계', '확인 필요 · 법적 판본 미확정'],
        ].map(([label, value]) => <div key={String(label)}><dt>{label}</dt><dd>{value ?? '미입력'}</dd></div>)}</dl><p className="muted" style={{ marginTop: 20 }}>Assumed · 개발 물량·가격·공사비·금융 조건은 미검증 가정입니다. 건축면적과 공사비 기준면적을 구분합니다.</p></section>
        <section className="card peak-decision-block"><h3>결과</h3><p className="muted">Derived · {result ? '현재 입력의 API 계산 결과 · scenario_only' : '현재 입력의 결과 미산정'}</p><dl>{[
          ['가정 매출', amount(result?.economics.revenue)], ['범위 내 사업이익', amount(result?.economics.project_profit)],
          ['상환 전 최대 차입잔액', amount(funding?.peakDebt)], ['누적 지급 이자', amount(funding?.paidInterest)],
          ['최대 월말 부족액', amount(result?.maximum_cash_deficit)], ['첫 월말 자금 부족', result ? result.periods.find(period => period.cash_deficit > 0)?.month ?? '계산 기간 내 없음' : '미산정'],
        ].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
          <div className="peak-decision-compare"><h4>기본 조건과 비교 조건</h4>
            <ComparisonSummary brief comparison={currentPair} a={a} b={currentPair ? result : null} />
            {!currentPair && <p className="muted">동일 사업지·계획에서 검증된 A/B 비교가 없습니다 · 스트레스 결과를 임의로 표시하지 않습니다</p>}
          </div>
          {timing && <details><summary>일반분양 수납 검토 근거</summary><p>scenario_only · 첫 월말 부족 {timing.scenarios.baseline.first_shortfall_month ?? '없음'} / {timing.scenarios.alternative.first_shortfall_month ?? '없음'} · 최대 부족액 차이 {comparisonAmount(timing.metrics.maximum_cash_deficit.delta)}원</p><SalesTimingAssumptions reply={timing} /><p>월별 계약·수납 실적 미확인. 39세대와 1세대 재공급 공고는 각 시점의 모집 물량입니다.</p><ul>{timing.diligence.map(item => <li key={item}>{item}</li>)}</ul></details>}
        </section>
        <section className="peak-inset peak-decision-block"><h3>제약</h3><p className="peak-notice">법적 적용 미판정 · 전문가 검토 필요</p><p>Unknown · 공식 구역·법정 면적·최신 인가와 금융약정·실제 법규 적용은 미확인입니다. IRR·DSCR·실제 PF 적격 여부는 판정하지 않습니다.</p><details><summary>항목별 제약·근거 열람</summary><ClaimBoundary session={session} readerEntry="brief" /><FinanceSafetyDisclosure session={session} current={!!result} /></details>
          {review.decision && <details open={!!needsRecheck}><summary>판단 당시·현재 근거 비교</summary><BriefEvidence title="판단 당시 근거" evidence={recordedEvidence} /><BriefEvidence title="현재 근거" evidence={currentEvidence} />{recheck === 'evidence_changed' && <p role="status">판단 당시와 현재의 원천이 다릅니다. 출처와 판본을 다시 확인하세요.</p>}{recheck === 'current_unavailable' && <p role="status">현재 원천을 다시 조회해 판단 당시 근거와 대조하세요.</p>}</details>}
        </section>
        <section className="card peak-decision-block"><h3>다음 행동</h3><ol className="peak-next-steps">{[
          ['사업지·적용 판본 확인', '승인 면적과 변경대비표, 공식 식별·공간·인가판본 근거를 확인합니다.'],
          ['금융 가정 재검토', '비용 범위·VAT, 수납 일정, 차주·인출·상환·금리 근거를 확인합니다.'],
          ['검토 판단 기록', '검토 계속·조건 수정·보류 중 하나를 직접 고릅니다.'],
        ].map(([title, description]) => <li key={title}>
          <label className="peak-decision-task"><input type="checkbox" checked={!!actionChecked[title]} onChange={event => setActionChecked(value => ({ ...value, [title]: event.target.checked }))} />
            <span><strong>{title}</strong><p>{description}</p></span></label>
        </li>)}</ol><p className="muted">체크는 이 화면의 임시 확인 표시이며 공유된 완료 상태가 아닙니다</p></section>
      </div>
      <aside className="card peak-decision-form"><h3>결정 지원</h3><fieldset disabled={busy || !editable}><legend className="peak-sr-only">수동 검토</legend>
        <div className="peak-decision-choices">{[
          ['continue', '검토 계속', '현재 조건을 바탕으로 추가 검토합니다.'], ['revise', '조건 수정', '가정이나 개발안을 바꿔 다시 봅니다.'], ['hold', '보류', '필요한 자료나 조건을 확인할 때까지 보류합니다.'],
        ].map(([key, label, detail]) => <label className="peak-decision-choice" key={key}><input type="radio" name="review-decision" value={key} checked={review.decision === key} onChange={() => { saveHistory(); onChange({ ...review, decision: key as Decision, judgmentEvidence: currentEvidence }); }} /><span><strong>{label}</strong><small>{detail}</small></span></label>)}</div>
        <label>판단 메모<textarea value={review.note} maxLength={2000} rows={5} onBlur={() => { noteEditing.current = false; }} onChange={event => { if (!noteEditing.current) saveHistory(); noteEditing.current = true; onChange({ ...review, note: event.target.value }); }} /></label>
        <div className="actions"><Button kind="primary" disabled={!review.decision || !review.note.trim()} onClick={onRetrySave}>판단 저장</Button><Button disabled={!history.length} onClick={() => { const previous = history.at(-1); if (previous) { onChange(previous, 'undo'); setHistory(history.slice(0, -1)); } }}>되돌리기</Button></div>
        {review.decision && <Button onClick={() => { saveHistory(); onChange({ ...review, decision: '', judgmentEvidence: null }); }}>판단 선택 해제</Button>}
        {needsRecheck && <div className="judgment-status"><p role="status">이전 조건에서 기록한 판단</p>{onReconfirm && <Button onClick={() => { saveHistory(); onReconfirm(); }}>현재 조건으로 재확인</Button>}</div>}
        {review.decision && !needsRecheck && result && <p className="muted" role="status">현재 조건에서 확인한 판단</p>}
      </fieldset>
      {storageUnavailable ? <div className="peak-notice peak-error"><p role="status">판단과 메모를 저장하지 못했습니다. 현재 화면 입력을 확인하고 다시 저장하세요.</p><Button disabled={busy} onClick={onRetrySave}>판단·메모 다시 저장</Button></div> : <p className="muted" style={{ marginTop: 20 }}>입력·판단·메모는 동일 탭에 자동 임시 보관됩니다. 세션 재구성 후 현재 입력으로 다시 계산하세요.</p>}
      <p className="muted">이 판단은 법적·금융 판단을 대신하지 않습니다. 이전 판단과 현재 계산을 구분하며 영구 보관·공식 승인 이력은 제공하지 않습니다.</p>
      </aside>
    </div>
  </section>;
}
