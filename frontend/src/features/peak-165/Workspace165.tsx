import { useState, type ReactNode, type RefObject } from 'react';

/**
 * React presentation adapted from #165:
 * docs/design/peak-v0.4/source/Workspace.dc.html and Workspace-Review.dc.html.
 * Do not put session, registry, calculation, or API handling in these components.
 */
export type Workspace165Tab = 'start' | 'existing';
export type Count165 = { label: string; value: number | null };
export type Entry165 = {
  id: 'atlas' | 'proposal' | 'assumed';
  eyebrow: string;
  title: string;
  description: string;
  actionLabel: string;
  onOpen: () => void;
};
export type Managed165 = {
  id: string;
  title: string;
  baselineVersion: number;
};
export type ManagedState165 =
  | { status: 'loading' | 'error' | 'unconfigured'; projects: Managed165[] }
  | { status: 'ready'; projects: Managed165[] };
export type Proposal165 = {
  id: string;
  title: string;
  site: string;
  status: string;
  archived: boolean;
  description: string;
  provenance: string;
  createdAt: string;
  identityExplanation: string;
};

export function Workspace165Header({
  tab, onTabChange, counts,
}: {
  tab: Workspace165Tab;
  onTabChange: (value: Workspace165Tab) => void;
  counts: readonly Count165[];
}) {
  return <header className="v165-workspace-header">
    <h1>{tab === 'start' ? '업무 시작하기' : '기존 제안 검토'}</h1>
    <p>후보 탐색, 받은 제안 검토, 가정 분석 중 지금 할 일을 고르세요</p>
    <div className="v165-summary">
      <dl className="v165-kpis">
        {counts.map(item => <div key={item.label}>
          <dt>{item.label}</dt>
          <dd>{item.value === null ? '확인 불가' : <>{item.value}<small>건</small></>}</dd>
        </div>)}
      </dl>
      <div className="v165-tabs" role="tablist" aria-label="업무 홈">
        <button type="button" role="tab" aria-selected={tab === 'start'} onClick={() => onTabChange('start')}>업무 시작</button>
        <button type="button" role="tab" aria-selected={tab === 'existing'} onClick={() => onTabChange('existing')}>기존 제안 검토</button>
      </div>
    </div>
  </header>;
}

const imageAlt: Record<Entry165['id'], string> = {
  atlas: '낡은 주택 사이에서 후보 하나를 고르는 그림',
  proposal: '두 건물을 나란히 비교하는 그림',
  assumed: '기존 건물 위에 점선으로 개발안을 가정한 그림',
};

export function Workspace165Start({
  entries, managed, onRetryManagement, onOpenManagement, disabled = false,
}: {
  entries: readonly Entry165[];
  managed: ManagedState165;
  onRetryManagement: () => void;
  onOpenManagement?: (id: string) => void;
  disabled?: boolean;
}) {
  return <div className="v165-start">
    <section aria-label="세 가지 업무 진입" className="v165-entry-grid">
      {entries.map(entry => <article className="v165-surface v165-entry-card" key={entry.id}>
        <div className="v165-panel v165-entry-artwork">
          <img src={`/design/peak-v04/${entry.id}.svg`} alt={imageAlt[entry.id]} />
        </div>
        <div className="v165-entry-content">
          <span className="v165-eyebrow">{entry.eyebrow}</span>
          <h2>{entry.title}</h2>
          <p>{entry.description}</p>
        </div>
        <button type="button" className="v165-button secondary" disabled={disabled} onClick={entry.onOpen}>
          {entry.actionLabel}
        </button>
      </article>)}
    </section>
    <section className="v165-managed" aria-labelledby="v165-managed-heading">
      <div className="v165-section-head"><h2 id="v165-managed-heading">관리 중인 사업</h2>
        {(managed.status === 'unconfigured' || managed.status === 'error') &&
          <button type="button" className="v165-button secondary" onClick={onRetryManagement}>다시 조회</button>}
      </div>
      {managed.status === 'loading' && <p className="v165-surface v165-empty" role="status">관리 사업을 조회하고 있습니다</p>}
      {managed.status === 'error' && <p className="v165-surface v165-empty" role="status">관리 사업 조회 실패 · 이전 목록을 임의로 표시하지 않습니다</p>}
      {managed.status === 'unconfigured' && <p className="v165-surface v165-empty" role="status">사업관리 저장소 미설정 · 관리 사업 정보 확인 불가</p>}
      {managed.status === 'ready' && (managed.projects.length ?
        <ul className="v165-managed-list">{managed.projects.map(project =>
          <li key={project.id} className="v165-surface v165-managed-row">
            <strong>{project.title}</strong>
            <span className="v165-badge brown">기준계획 v{project.baselineVersion}</span>
            <span className="v165-badge sand">미처리 변경 · 확인 불가</span>
            <button type="button" className="v165-button secondary" disabled={!onOpenManagement}
              title={!onOpenManagement ? '관리 사업 상세 연결 전' : undefined}
              onClick={() => onOpenManagement?.(project.id)}>관리 페이지</button>
          </li>)}</ul> : <p className="v165-surface v165-empty">관리 중인 사업이 없습니다</p>)}
    </section>
  </div>;
}

