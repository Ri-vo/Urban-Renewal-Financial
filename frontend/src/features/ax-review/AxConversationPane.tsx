import { useEffect, useId, useRef, useState } from 'react';
import { DEMO_ACTIONS, integratedReviewPrompt } from './demo-fixtures';
import { AxDisplayValue } from './AxWorkspacePane';
import type { AxConversationTurn, AxDemoActionId, AxReviewState, AxWorkspaceMode } from './types';

interface Props {
  state: AxReviewState;
  workspaceMode: AxWorkspaceMode;
  activeArtifact: string | null;
  availableArtifactIds?: readonly string[];
  onSendMessage: (message: string) => void;
  onDemoAction: (action: AxDemoActionId) => void;
  onResetDemo: () => void;
  onOpenArtifact: (artifactId: string) => void;
  onOpenWorkspace: () => void;
  onOpenDemo?: () => void;
  busy?: boolean;
  inputBlocked?: boolean;
  inputBlockedNote?: string;
  promptLabel?: string;
  discovery?: boolean;
  clarification?: { question: string; onDismiss: () => void };

}

export function AxConversationPane({
  state,
  workspaceMode,
  activeArtifact,
  availableArtifactIds,
  onSendMessage,
  onDemoAction,
  onOpenArtifact,
  onOpenWorkspace,
  onOpenDemo, busy, inputBlocked, inputBlockedNote, promptLabel, clarification, discovery,
}: Props) {
  const [draft, setDraft] = useState('');
  const streamRef = useRef<HTMLDivElement>(null);
  const inputId = useId();
  const prevTurnCount = useRef(state.turns.length);

  useEffect(() => {
    if (state.turns.length > prevTurnCount.current && streamRef.current) {
      streamRef.current.scrollTop = streamRef.current.scrollHeight;
    }
    prevTurnCount.current = state.turns.length;
  }, [state.turns.length]);

  const ws = state.workspace;
  const followUps = state.kind === 'live' ? state.turns[state.turns.length - 1]?.followUps : undefined;

  function submitDraft() {
    const trimmed = draft.trim();
    if (!trimmed || busy || inputBlocked) return;
    onSendMessage(draft);
    setDraft('');
  }

  return (
    <section
      className={`ax-conv-pane${workspaceMode === 'closed' ? ' is-centered' : ''}`}
      aria-label="검토 대화"
      hidden={workspaceMode === 'expanded'}
    >
      <div className="ax-pane-head">
        <div>
          <h2>검토 대화</h2>
          <span className="cv-small">
            {state.kind === 'demo'
              ? '시연 예시'
              : state.site
                ? `${state.site.name}`
                : '사업 검토'}
          </span>
        </div>
        {(state.kind === 'demo' || promptLabel) && workspaceMode === 'closed' && (
          <button type="button" className="peak-button ax-chip-btn" onClick={onOpenWorkspace}>
            작업 공간 열기 ↗
          </button>
        )}
      </div>

      <div className="ax-conv-stream" ref={streamRef}>
        {state.turns.map(turn => (
          <ConversationTurnItem
            key={turn.id}
            turn={turn}
            workspaceOpen={workspaceMode !== 'closed'}
            activeArtifact={activeArtifact}
            availableArtifactIds={availableArtifactIds}
            onOpenArtifact={onOpenArtifact}
            onPreReview={state.kind === 'live' && state.site && !discovery && !busy && !inputBlocked && !clarification && turn.id === state.turns[state.turns.length - 1]?.id && turn.boundaryNote?.includes('수주 사전검토')
              ? () => { setDraft(integratedReviewPrompt(state.site?.name)); document.getElementById(inputId)?.focus(); }
              : undefined}
          />
        ))}
      </div>

      <div className="ax-conv-footer">
        {state.kind === 'demo' ? (
          <div className="ax-followup-row" role="group" aria-label="시연 상태 전환">
            <span className="ax-followup-label">시연 기능</span>
            <div className="ax-followup-chips">
              {DEMO_ACTIONS.map(action => (
                <button
                  key={action.id}
                  type="button"
                  className="peak-button ax-chip-btn"
                  onClick={() => onDemoAction(action.id)}
                >
                  {action.label}
                </button>
              ))}
            </div>
          </div>
        ) : onOpenDemo ? (
          <div className="ax-followup-row">
            <button type="button" className="peak-button ax-chip-btn" onClick={onOpenDemo}>
              시연 예시로 작업 공간 보기 ↗
            </button>
          </div>
        ) : null}
        {!busy && !inputBlocked && !clarification && !!followUps?.length && <div className="ax-followup-chips" role="group" aria-label="후속 검토 추천">
          {followUps.map(item => <button key={item.label} type="button" className="peak-button ax-chip-btn"
            onClick={() => { setDraft(item.prompt); document.getElementById(inputId)?.focus(); }}>{item.label}</button>)}
        </div>}
        {busy && <p role="status" className="cv-small ax-review-loading">검토 중<span className="ax-review-loading-dots" aria-hidden="true"><span>.</span><span>.</span><span>.</span></span></p>}
        {clarification && <div className="ax-followup-row">
          <span>{clarification.question}</span>
          <button className="cv-link-button" type="button" disabled={busy} onClick={clarification.onDismiss}>이 질문 건너뛰기</button>
        </div>}

        {inputBlockedNote && <p className="cv-small">{inputBlockedNote}</p>}
        <form className="ax-conv-composer" onSubmit={e => { e.preventDefault(); submitDraft(); }}>
          <label htmlFor={inputId} className="peak-sr-only">추가 검토 요청</label>
          <textarea
            id={inputId}
            rows={2}
            value={draft}
            placeholder={state.kind === 'demo' ? '시연용 입력' : clarification ? '추가 조건을 입력하세요'
              : inputBlockedNote ? '추가 검토 미지원' : discovery ? '새 사업지 탐색 조건을 입력하세요' : '추가 검토 요청을 입력하세요'}
            maxLength={discovery ? 2000 : 4000} disabled={busy || inputBlocked}
            onChange={e => setDraft(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                submitDraft();
              }
            }}
          />
          <div className="ax-conv-composer-bar">
            {(state.kind === 'demo' || clarification) && <span className="cv-badge cv-b-neutral">
              {state.kind === 'demo'
                ? ws?.alternativeActive
                  ? '시연 예시 · 대안 A 참조'
                  : '시연 예시'
                : '추가 확인 답변'}
            </span>}
            <button
              type="submit"
              className="peak-button peak-button--primary ax-send-btn"
              disabled={!draft.trim() || busy || inputBlocked}
              aria-label="검토 요청 전송"
            >
              ↑
            </button>
          </div>
        </form>
      </div>
    </section>
  );
}

