import type { ReactNode, RefObject } from 'react';

/** Presentation-only Atlas UI derived from #165/source/Atlas.dc.html. */
export type Candidate165 = { id: string; title: string; projectType: string; referenceDate: string; mapped: boolean };
export type CandidateFact165 = { label: string; value: string };

export function Atlas165Columns({ candidates, map, additional }: {
  candidates: ReactNode; map: ReactNode; additional?: ReactNode;
}) {
  return <div className="v165-atlas">
    <div className="v165-atlas-grid"><div className="v165-atlas-candidates">{candidates}</div>
      <section className="v165-atlas-map" aria-label="지도에서 필지 찾기">{map}</section></div>
    {additional && <div className="v165-atlas-additional">{additional}</div>}
  </div>;
}

export function Atlas165CandidateList({
  candidates, selectedId, query, onQuery, onSearch, onReset, onSelect, disabled, empty,
}: {
  candidates: readonly Candidate165[];
  selectedId: string;
  query: string;
  onQuery: (value: string) => void;
  onSearch: () => void;
  onReset: () => void;
  onSelect: (id: string) => void;
  disabled: boolean;
  empty?: string;
}) {
  return <section className="v165-atlas-list" aria-labelledby="v165-atlas-list-title">
    <h2 id="v165-atlas-list-title">등록 후보</h2>
    <form className="v165-atlas-candidate-search" onSubmit={event => { event.preventDefault(); onSearch(); }}>
      <label className="v165-sr">후보 이름 또는 사업지</label>
      <input type="search" placeholder="후보 이름 또는 사업지" aria-label="후보 이름 또는 사업지"
        value={query} disabled={disabled} onChange={event => onQuery(event.currentTarget.value)} />
      <button type="submit" className="v165-button secondary" disabled={disabled}>검색</button>
      <button type="button" className="v165-button secondary" disabled={disabled || !query} onClick={onReset}>초기화</button>
    </form>
    <div className="v165-surface v165-atlas-list-surface">
      {candidates.length ? <ul>{candidates.map(item => <li key={item.id}>
        <button type="button" aria-pressed={item.id === selectedId} disabled={disabled}
          onClick={() => onSelect(item.id)} className="v165-atlas-candidate-row">
          <span><strong>{item.title}</strong><span className="v165-badge sand">
            {item.mapped ? '참고 경계 연결' : '지도 매핑 미확인'}
          </span></span>
          <small>{item.projectType} · 자료 기준일 {item.referenceDate}</small>
        </button></li>)}</ul> : <p className="v165-empty">{empty ?? '등록된 후보가 없습니다'}</p>}
    </div>
  </section>;
}

export function Atlas165CandidateDetail({
  title, facts, progress, disclaimer, confirmed, onConfirmed, connectDisabled, onConnect,
  details, headingRef, disabled,
}: {
  title: string;
  facts: readonly CandidateFact165[];
  progress: number;
  disclaimer: string;
  confirmed: boolean;
  onConfirmed: (v: boolean) => void;
  connectDisabled: boolean;
  disabled: boolean;
  onConnect: () => void;
  details?: ReactNode;
  headingRef?: RefObject<HTMLHeadingElement | null>;
}) {
  return <section className="v165-surface v165-atlas-detail" aria-label="선택한 사업지 상세">
    <div className="v165-atlas-detail-heading"><small>선택한 사업지 상세</small>
      <h2 ref={headingRef} tabIndex={-1}>{title}</h2>
    </div>
    <div className="v165-atlas-detail-facts">{facts.map(fact => <div key={fact.label}>
      <small>{fact.label}</small><strong>{fact.value}</strong>
    </div>)}</div>
    <div className="v165-atlas-progress">
      <div><strong>확인 진행</strong><span>{Math.min(progress, 4)} / 4 항목</span></div>
      <div className="v165-atlas-progress-bars" aria-label="기초 정보 제공 현황">
        {[0,1,2,3].map(i => <span key={i} className={i < progress ? 'filled' : ''}/>)}
      </div>
      <small>기초 자료 제공 현황이며 사업 적격성 점수가 아닙니다</small>
    </div>
    <label className="v165-atlas-verify"><input type="checkbox" checked={confirmed}
      onChange={event => onConfirmed(event.currentTarget.checked)} disabled={disabled} />
      <span>원천은 식별·근거로만 쓰고, 면적·세대수·가격·금융 입력은 가정임을 확인합니다</span>
    </label>
    <button type="button" className="v165-button primary" disabled={connectDisabled} onClick={onConnect}>이 사업지로 Plan·Finance 연결</button>
    {disclaimer && <p className="v165-atlas-uncertainty">{disclaimer}</p>}
    {details && <details className="v165-atlas-provenance"><summary>선택 후보의 근거·기술 상세</summary>{details}</details>}
  </section>;
}
