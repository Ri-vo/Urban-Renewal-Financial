import { useEffect, useRef, useState } from 'react';
import { useWorkspace } from '../../shared/design/WorkspaceShell';
import { appendDemoFollowUp, applyDemoAction } from './demo-fixtures';
import { resetDemoAxReview, resolveAxReviewRoute, saveAxReviewState, startDemoAxReview } from './ax-session-store';
import { AxConversationPane } from './AxConversationPane';
import { LiveAxReviewWorkspace } from './LiveAxReviewWorkspace';
import { AxWorkspacePane } from './AxWorkspacePane';
import type { AxArtifactId, AxDemoActionId, AxReviewState, AxWorkspaceMode } from './types';

export function AxReviewWorkspace() {
  const { page, axReviewId } = useWorkspace();
  if (page !== 'ax-review') return null;
  if (axReviewId && axReviewId !== 'demo') return <LiveAxReviewWorkspace key={axReviewId} id={axReviewId} />;
  return <DemoWorkspace />;
}

function DemoWorkspace() {
  const { page, axReviewId, navigate, navigateAxReview } = useWorkspace();
  const [state, setState] = useState<AxReviewState | null>(() =>
    page === 'ax-review' ? resolveAxReviewRoute(axReviewId) ?? null : null,
  );
  const [workspaceMode, setWorkspaceMode] = useState<AxWorkspaceMode>('closed');
  const [highlightedArtifact, setHighlightedArtifact] = useState<AxArtifactId | null>(null);
  const [scrollTrigger, setScrollTrigger] = useState<{ artifactId: AxArtifactId; seq: number } | null>(null);
  const highlightTimer = useRef<number | null>(null);
  const loadedRouteRef = useRef<string | null>(null);

  useEffect(() => {
    if (page !== 'ax-review') return;
    const resolved = resolveAxReviewRoute(axReviewId) ?? null;
    setState(resolved);
    const routeKey = `${axReviewId ?? ''}:${resolved?.kind ?? 'missing'}`;
    if (routeKey !== loadedRouteRef.current) {
      loadedRouteRef.current = routeKey;
      setWorkspaceMode('closed');
      setHighlightedArtifact(null);
      setScrollTrigger(null);
    }
  }, [page, axReviewId]);

  useEffect(() => () => {
    if (highlightTimer.current !== null && typeof window !== 'undefined') {
      window.clearTimeout(highlightTimer.current);
    }
  }, []);

  if (page !== 'ax-review') return null;

  if (!state) {
    return (
      <div className="ax-review-shell ax-empty-shell" data-workspace-page="ax-review">
        <section className="card peak-empty">
          <h1 tabIndex={-1}>검토 세션을 찾을 수 없습니다</h1>
          <p className="muted">
            요청하신 경로에 연결된 AX 검토 세션이 없습니다. 백엔드 세션 저장소가 연결되기 전에는 전용 시연 예시 경로에서만 작업 공간을 확인할 수 있습니다.
          </p>
          <div className="actions">
            <button type="button" className="peak-button" onClick={() => navigate('home')}>
              업무 홈으로 돌아가기
            </button>
            <button type="button" className="peak-button peak-button--primary" onClick={() => navigateAxReview(startDemoAxReview())}>
              시연 예시 보기 ↗
            </button>
          </div>
        </section>
      </div>
    );
  }

  function focusArtifact(artifactId: AxArtifactId) {
    if (!state?.workspace) return;
    if (workspaceMode === 'closed') setWorkspaceMode('split');
    setHighlightedArtifact(artifactId);
    setScrollTrigger(prev => ({ artifactId, seq: (prev?.seq ?? 0) + 1 }));
    if (typeof window !== 'undefined') {
      if (highlightTimer.current !== null) window.clearTimeout(highlightTimer.current);
      highlightTimer.current = window.setTimeout(() => {
        setHighlightedArtifact(current => (current === artifactId ? null : current));
      }, 2200);
    }
  }

  function handleDemoAction(action: AxDemoActionId) {
    if (!state) return;
    const { nextState, targetArtifact } = applyDemoAction(state, action);
    setState(nextState);
    saveAxReviewState(nextState);
    if (workspaceMode !== 'closed') focusArtifact(targetArtifact);
  }

  function handleResetDemo() {
    const fresh = resetDemoAxReview();
    setState(fresh);
    setHighlightedArtifact(null);
  }

  function handleSendMessage(text: string) {
    if (!state) return;
    const next = appendDemoFollowUp(state, text);
    setState(next);
    saveAxReviewState(next);
  }

  const ws = state.workspace;

  return (
    <div className="ax-review-shell" data-workspace-page="ax-review">
      <header className="ax-context-bar">
        <div className="ax-context-left">
          <div className="ax-breadcrumb">
            <button type="button" className="ax-breadcrumb-link" onClick={() => navigate('home')}>
              ← 업무 홈
            </button>
            <span aria-hidden="true">/</span>
            <span>{state.kind === 'demo' ? '사업 검토 · UX 시연 예시' : '사업 검토 · AX 미연동'}</span>
          </div>
          <div className="ax-context-title-row">
            <h1 tabIndex={-1}>{ws ? ws.siteName : state.site?.name ?? '자연어 검토 요청'}</h1>
            {state.kind === 'demo' && ws ? (
              <>
                <span className="cv-badge cv-b-brown">시연 예시 · 가상 수치</span>
                <span className="cv-badge cv-b-neutral">{ws.baselineStatusLabel}</span>
              </>
            ) : (
              <span className="cv-badge cv-b-sand">AX 실행 엔진 미연동</span>
            )}
          </div>
        </div>

        <div className="ax-context-actions">
          {state.kind === 'demo' && workspaceMode === 'closed' && (
            <button type="button" className="peak-button" onClick={() => focusArtifact('profile')}>
              작업 공간 열기 ↗
            </button>
          )}
          <button
            type="button"
            className="peak-button"
            disabled
            title="AX 보고서 내보내기는 백엔드 연동 후 지원 예정입니다"
          >
            AX 보고서 (연동 예정)
          </button>
        </div>
      </header>

      <div className="ax-layout" data-mode={ws ? workspaceMode : 'closed'}>
        <AxConversationPane
          state={state}
          workspaceMode={ws ? workspaceMode : 'closed'}
          activeArtifact={highlightedArtifact}
          onSendMessage={handleSendMessage}
          onDemoAction={handleDemoAction}
          onResetDemo={handleResetDemo}
          onOpenArtifact={focusArtifact}
          onOpenWorkspace={() => focusArtifact('profile')}
          onOpenDemo={() => navigateAxReview(startDemoAxReview())}
        />
        {ws && (
          <AxWorkspacePane
            workspace={ws}
            mode={workspaceMode}
            highlightedArtifact={highlightedArtifact}
            scrollTrigger={scrollTrigger}
            onSelectArtifact={focusArtifact}
            onToggleExpand={() => setWorkspaceMode(prev => (prev === 'expanded' ? 'split' : 'expanded'))}
            onCollapse={() => setWorkspaceMode('closed')}
            onActivateAlternative={() => {
              handleDemoAction('alternative');
              focusArtifact('comparison');
            }}
          />
        )}
      </div>
    </div>
  );
}