export function Workspace165Review({
  proposals, selected, search, onSearchChange, showArchived, onToggleArchived,
  onCreate, onOpen, onArchive, onResume, onEvidence, onIndependent,
  memo, onMemoChange, onSaveMemo, onUpdateMetadata, warning, busy,
  archiveButtonRef, detailTitleRef, nameInputRef,
  relatedManagement, onOpenManagement, advancedContent,
}: {
  proposals: readonly Proposal165[];
  selected: Proposal165 | null;
  search: string;
  onSearchChange: (text: string) => void;
  showArchived: boolean;
  onToggleArchived: () => void;
  onCreate: (data: { name: string; provenance: string; official: string }) => boolean;
  onOpen: (id: string) => void;
  onArchive: (id: string) => void;
  onResume: () => void;
  onEvidence: () => void;
  onIndependent: () => void;
  memo: string;
  onMemoChange: (text: string) => void;
  onSaveMemo: () => void;
  onUpdateMetadata: (data: { title: string; provenance: string }) => void;
  warning?: string | null;
  busy: boolean;
  archiveButtonRef?: RefObject<HTMLButtonElement | null>;
  detailTitleRef?: RefObject<HTMLHeadingElement | null>;
  nameInputRef?: RefObject<HTMLInputElement | null>;
  relatedManagement?: readonly Managed165[];
  onOpenManagement?: (id: string) => void;
  advancedContent?: ReactNode;
}) {
  const [sourceExpanded, setSourceExpanded] = useState(false);
  const term = search.toLocaleLowerCase();
  const visible = proposals.filter(item => item.archived === showArchived &&
    [item.title, item.site].some(text => text.toLocaleLowerCase().includes(term)));
  return <div className="v165-review">
    <div className="v165-review-toolbar">
      <form onSubmit={event => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        if (onCreate({
          name: String(form.get('name') ?? '').trim(),
          provenance: String(form.get('provenance') ?? ''),
          official: String(form.get('official') ?? ''),
        })) event.currentTarget.reset();
      }}>
        <fieldset disabled={busy || !!warning}>
          <div className="v165-review-create">
            <label>제안 이름<input ref={nameInputRef} name="name" placeholder="예: 중앙역 제안" required maxLength={120} /></label>
            <button type="submit" className="v165-button secondary">화면에 제안 추가</button>
          </div>
          <details open={sourceExpanded} onToggle={event => setSourceExpanded(event.currentTarget.open)} className="v165-advanced-input">
            <summary>제안 출처·참고값 입력</summary>
            <label>자료·출처<textarea name="provenance" maxLength={2000} /></label>
            <label>공식 Site ID 참고값<input name="official" maxLength={200} /></label>
          </details>
        </fieldset>
      </form>
      <div className="v165-review-filter">
        <label>제안 검색<input type="search" placeholder="이름 또는 사업지" value={search} onChange={event => onSearchChange(event.target.value)} /></label>
        <button type="button" className="v165-button secondary" ref={archiveButtonRef}
          aria-pressed={showArchived} onClick={onToggleArchived}>
          {showArchived ? '현재 검토 대상 보기' : `보관함 보기 · ${proposals.filter(item => item.archived).length}건`}
        </button>
      </div>
    </div>
    <div className="v165-review-grid">
      <section aria-labelledby="v165-review-list-heading">
        <h2 id="v165-review-list-heading">{showArchived ? '보관함' : '현재 검토 대상'}</h2>
        <div className="v165-surface v165-proposal-list">
          {visible.length === 0 ? <p className="v165-empty">{showArchived ? '보관한 제안이 없습니다. 보관해도 삭제되지 않습니다' : '현재 표시할 제안이 없습니다'}</p> :
            <ul>{visible.map(item => <li key={item.id}>
              <button type="button" className="v165-proposal-row" aria-pressed={selected?.id === item.id}
                disabled={busy} onClick={() => onOpen(item.id)}>
                <span><strong>{item.title}</strong><small>{item.site}</small></span>
                <span className="v165-badge sand">{item.archived ? '보관됨' : item.status}</span>
              </button>
            </li>)}</ul>}
        </div>
      </section>
      {selected ? <section className="v165-surface v165-proposal-detail" aria-label="선택한 제안">
        <div className="v165-proposal-heading">
          <h2 tabIndex={-1} ref={detailTitleRef}>{selected.title}</h2>
          <span className="v165-badge sand">{selected.archived ? '보관됨' : selected.status}</span>
        </div>
        <p className="v165-proposal-site">{selected.site}</p>
        <div className="v165-review-warning" role="status">
          <strong>현재 계산 결과 없음 · 입력과 메모만 검토</strong>
          <p>과거 판단은 현재 결과가 아닙니다</p>
          <p>같은 사업지의 다른 제안과 자동으로 합치지 않습니다</p>
        </div>
        <form className="v165-memo" onSubmit={event => { event.preventDefault(); onSaveMemo(); }}>
          <label>검토 메모<textarea value={memo} maxLength={2000} rows={4}
            disabled={busy || !!warning} onChange={event => onMemoChange(event.currentTarget.value)} /></label>
          <div className="v165-button-row">
            <button type="submit" className="v165-button primary" disabled={busy || !!warning}>메모 반영</button>
            <button type="button" className="v165-button secondary" disabled={busy || !!warning}
              onClick={() => onArchive(selected.id)}>{selected.archived ? '보관 해제' : '보관'}</button>
          </div>
        </form>
        <details className="v165-review-history"><summary>이력·출처·복원 범위 확인</summary>
          <p>{selected.description}</p><p>{selected.identityExplanation}</p>
          <p>원본 제안·출처: {selected.provenance || '미확인'}</p>
          <p>등록 일시: {selected.createdAt}</p>
          <details><summary>제안 이름·출처 수정</summary>
            <form key={selected.id} onSubmit={event => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              onUpdateMetadata({ title: String(form.get('title') ?? ''), provenance: String(form.get('provenance') ?? '') });
            }}>
              <label>제안 이름<input name="title" required maxLength={120} defaultValue={selected.title} /></label>
              <label>원본 출처<textarea name="provenance" maxLength={2000} defaultValue={selected.provenance} /></label>
              <button type="submit" className="v165-button secondary">제안 정보 적용</button>
            </form>
          </details>
        </details>
        {!!relatedManagement?.length && <div className="v165-related">
          <h3>연결된 관리 사업</h3>
          {relatedManagement.map(project => <div key={project.id}>
            <span>{project.title} · 기준계획 v{project.baselineVersion}</span>
            <button className="v165-button secondary" disabled={!onOpenManagement}
              onClick={() => onOpenManagement?.(project.id)}>관리 사업 열기</button>
          </div>)}
        </div>}
        <div className="v165-button-row v165-detail-actions">
          <button type="button" className="v165-button secondary" disabled={busy} onClick={onResume}>이 제안으로 재개</button>
          <button type="button" className="v165-button secondary" disabled={busy} onClick={onEvidence}>근거 확인</button>
          <button type="button" className="v165-button secondary" disabled={busy} onClick={onIndependent}>독립 가정 분석</button>
        </div>
      </section> : <section className="v165-surface v165-proposal-detail" aria-label="선택한 제안">
        <h2>선택한 제안</h2><p>목록에서 검토할 제안을 선택하세요</p>
      </section>}
    </div>
    {advancedContent && <details className="v165-review-matrix"><summary>제안별 근거·출처 비교</summary>{advancedContent}</details>}
    <p className="v165-muted">입력·판단·메모는 동일 탭에 임시 보관하며 계산 결과는 저장하지 않습니다</p>
  </div>;
}
