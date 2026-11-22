import { createContext, useContext, useEffect, useLayoutEffect, useState, type ReactNode } from 'react';
import { Landing } from '../../features/landing/Landing';
export const pages = ['landing', 'home', 'atlas', 'screening', 'spatial', 'finance', 'decision'] as const;
export type WorkspacePage = typeof pages[number];
export function pageFromHash(hash: string): WorkspacePage | null {
  if (!hash || hash === '#/') return 'landing';
  const candidate = hash.replace(/^#\//, '');
  return pages.find(page => page === candidate) ?? null;
}
const WorkspaceContext = createContext<{
  page: WorkspacePage;
  navigate: (page: WorkspacePage) => void;
  setProject: (label: string) => void;
} | null>(null);
export function useWorkspace() {
  const value = useContext(WorkspaceContext);
  if (!value) throw Error('WorkspaceShell is required');
  return value;
}
export function WorkspaceShell({
  children
}: {
  children: ReactNode;
}) {
  const [page, setPage] = useState<WorkspacePage>(() => pageFromHash(location.hash) ?? 'landing');
  const [project, setProject] = useState('검토 대상 미선택');
  function navigate(next: WorkspacePage) {
    const hash = next === 'landing' ? '#/' : `#/${next}`;
    if (location.hash !== hash) location.hash = hash;
    setPage(next);
  }
  useEffect(() => {
    function changed() {
      const next = pageFromHash(location.hash);
      if (next) setPage(next);
      // Existing evidence/finance anchors are handled by the browser within a page.
    }
    addEventListener('hashchange', changed);
    return () => removeEventListener('hashchange', changed);
  }, []);
  useLayoutEffect(() => {
    document.title = `peak · ${{
      landing: '정비사업 개발 검토',
      home: '업무 홈',
      atlas: '후보 탐색',
      screening: '자료 확인',
      spatial: 'Spatial Studio',
      finance: '사업수지',
      decision: '판단 기록'
    }[page]}`;
    if (location.hash.startsWith('#/')) {
      const heading = document.querySelector<HTMLElement>('[data-workspace-page]:not([hidden]) h1');
      heading?.focus({
        preventScroll: true
      });
      window.scrollTo(0, 0);
    }
  }, [page]);
  const navLink = (target: WorkspacePage, label: string, home = false) => <a href={`#/${target}`} aria-current={page === target ? 'page' : undefined} className={home ? 'peak-nav-home' : 'peak-nav-link'}>
    {home && <StageIcon icon="home" active={page === 'home'} />}{label}
  </a>;
  return <WorkspaceContext value={{
    page,
    navigate,
    setProject
  }}>
    <div className="peak-app" onClick={event => {
      const link = (event.target as HTMLElement).closest('a');
      const target = link?.getAttribute('href');
      const destinations: Record<string, WorkspacePage> = {
        '#scenario-comparison-heading': 'finance',
        '#run-validity-heading': 'finance',
        '#finance-inputs': 'finance',
        '#workspace-entry-heading': 'home',
        '#decision-brief-heading': 'decision'
      };
      if (!target || !destinations[target]) return;
      event.preventDefault();
      navigate(destinations[target]);
      requestAnimationFrame(() => {
        const element = document.querySelector<HTMLElement>(target);
        element?.focus();
        element?.scrollIntoView({
          block: 'start'
        });
      });
    }}>
      <a className="peak-skip" href={page === 'landing' ? '#landing-main' : '#workspace-main'}>본문으로 바로가기</a>
      {page === 'landing' && <Landing />}
      <div className="peak-workspace" hidden={page === 'landing'}>
        <aside className="peak-sidebar">
          <a className="peak-wordmark" href="#/">peak</a>
          <a className="peak-project" href="#/home"><small>사업</small><strong>{project}</strong></a>
          <nav aria-label="peak 작업 흐름">
            {navLink('home', '업무 홈', true)}
            <p className="peak-nav-caption">작업 단계</p>
            <div className="peak-nav-group">
              <div className="peak-stage"><StageIcon icon="pin" active={page === 'atlas' || page === 'screening'} />Opportunity · 후보 탐색</div>
              {navLink('atlas', 'Atlas · 후보 목록')}{navLink('screening', 'Screening · 자료 확인')}
            </div>
            <div className="peak-nav-group">
              <div className="peak-stage"><StageIcon icon="cube" active={page === 'spatial' || page === 'finance'} />Deal Studio · 개발안</div>
              {navLink('spatial', 'Spatial Studio · 물량 편집·A/B')}{navLink('finance', 'Finance · 사업수지')}
            </div>
            <div className="peak-nav-group">
              <div className="peak-stage"><StageIcon icon="flag" active={page === 'decision'} />Decision · 판단 기록</div>
              {navLink('decision', 'Decision Brief')}
            </div>
          </nav>
        </aside>
        <main id="workspace-main" className="peak-main" tabIndex={-1}>
          {children}
          <footer className="peak-workspace-footer">가정 기반 검토 화면입니다. 실제 법적 적용·PF 적격 여부를 판정하지 않습니다. 입력·판단·메모는 동일 탭에 임시 보관되며 계산 결과는 복원하지 않습니다.</footer>
        </main>
      </div>
    </div>
  </WorkspaceContext>;
}
function StageIcon({
  icon,
  active
}: {
  icon: 'home' | 'pin' | 'cube' | 'flag';
  active: boolean;
}) {
  const path = {
    home: <><path d="M4 11l8-6 8 6v8H4z" /><path d="M10 19v-5h4v5" /></>,
    pin: <><path d="M12 20s-6-5.3-6-10a6 6 0 0 1 12 0c0 4.7-6 10-6 10z" /><circle cx="12" cy="10" r="2.2" /></>,
    cube: <><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z" /><path d="M4 7.5l8 4.5 8-4.5M12 12v9" /></>,
    flag: <path d="M6 21V4M6 4h11l-2.5 4L17 12H6" />
  }[icon];
  return <span className={`peak-stage-icon${active ? ' is-active' : ''}`} aria-hidden="true"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round">{path}</svg></span>;
}
export function PageHeading({
  eyebrow,
  title,
  children,
  meta
}: {
  eyebrow: string;
  title: string;
  children: ReactNode;
  meta?: ReactNode;
}) {
  return <div className="peak-page-heading"><p className="eyebrow">{eyebrow}</p><h1 tabIndex={-1}>{title}</h1><p className="peak-lead">{children}</p>{meta && <p className="muted">{meta}</p>}</div>;
}
export function EmptyReview({
  onStart,
  busy
}: {
  onStart: () => void;
  busy: boolean;
}) {
  return <section className="card peak-empty"><h2>검토할 대상을 먼저 정하세요</h2><p>후보를 선택해 연결하거나, 사업지와 별도로 범위를 정한 가정으로 검토할 수 있습니다.</p><div className="actions"><a className="peak-button" href="#/atlas">후보 탐색 열기</a><button type="button" disabled={busy} onClick={onStart}>가정 분석 열기</button></div></section>;
}
