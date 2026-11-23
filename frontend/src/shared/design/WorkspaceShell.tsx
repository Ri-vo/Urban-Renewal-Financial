import { createContext, useContext, useEffect, useLayoutEffect, useState, type ReactNode } from 'react';
import { Landing } from '../../features/landing/Landing';
import { PeakLogo } from './PeakLogo';
import { useManagementProjects, type ManagementState } from './management-projects';
export const pages = ['landing', 'home', 'atlas', 'screening', 'spatial', 'finance', 'decision', 'management'] as const;
export type WorkspacePage = typeof pages[number];
export function pageFromHash(hash: string): WorkspacePage | null {
  if (!hash || hash === '#/') return 'landing';
  if (/^#\/management\/[A-Za-z0-9-]{1,128}$/.test(hash)) return 'management';
  const candidate = hash.replace(/^#\//, '');
  return pages.find(page => page === candidate) ?? null;
}
const WorkspaceContext = createContext<{
  page: WorkspacePage;
  navigate: (page: WorkspacePage) => void;
  management: ManagementState;
  reloadManagement: () => void;
  managementProjectId: string | null;
  openManagement: (projectId: string) => void;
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
  const { management, reloadManagement } = useManagementProjects();
  const [managementProjectId, setManagementProjectId] = useState<string | null>(() => /^#\/management\/([A-Za-z0-9-]{1,128})$/.exec(location.hash)?.[1] ?? null);
  function navigate(next: WorkspacePage) {
    const hash = next === 'landing' ? '#/' : `#/${next}`;
    if (location.hash !== hash) location.hash = hash;
    setPage(next);
  }
  function openManagement(projectId: string) {
    if (!/^[A-Za-z0-9-]{1,128}$/.test(projectId)) return;
    setManagementProjectId(projectId);
    location.hash = '#/management/' + projectId;
    setPage('management');
  }
  useEffect(() => {
    function changed() {
      const next = pageFromHash(location.hash);
      if (next) setPage(next);
      if (next === 'management') setManagementProjectId(/^#\/management\/([A-Za-z0-9-]{1,128})$/.exec(location.hash)?.[1] ?? null);
      // Existing evidence/finance anchors are handled by the browser within a page.
    }
    addEventListener('hashchange', changed);
    return () => removeEventListener('hashchange', changed);
  }, []);
  useLayoutEffect(() => {
    document.title = `peak · ${{
      landing: '정비사업 개발 검토',
      home: '업무 홈',
      atlas: '사업지 탐색',
      screening: '확인 항목 점검',
      spatial: '물량 편집',
      finance: '사업수지',
      decision: '판단과 근거',
      management: '정비 사업 관리'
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
    management,
    reloadManagement,
    managementProjectId,
    openManagement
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
          <a className="peak-wordmark" href="#/" aria-label="peak 소개"><PeakLogo /></a>
          <nav aria-label="peak 작업 흐름">
            {navLink('home', '업무 홈', true)}
            <p className="peak-nav-caption">작업 단계</p>
            <NavGroup title="후보 탐색" icon="pin" active={page === 'atlas' || page === 'screening'}>
              {navLink('atlas', '후보 목록·지도')}{navLink('screening', '자료 확인')}
            </NavGroup>
            <NavGroup title="개발안 검토" icon="cube" active={page === 'spatial' || page === 'finance'}>
              {navLink('spatial', '물량 편집·A/B 비교')}{navLink('finance', '사업수지·자금')}
            </NavGroup>
            <NavGroup title="판단 기록" icon="flag" active={page === 'decision'}>
              {navLink('decision', '판단 보고서')}
            </NavGroup>
            <NavGroup title="사업관리" icon="clipboard" active={page === 'management'}>
              {management.status === 'ready' ? (management.projects.length ? management.projects.map(project =>
                <button type="button" className="peak-nav-link peak-management-nav-item" aria-current={page === 'management' && managementProjectId === project.id ? 'page' : undefined} key={project.id} onClick={() => openManagement(project.id)}>제안 {project.proposalId}</button>
              ) : <span className="peak-management-nav-empty">등록된 관리 사업 없음</span>) :
                <span className="peak-management-nav-empty" role="status">{management.status === 'loading' ? '관리 사업 확인 중' : management.status === 'unconfigured' ? '사업관리 저장소 미설정' : '관리 사업 조회 실패'}</span>}
            </NavGroup>
          </nav>
        </aside>
        <main id="workspace-main" className="peak-main" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  </WorkspaceContext>;
}
function NavGroup({ title, icon, active, children }: {
  title: string;
  icon: 'pin' | 'cube' | 'flag' | 'clipboard';
  active: boolean;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(true);
  useEffect(() => {
    if (active) setOpen(true);
  }, [active]);
  return <details className="peak-nav-group" open={open} onToggle={event => setOpen(event.currentTarget.open)}>
    <summary className="peak-stage"><StageIcon icon={icon} active={active} />{title}
      <svg className="peak-nav-chevron" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
        <path d="m4 6 4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.5" />
      </svg>
    </summary>
    <div className="peak-nav-children">{children}</div>
  </details>;
}

function StageIcon({
  icon,
  active
}: {
  icon: 'home' | 'pin' | 'cube' | 'flag' | 'clipboard';
  active: boolean;
}) {
  const path = {
    home: <><path d="M4 11l8-6 8 6v8H4z" /><path d="M10 19v-5h4v5" /></>,
    pin: <><path d="M12 20s-6-5.3-6-10a6 6 0 0 1 12 0c0 4.7-6 10-6 10z" /><circle cx="12" cy="10" r="2.2" /></>,
    cube: <><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z" /><path d="M4 7.5l8 4.5 8-4.5M12 12v9" /></>,
    flag: <path d="M6 21V4M6 4h11l-2.5 4L17 12H6" />,
    clipboard: <><rect x="5" y="4" width="14" height="17" rx="2" /><path d="M9 4h6v3H9z" /></>
  }[icon];
  return <span className={`peak-stage-icon${active ? ' is-active' : ''}`} aria-hidden="true"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round">{path}</svg></span>;
}
export function PageHeading({
  title,
  children
}: {
  title: string;
  children?: ReactNode;
}) {
  return <div className="peak-page-heading"><h1 tabIndex={-1}>{title}</h1>{children && <p className="peak-lead">{children}</p>}</div>;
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
