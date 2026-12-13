import { useEffect, useRef, useState } from 'react';
import { useWorkspace } from '../../shared/design/WorkspaceShell';
import { applyFollowUpTurn } from './demo-fixtures';
import { getOrHydrateAxReviewSession, saveAxReviewSession } from './ax-session-store';
import { AxConversationPane } from './AxConversationPane';
import { AxWorkspacePane } from './AxWorkspacePane';
import type { AxArtifactId, AxReviewSession, AxWorkspaceMode } from './types';

export function AxReviewWorkspace() {
  const { page, axReviewId, navigate } = useWorkspace();
  const [session, setSession] = useState<AxReviewSession | null>(() =>
    page === 'ax-review' ? getOrHydrateAxReviewSession(axReviewId) : null,
  );
  const [workspaceMode, setWorkspaceMode] = useState<AxWorkspaceMode>('closed');
  const [highlightedArtifact, setHighlightedArtifact] = useState<AxArtifactId | null>(null);
  const [scrollTrigger, setScrollTrigger] = useState<{ artifactId: AxArtifactId; seq: number } | null>(null);
  const [toolsOpen, setToolsOpen] = useState(false);
  const toolsRef = useRef<HTMLDivElement>(null);
  const highlightTimer = useRef<number | null>(null);
  const loadedIdRef = useRef<string | null>(session?.id ?? null);

  useEffect(() => {
    if (page !== 'ax-review') return;
    const loaded = getOrHydrateAxReviewSession(axReviewId);
    setSession(loaded);
    if (loaded.id !== loadedIdRef.current) {
      loadedIdRef.current = loaded.id;
      setWorkspaceMode('closed');
      setHighlightedArtifact(null);
      setScrollTrigger(null);
    }
  }, [page, axReviewId]);

  useEffect(() => {
    if (!toolsOpen || typeof document === 'undefined' || typeof document.addEventListener !== 'function') return;
    function closeOnOutside(event: MouseEvent) {
      if (toolsRef.current && !toolsRef.current.contains(event.target as Node)) {
        setToolsOpen(false);
      }
    }
    document.addEventListener('mousedown', closeOnOutside);
    return () => document.removeEventListener('mousedown', closeOnOutside);
  }, [toolsOpen]);

  useEffect(() => () => {
    if (highlightTimer.current !== null && typeof window !== 'undefined') {
      window.clearTimeout(highlightTimer.current);
    }
  }, []);

  if (page !== 'ax-review' || !session) return null;
  const activeSession = session;

  function focusArtifact(artifactId: AxArtifactId) {
    if (workspaceMode === 'closed') {
      setWorkspaceMode('split');
    }
    setHighlightedArtifact(artifactId);
    setScrollTrigger(prev => ({ artifactId, seq: (prev?.seq ?? 0) + 1 }));
    if (typeof window !== 'undefined') {
      if (highlightTimer.current !== null) window.clearTimeout(highlightTimer.current);
      highlightTimer.current = window.setTimeout(() => {
        setHighlightedArtifact(current => (current === artifactId ? null : current));
      }, 2200);
    }
  }

  function handleSendMessage(text: string) {
    const { nextSession, targetArtifact } = applyFollowUpTurn(activeSession, text);
    setSession(nextSession);
    saveAxReviewSession(nextSession);
    if (targetArtifact && workspaceMode !== 'closed') {
      focusArtifact(targetArtifact);
    }
  }

  function handleActivateAlternative() {
    handleSendMessage('공사비를 200억 높이고 분양가를 100억 조정한 대안 A를 기존 기준안과 비교해 줘.');
    focusArtifact('comparison');
  }

  return (
    <div className="ax-review-shell" data-workspace-page="ax-review">
      <header className="ax-context-bar">
        <div className="ax-context-left">
          <div className="ax-breadcrumb">
            <button type="button" className="ax-breadcrumb-link" onClick={() => navigate('home')}>
              ← 업무 홈
            </button>
            <span aria-hidden="true">/</span>
            <span>사업 검토 · 수주 사전검토</span>
          </div>
          <div className="ax-context-title-row">
            <h1 tabIndex={-1}>{activeSession.workspace.siteName}</h1>
            <span className="cv-badge cv-b-brown">시연 예시 · 가상 수치</span>
            <span className="cv-badge cv-b-neutral">{activeSession.workspace.baselineStatusLabel}</span>
          </div>
        </div>

        <div className="ax-context-actions">
          <div className="ax-tools-menu" ref={toolsRef}>
            <button
              type="button"
              className="peak-button"
              aria-expanded={toolsOpen}
              onClick={() => setToolsOpen(open => !open)}
            >
              직접 검토 도구 ▾
            </button>
            {toolsOpen && (
              <div className="ax-tools-popover" role="menu">
                <button type="button" role="menuitem" onClick={() => { setToolsOpen(false); navigate('atlas'); }}>
                  후보 목록·지도
                </button>
                <button type="button" role="menuitem" onClick={() => { setToolsOpen(false); navigate('screening'); }}>
                  자료 확인
                </button>
                <button type="button" role="menuitem" onClick={() => { setToolsOpen(false); navigate('spatial'); }}>
                  물량 편집
                </button>
                <button type="button" role="menuitem" onClick={() => { setToolsOpen(false); navigate('finance'); }}>
                  사업수지·자금
                </button>
              </div>
            )}
          </div>

          {workspaceMode === 'closed' && (
            <button
              type="button"
              className="peak-button"
              onClick={() => focusArtifact('profile')}
            >
              작업 공간 열기 ↗
            </button>
          )}

          <button
            type="button"
            className="peak-button peak-button--primary"
            onClick={() => navigate('decision')}
          >
            판단 보고서로 →
          </button>
        </div>
      </header>

      <div className="ax-layout" data-mode={workspaceMode}>
        <AxConversationPane
          session={activeSession}
          workspaceMode={workspaceMode}
          activeArtifact={highlightedArtifact}
          onSendMessage={handleSendMessage}
          onOpenArtifact={focusArtifact}
          onOpenWorkspace={() => focusArtifact('profile')}
        />
        <AxWorkspacePane
          workspace={activeSession.workspace}
          mode={workspaceMode}
          highlightedArtifact={highlightedArtifact}
          scrollTrigger={scrollTrigger}
          onSelectArtifact={focusArtifact}
          onToggleExpand={() =>
            setWorkspaceMode(prev => (prev === 'expanded' ? 'split' : 'expanded'))
          }
          onCollapse={() => setWorkspaceMode('closed')}
          onActivateAlternative={handleActivateAlternative}
          onOpenDecisionReport={() => navigate('decision')}
        />
      </div>
    </div>
  );
}
