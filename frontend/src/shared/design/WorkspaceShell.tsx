import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { Landing } from '../../features/landing/Landing';
import { axReviewIdFromHash, managementAtlasProjectIdFromHash, managementIdFromHash, pageFromHash, proposalIdFromHash, type WorkspacePage } from './management-model';
import { useManagementProjects, type ManagementState } from './management-projects';
export { pages, pageFromHash } from './management-model';
export type { WorkspacePage } from './management-model';
const WorkspaceContext = createContext<{
  page: WorkspacePage;
  navigate: (page: WorkspacePage) => void;
  navigateAxReview: (id: string) => void;
  axReviewId: string | null;
  management: ManagementState;
  managementProjectId: string | null;
  managementAtlasProjectId: string | null;
  originProposalId: string | null;
  reloadManagement: () => void;
  setManagementNavigationGuard: (guard: (() => boolean) | null) => void;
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
  const [axReviewId, setAxReviewId] = useState(() => axReviewIdFromHash(location.hash));
  const [managementProjectId, setManagementProjectId] = useState(() => managementIdFromHash(location.hash));
  const [managementAtlasProjectId, setManagementAtlasProjectId] = useState(() => managementAtlasProjectIdFromHash(location.hash));
  const [originProposalId, setOriginProposalId] = useState(() => proposalIdFromHash(location.hash));
  const { management, reloadManagement } = useManagementProjects();
  const guard = useRef<(() => boolean) | null>(null);
  const acceptedHash = useRef(location.hash);
  function setManagementNavigationGuard(next: (() => boolean) | null) { guard.current = next; }
  function navigate(next: WorkspacePage) {
    const hash = next === 'landing' ? '#/' : next === 'ax-review' ? '#/ax/review' : `#/${next}`;
    if (location.hash !== hash && guard.current && !guard.current()) return;
    acceptedHash.current = hash;
    if (location.hash !== hash) location.hash = hash;
    setAxReviewId(null);
    setManagementProjectId(null);
    setManagementAtlasProjectId(null);
    setOriginProposalId(null);
    setPage(next);
  }
  function navigateAxReview(id: string) {
    const safeId = /^[A-Za-z0-9_-]{1,128}$/.test(id) ? id : 'default';
    const hash = `#/ax/review/${safeId}`;
    if (location.hash !== hash && guard.current && !guard.current()) return;
    acceptedHash.current = hash;
    if (location.hash !== hash) location.hash = hash;
    setAxReviewId(safeId);
    setManagementProjectId(null);
    setManagementAtlasProjectId(null);
    setOriginProposalId(null);
    setPage('ax-review');
  }
  useEffect(() => {
    function changed() {
      if (location.hash.startsWith('#/') && location.hash !== acceptedHash.current && guard.current && !guard.current()) {
        history.replaceState(history.state, '', acceptedHash.current || location.pathname + location.search);
        return;
      }
      if (location.hash.startsWith('#/')) acceptedHash.current = location.hash;
      const next = pageFromHash(location.hash) ?? (location.hash.startsWith('#/') ? 'landing' : null);
      if (next) {
        setPage(next);
        setAxReviewId(axReviewIdFromHash(location.hash));
        setManagementProjectId(managementIdFromHash(location.hash));
        setManagementAtlasProjectId(managementAtlasProjectIdFromHash(location.hash));
        setOriginProposalId(proposalIdFromHash(location.hash));
      }
      // Existing evidence/finance anchors are handled by the browser within a page.
    }
    addEventListener('hashchange', changed);
    return () => removeEventListener('hashchange', changed);
  }, []);
  useLayoutEffect(() => {
    document.title = `peak · ${{
      landing: '정비사업 개발 검토',
      home: '업무 홈',
      proposals: '받은 제안',
      atlas: '후보 목록',
      screening: '자료 확인',
      spatial: '물량 편집',
      finance: '사업수지·자금',
      reverse: '사업수지·자금',
      decision: '판단 보고서',
      manage: '사업관리',
      'ax-review': '사업 검토'
    }[page]}`;
    if (location.hash.startsWith('#/')) {
      const heading = document.querySelector<HTMLElement>('[data-workspace-page]:not([hidden]) h1');
      heading?.focus({
        preventScroll: true
      });
      window.scrollTo(0, 0);
    }
  }, [page, managementProjectId, managementAtlasProjectId]);
  const ambientRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (page !== 'home') return;
    const layer = ambientRef.current;
    const workspace = layer?.parentElement;
    if (!layer || !workspace) return;
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
    let frame: number | null = null;
    let x = 0, y = 0, targetX = 0, targetY = 0;
    let active = false;
    const paint = () => {
      layer.style.setProperty('--ambient-x', x + 'px');
      layer.style.setProperty('--ambient-y', y + 'px');
    };
    const tick = () => {
      frame = null;
      x += (targetX - x) * 0.15;
      y += (targetY - y) * 0.15;
      if (Math.hypot(targetX - x, targetY - y) > 0.5) {
        paint();
        frame = requestAnimationFrame(tick);
      } else {
        x = targetX; y = targetY;
        paint();
      }
    };
    const hide = () => {
      active = false;
      if (frame !== null) cancelAnimationFrame(frame);
      frame = null;
      layer.style.opacity = '0';
    };
    const move = (event: PointerEvent) => {
      if (event.pointerType === 'touch' ||
          !(event.target instanceof Element) ||
          event.target.closest('.peak-topbar, dialog, [role="dialog"], [aria-modal="true"]')) {
        hide();
        return;
      }
      const bounds = layer.getBoundingClientRect();
      targetX = event.clientX - bounds.left;
      targetY = event.clientY - bounds.top;
      if (!active) {
        x = targetX; y = targetY;
        paint();
        active = true;
      }
      layer.style.opacity = '1';
      if (motion.matches) {
        if (frame !== null) cancelAnimationFrame(frame);
        frame = null;
        x = targetX; y = targetY;
        paint();
      } else if (frame === null) {
        frame = requestAnimationFrame(tick);
      }
    };
    workspace.addEventListener('pointermove', move, true);
    workspace.addEventListener('pointerleave', hide);
    window.addEventListener('blur', hide);
    motion.addEventListener('change', hide);
    return () => {
      workspace.removeEventListener('pointermove', move, true);
      workspace.removeEventListener('pointerleave', hide);
      window.removeEventListener('blur', hide);
      motion.removeEventListener('change', hide);
      hide();
    };
  }, [page]);
  const navLink = (target: WorkspacePage, label: string, icon?: 'home' | 'inbox') => <a href={`#/${target}`} aria-current={(page === target || (target === 'finance' && page === 'reverse')) ? 'page' : undefined} className={icon ? 'peak-nav-home' : 'peak-nav-link'}>
    {icon && <StageIcon icon={icon} active={page === target} />}{label}
  </a>;
  return <WorkspaceContext value={{
    page,
    navigate,
    navigateAxReview,
    axReviewId,
    management, managementProjectId, managementAtlasProjectId, originProposalId, reloadManagement, setManagementNavigationGuard
  }}>
    <div className="peak-app" onClick={event => {
      const link = (event.target as HTMLElement).closest('a');
      const target = link?.getAttribute('href');
      const destinations: Record<string, WorkspacePage> = {
        '#scenario-comparison-heading': 'finance',
        '#run-validity-heading': 'finance',
        '#finance-inputs': 'finance',
        '#finance-summary': 'finance',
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
      <div className="peak-workspace" data-workspace-route={page} hidden={page === 'landing'}>
        {page === 'home' && <div ref={ambientRef} className="peak-ambient-background" aria-hidden="true" />}
        <header className="peak-topbar">
          <a className="peak-logo" href="#/" aria-label="peak 소개로 이동"><img src="/design/peak-v04/peak-logo.png" alt="peak" width={99} height={28} /></a>
          <nav aria-label="peak 작업 흐름">
            {navLink('home', '업무 홈', 'home')}
            {navLink('proposals', '받은 제안', 'inbox')}
            <NavGroup icon="pin" label="후보 탐색" active={page === 'atlas' || page === 'screening'}>{navLink('atlas', '후보 목록')}{navLink('screening', '자료 확인')}</NavGroup>
            <NavGroup icon="cube" label="개발안 검토" active={page === 'spatial' || page === 'finance' || page === 'reverse'}>{navLink('spatial', '물량 편집')}{navLink('finance', '사업수지·자금')}</NavGroup>
            <NavGroup icon="flag" label="판단 기록" active={page === 'decision'}>{navLink('decision', '판단 보고서')}</NavGroup>
            {management.projects.length ? <NavGroup icon="clipboard" label="사업관리" active={page === 'manage' || !!managementAtlasProjectId}>{management.projects.map(project => <a key={project.id} href={`#/manage/${project.id}`} className="peak-nav-link" aria-current={page === 'manage' && managementProjectId === project.id ? 'page' : undefined}>{project.name}</a>)}</NavGroup>
              : <a href="#/manage" className="peak-nav-home" aria-current={page === 'manage' ? 'page' : undefined}><StageIcon icon="clipboard" active={page === 'manage'} />사업관리</a>}
          </nav>
        </header>
        <main id="workspace-main" className="peak-main" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  </WorkspaceContext>;
}
function NavGroup({
  icon,
  label,
  active,
  children
}: {
  icon: 'pin' | 'cube' | 'flag' | 'clipboard';
  label: string;
  active: boolean;
  children: ReactNode;
}) {
  const disclosure = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    function dismiss(event: PointerEvent) {
      const element = disclosure.current;
      if (element?.open && !element.contains(event.target as Node)) element.open = false;
    }
    document.addEventListener('pointerdown', dismiss);
    return () => document.removeEventListener('pointerdown', dismiss);
  }, []);
  function close(element: HTMLDetailsElement) {
    element.open = false;
    element.querySelector('summary')?.focus();
  }
  return <details ref={disclosure} className="peak-nav-group" data-active={active || undefined}
    onPointerEnter={event => {
      if (event.pointerType !== 'mouse') return;
      const element = event.currentTarget;
      for (const sibling of element.parentElement?.querySelectorAll<HTMLDetailsElement>('details.peak-nav-group[open]') ?? []) {
        if (sibling !== element) sibling.open = false;
      }
      element.open = true;
    }}
    onPointerLeave={event => {
      if (event.pointerType === 'mouse' && !event.currentTarget.contains(document.activeElement)) event.currentTarget.open = false;
    }}
    onBlur={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false;
    }}
    onKeyDown={event => {
      if (event.key !== 'Escape' || !event.currentTarget.open) return;
      event.preventDefault();
      close(event.currentTarget);
    }}>
    <summary><StageIcon icon={icon} active={false} /><span>{label}</span></summary>
    <div className="peak-nav-children" onClick={event => {
      if (!(event.target as HTMLElement).closest('a') || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      if (disclosure.current) close(disclosure.current);
    }}>{children}</div>
  </details>;
}
function StageIcon({
  icon,
  active
}: {
  icon: 'home' | 'inbox' | 'pin' | 'cube' | 'flag' | 'clipboard';
  active: boolean;
}) {
  const path = {
    home: <><path d="M4 11l8-6 8 6v8H4z" /><path d="M10 19v-5h4v5" /></>,
    inbox: <><path d="M4 13l2.5-7h11L20 13v6H4z" /><path d="M4 13h4.5l1 2h5l1-2H20" /></>,
    pin: <><path d="M12 20s-6-5.3-6-10a6 6 0 0 1 12 0c0 4.7-6 10-6 10z" /><circle cx="12" cy="10" r="2.2" /></>,
    cube: <><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z" /><path d="M4 7.5l8 4.5 8-4.5M12 12v9" /></>,
    flag: <path d="M6 21V4M6 4h11l-2.5 4L17 12H6" />,
    clipboard: <><path d="M8 4h8v3H8z" /><path d="M8 5.5H5v15h14v-15h-3" /><path d="M8.5 12h7M8.5 16h5" /></>
  }[icon];
  return <span className={`peak-stage-icon${active ? ' is-active' : ''}`} aria-hidden="true"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round">{path}</svg></span>;
}
export function PageHeading({
  eyebrow,
  title,
  children,
  meta
}: {
  eyebrow?: string;
  title: string;
  children?: ReactNode;
  meta?: ReactNode;
}) {
  return <div className="peak-page-heading">{eyebrow && <p className="eyebrow">{eyebrow}</p>}<h1 tabIndex={-1}>{title}</h1>{children && <p className="peak-lead">{children}</p>}{meta && <p className="muted">{meta}</p>}</div>;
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
