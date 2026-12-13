import { useEffect, useId, useRef, useState } from 'react';
import type { AxArtifactId, AxConversationTurn, AxReviewSession, AxWorkspaceMode } from './types';

interface Props {
  session: AxReviewSession;
  workspaceMode: AxWorkspaceMode;
  activeArtifact: AxArtifactId | null;
  onSendMessage: (message: string) => void;
  onOpenArtifact: (artifactId: AxArtifactId) => void;
  onOpenWorkspace: () => void;
}

export function AxConversationPane({
  session,
  workspaceMode,
  activeArtifact,
  onSendMessage,
  onOpenArtifact,
  onOpenWorkspace,
}: Props) {
  const [draft, setDraft] = useState('');
  const streamRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const inputId = useId();
  const prevTurnCount = useRef(session.turns.length);

  useEffect(() => {
    if (session.turns.length > prevTurnCount.current && streamRef.current) {
      streamRef.current.scrollTop = streamRef.current.scrollHeight;
    }
    prevTurnCount.current = session.turns.length;
  }, [session.turns.length]);

  function submitDraft(text = draft) {
    const trimmed = text.trim();
    if (!trimmed) return;
    onSendMessage(trimmed);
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
          <span className="ax-pane-meta">
            {session.site ? `${session.site.name}에 연결됨` : '사업지 미연결 · 일반 검토'}
          </span>
        </div>
        {workspaceMode === 'closed' && (
          <button type="button" className="ax-subtle-btn" onClick={onOpenWorkspace}>
            작업 공간 열기 ↗
          </button>
        )}
      </div>

      <div className="ax-conv-stream" ref={streamRef}>
        {session.turns.map(turn => (
          <ConversationTurnItem
            key={turn.id}
            turn={turn}
            workspaceOpen={workspaceMode !== 'closed'}
            activeArtifact={activeArtifact}
            onOpenArtifact={onOpenArtifact}
            onQuickReply={prompt => onSendMessage(prompt)}
          />
        ))}
      </div>

      <div className="ax-conv-footer">
        <div className="ax-followup-row" role="group" aria-label="이어서 검토">
          <span className="ax-followup-label">이어서 검토</span>
          <div className="ax-followup-chips">
            {session.followUpSuggestions.map(item => (
              <button
                key={item.label}
                type="button"
                className="ax-followup-chip"
                onClick={() => onSendMessage(item.prompt)}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <form
          className="ax-conv-composer"
          onSubmit={event => {
            event.preventDefault();
            submitDraft();
          }}
        >
          <label htmlFor={inputId} className="peak-sr-only">
            추가 검토 요청
          </label>
          <textarea
            id={inputId}
            ref={inputRef}
            rows={2}
            value={draft}
            placeholder="추가 검토를 요청하세요…"
            onChange={event => setDraft(event.target.value)}
            onKeyDown={event => {
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                submitDraft();
              }
            }}
          />
          <div className="ax-conv-composer-bar">
            <span className="ax-context-pill">
              {session.workspace.alternativeActive
                ? '대안 A 참조'
                : session.site
                  ? `${session.site.name} 기준`
                  : '일반 조건'}
            </span>
            <button
              type="submit"
              className="peak-button peak-button--primary ax-send-btn"
              disabled={!draft.trim()}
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
  onOpenArtifact,
  onQuickReply,
}: {
  turn: AxConversationTurn;
  workspaceOpen: boolean;
  activeArtifact: AxArtifactId | null;
  onOpenArtifact: (artifactId: AxArtifactId) => void;
  onQuickReply: (prompt: string) => void;
}) {
  if (turn.role === 'user') {
    return (
      <article className="ax-turn is-user" aria-label="내 요청">
        <div className="ax-user-bubble">
          <p>{turn.text}</p>
          <span className="ax-turn-who">나</span>
        </div>
      </article>
    );
  }

  return (
    <article className="ax-turn is-peak" aria-label="PEAK 응답">
      <div className="ax-peak-label">PEAK</div>
      <p className="ax-peak-text">{turn.text}</p>

      {turn.progress && turn.progress.length > 0 && (
        <ul className="ax-progress-list" aria-label="검토 진행 상태">
          {turn.progress.map(step => (
            <li key={step.label} className={`is-${step.status}`}>
              <span className="ax-progress-mark" aria-hidden="true">
                {step.status === 'done' ? '✓' : step.status === 'blocked' ? '!' : '·'}
              </span>
              <span>{step.label}</span>
              {step.note && <small>{step.note}</small>}
            </li>
          ))}
        </ul>
      )}

      {turn.partialResult && (
        <div className="ax-partial-box">
          <dl className="ax-partial-metrics">
            {turn.partialResult.items.map(item => (
              <div key={item.label}>
                <dt>{item.label}</dt>
                <dd>{item.value}</dd>
                {item.note && <small>{item.note}</small>}
              </div>
            ))}
          </dl>
          {turn.partialResult.excludedNote && (
            <p className="ax-partial-excluded">{turn.partialResult.excludedNote}</p>
          )}
        </div>
      )}

      {turn.conditionChange && (
        <div className="ax-condition-box">
          <strong>{turn.conditionChange.title}</strong>
          <p>{turn.conditionChange.deltaSummary}</p>
          <div className="ax-condition-pair">
            <span>{turn.conditionChange.baselineLabel}</span>
            <span aria-hidden="true">→</span>
            <strong>{turn.conditionChange.proposedLabel}</strong>
          </div>
        </div>
      )}

      {turn.artifactRefs && turn.artifactRefs.length > 0 && (
        <div className="ax-artifact-refs">
          {turn.artifactRefs.map(ref => {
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
                <span className="ax-artifact-card-action">{ref.actionLabel ?? '산출물 열기 ↗'}</span>
              </button>
            );
          })}
        </div>
      )}

      {turn.clarification && (
        <div className="ax-clarification-box">
          <p>{turn.clarification.question}</p>
          <div className="ax-clarification-options">
            {turn.clarification.options.map(option => (
              <button
                key={option.label}
                type="button"
                className="ax-clarification-btn"
                onClick={() => onQuickReply(option.prompt)}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {turn.boundaryNote && <p className="ax-boundary-note">{turn.boundaryNote}</p>}
    </article>
  );
}
