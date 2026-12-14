import { useEffect, useId, useRef, useState } from 'react';
import type { createApiClient } from '../../api';
import { redevelopmentObservation, type ProjectReview, type RedevelopmentObservation } from '../../contracts';
import { evidenceUrl } from '../evidence/evidence-reader';

type Search = ReturnType<typeof createApiClient>['retainedContracts'];
type Contract = Awaited<ReturnType<Search>>['items'][number];

const fields: Record<string, string> = {
  disclosed_amount_krw: '공시액', attributable_amount_krw: '시공사 귀속액',
  derived_total_amount_krw: '역산 전체 계약액(참조)',
  basic_contract_krw: '수주상황 기본도급액', completed_construction_amount_krw: '수주상황 완성공사액',
  remaining_contract_krw: '수주상황 계약잔액', contract_date: '계약일', reference_date: '관측일',
  contract_start_date: '공시 착공일', contract_end_date: '공시 종료일',
  construction_duration_months: '공시 공사기간(개월)', duration_basis: '공사기간 기준',
  project_location: '사업지 위치',
  amendment_original_date: '정정 전 공시일', amendment_receipt_no: '정정 전 접수번호',
  participation_ratio: '참여 비율', contracting_party: '계약 상대방', vat_basis: 'VAT',
  contract_scope: '계약 범위', classification: '공시 유형',
};
const won = new Intl.NumberFormat('ko-KR');

export function ConstructionObservation({ item }: { item: RedevelopmentObservation }) {
  const url = evidenceUrl(item.source_url);
  return <p>{item.label}: {String(item.value)} {item.unit} · {item.scope} · VAT {item.vat_basis ?? '미확인'}
    {item.participation_pct != null && <> · 시공사 지분 {item.participation_pct}%</>}
    {item.reference_date && <> · 기준일 {item.reference_date}</>}
    {item.decision_date && <> · 의결일 {item.decision_date}</>}
    {item.published_on && <> · 공시일 {item.published_on}</>}
    {' · '}{item.edition}{item.limitation_detail && <> · {item.limitation_detail}</>}
    {' · '}{url && <a href={url} target="_blank" rel="noreferrer">출처</a>}
  </p>;
}

export function RetainedConstructionEvidence({ search, project, inline = false, showSearchExample = false }: { search?: Search; project?: ProjectReview; inline?: boolean; showSearchExample?: boolean }) {
  const [filter, setFilter] = useState('project');
  const [value, setValue] = useState('');
  const [reference, setReference] = useState<Contract[]>();
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const items = reference ?? project?.external_evidence?.contracts ?? [];
  const body = <>
    {search && <form className="pf-contract-search" onSubmit={async event => {
      event.preventDefault();
      if (busy || !value.trim()) return;
      setBusy(true);
      setReference([]);
      setStatus(showSearchExample ? '검색 중…' : '공시를 조회하고 있습니다.');
      try {
        const reply = await search(filter, value.trim());
        setReference(reply.items);
        setStatus(reply.items.length ? `${showSearchExample ? '검색 결과' : '독립 검색 · 참조 관측'} ${reply.items.length}건${showSearchExample ? ' · 참조 관측' : ''}${reply.truncated ? ' · 검색 조건을 좁혀 주세요.' : ''}`
          : '해당 범위에서 도급 공시를 찾지 못했습니다.');
      } catch {
        setStatus('도급 공시를 불러오지 못했습니다.');
      } finally {
        setBusy(false);
      }
    }}>
      <div className="pf-contract-search-bar">
        <select aria-label="검색 기준" value={filter} onChange={event => setFilter(event.target.value)}>
          <option value="project">사업명</option><option value="party">계약 참여자·공시 제출자</option>
          <option value="receipt">공시 접수번호</option><option value="source">원천</option>
        </select>
        <input aria-label="검색어" placeholder={showSearchExample ? (filter === "project" ? "사업명 입력" : "검색어 입력") : "검색어를 입력하세요"} maxLength={100} value={value} onChange={event => setValue(event.target.value)} />
        <button type="submit" className="pf-contract-search-submit" aria-label="검색" title="검색" disabled={busy || !value.trim()}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/></svg>
        </button>
      </div>
      {reference && project && <button type="button" className="pf-contract-reset cv-link-button" disabled={busy} onClick={() => { setReference(undefined); setStatus(''); }}>사업지 연결 근거로 돌아가기 →</button>}
    </form>}
    {(!showSearchExample || status || project) && <p role="status">{status || (project?.external_evidence?.contract_state === 'unavailable' ? '도급 공시 연결 근거를 조회할 수 없습니다.'
      : items.length ? '선택 사업지 연결 근거' : project ? '연결된 도급 공시를 찾지 못했습니다.' : '도급 공시 미조회')}</p>}
    {items.map(item => {
      const url = evidenceUrl(item.observation.source_url ?? item.observation.public_disclosure_url);
      const scope = item.observation.scope === 'issuer_reported_order_book_not_full_project_budget'
        ? '시공사 수주상황 보고 범위' : null;
      return <section key={item.edition + ':' + item.record_id}>
        <p>{item.project_name ?? '사업명 미확인'} · {item.issuer ?? '제출자 미확인'} · {item.publication_date ?? '공시일 미확인'}
          {' · '}{item.record_id} · {item.status === 'derived_report_only' ? '파서 검증 요약' : item.relationship ?? '참조 관측'}</p>
        <p>판본 {item.edition}{scope && <> · {scope}</>} {url && <a href={url} target="_blank" rel="noreferrer">원문 보기</a>}</p>
        <ul>{Object.entries(fields).map(([key, label]) => {
          const value = item.observation[key];
          if (typeof value !== 'string' && typeof value !== 'number') return null;
          return <li key={key}>{label} {typeof value === 'number' ? won.format(value) : value}{key.endsWith('_krw') && '원'}</li>;
        })}</ul>
        {Array.isArray(item.observation.review_observations) && item.observation.review_observations.map((observation, index) => {
          const parsed = redevelopmentObservation.safeParse(observation);
          return parsed.success ? <ConstructionObservation key={index} item={parsed.data} /> : null;
        })}
      </section>;
    })}
  </>;
  return inline ? <div className="pf-evidence-content">{body}</div> : <details><summary>도급 공시 조회</summary>{body}</details>;
}

export function ConstructionDisclosureDialog({ search, project, opener, onClose }: { search: Search; project?: ProjectReview; opener: HTMLElement; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  useEffect(() => {
    const node = dialog.current;
    if (node && !node.open) node.showModal();
    return () => { node?.close(); if (opener.isConnected) opener.focus(); };
  }, [opener]);
  return <dialog ref={dialog} className="pf-evidence-dialog" aria-labelledby={title}
    onCancel={event => { event.preventDefault(); onClose(); }}>
    <div className="pf-evidence-heading"><h2 id={title}>도급 공시 조회</h2>
      <button type="button" className="cv-modal-close" aria-label="닫기" onClick={onClose}>
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg>
      </button>
    </div>
    <RetainedConstructionEvidence search={search} project={project} inline />
  </dialog>;
}