function ConversationTurnItem({
  turn,
  workspaceOpen,
  activeArtifact,
  availableArtifactIds,
  onOpenArtifact,
  onPreReview,
}: {
  turn: AxConversationTurn;
  workspaceOpen: boolean;
  activeArtifact: string | null;
  availableArtifactIds?: readonly string[];
  onOpenArtifact: (artifactId: string) => void;
  onPreReview?: () => void;
}) {
  if (turn.role === 'user') {
    return (
      <article className="ax-turn is-user" aria-label="내 요청">
        <div className="ax-user-bubble">
          <p>{turn.text}</p>
        </div>
      </article>
    );
  }

  const blocked = turn.progress?.filter(step => step.status === 'blocked') ?? [];
  const singleBlocked = blocked.length === 1 && turn.progress?.length === 1;
  const genericFailure = /^(진행 불가|실행 실패|검토 결과 확인 필요) 상태입니다\.$/.test(turn.text);
  const conciseFailure = singleBlocked && genericFailure && !!turn.boundaryNote;
  const failureNote = turn.boundaryNote === '현재 사업지의 기준 입력 또는 계산 조건이 부족해 해당 검토를 실행하지 못했습니다. 수주 사전검토로 가용 자료와 누락 조건을 먼저 확인해 주세요.'
    ? '현재 확보된 사업 정보 또는 계산 조건이 부족해 검토를 완료하지 못했습니다. 수주 사전검토를 통해 가용 자료와 필요한 조건을 확인할 수 있습니다.'
    : turn.boundaryNote;

  return (
    <article className="ax-turn is-peak" aria-label="PEAK 응답">
      <div className="ax-peak-label">
        <svg width="17" height="17" viewBox="0 0 20 20" fill="none" aria-hidden="true">
          <path d="M10 1.5 12.3 7.7 18.5 10 12.3 12.3 10 18.5 7.7 12.3 1.5 10 7.7 7.7Z" fill="currentColor" />
        </svg>
        PEAK
      </div>
      <p className="ax-peak-text">
        {singleBlocked && <span className="ax-progress-mark" aria-label="미완료">×</span>}
        {conciseFailure ? failureNote : turn.text}
      </p>

      {blocked.length > 0 && !singleBlocked && (
        <ul className="ax-progress-list" aria-label="미완료 검토">
          {blocked.map((step, index) => (
            <li key={index} className="is-blocked">
              <span className="ax-progress-mark" aria-hidden="true">×</span>
              <span>{step.label}{step.note && <small>{step.note}</small>}</span>
            </li>
          ))}
        </ul>
      )}
      {singleBlocked && blocked[0]?.note && !['진행 불가', '실행 실패', '결과 확인 필요'].includes(blocked[0].note) &&
        <p className="cv-small ax-boundary-note">{blocked[0].note}</p>}

      {!!turn.partialItems?.length && (
        <div className="ax-inset-box ax-partial-box">
          <dl className="ax-partial-metrics">
            {turn.partialItems.map(item => (
              <div key={item.label}>
                <dt>{item.label}</dt>
                <dd className="cv-num"><AxDisplayValue value={item.value} /></dd>
                {item.note && <small>{item.note}</small>}
              </div>
            ))}
          </dl>
          {turn.excludedNote && <p className="ax-partial-excluded">{turn.excludedNote}</p>}
        </div>
      )}

      {!turn.partialItems?.length && turn.excludedNote && <p className="cv-small">{turn.excludedNote}</p>}
      {turn.artifactRefs?.filter(ref => !availableArtifactIds || availableArtifactIds.includes(ref.artifactId)).map(ref => {
        const isActive = workspaceOpen && activeArtifact === ref.artifactId;
        return (
          <button
            key={`${turn.id}-${ref.artifactId}-${ref.title}`}
            type="button"
            className={`ax-artifact-card${ref.tone === 'alternative' ? ' is-alt' : ''}${isActive ? ' is-active' : ''}`}
            onClick={() => onOpenArtifact(ref.artifactId)}
          >
            <span className="ax-artifact-card-body">
              <strong>{ref.title}</strong>
              <span>{ref.subtitle}</span>
            </span>
            <span className="ax-artifact-card-action" aria-hidden="true">↗</span>
            <span className="peak-sr-only">{(ref.actionLabel ?? '산출물 열기').replace(/\s*↗$/, '')}</span>
          </button>
        );
      })}

      {!conciseFailure && failureNote && <p className="cv-small ax-boundary-note">{failureNote}</p>}
      {onPreReview && <div><button type="button" className="peak-button ax-chip-btn" onClick={onPreReview}>수주 사전검토 →</button></div>}
    </article>
  );
}
