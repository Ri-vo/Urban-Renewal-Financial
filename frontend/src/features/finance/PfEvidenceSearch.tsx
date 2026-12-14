import { useEffect, useId, useRef, useState } from 'react';
import { z } from 'zod';
import type { createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { evidenceUrl } from '../evidence/evidence-reader';
import { pfLabels, type PfObservation } from './pf-contract';

const eventLabels: Record<string, string> = {
  observed: '공시 관측', derived: '자료에서 계산', planned: '계획', explicitly_confirmed: '명시 확인',
  executed_observed: '실행 공시', planned_observed: '계획 공시',
};
const relationshipLabels: Record<string, string> = {
  verified: '공식 연결', supported: '근거 연결', candidate: '후보', ambiguous: '복수 후보',
  conflicting: '충돌', missing: '미연결',
};
const validationLabels: Record<string, string> = {
  validated: '검증됨', partially_validated: '일부 검증', conflicting: '값 상충',
  source_unknown: '출처 미확인', insufficient_evidence: '값 확인 불가',
};
type Api = ReturnType<typeof createApiClient>;
export type PfEvidenceApi = Pick<Api, 'pfSearch' | 'pfSite' | 'pfEvents' | 'pfFacility' | 'pfDisclosure'>;
type Lookup = { label: string; load: (offset: number) => ReturnType<Api['pfSearch']> };
type Props = { api: PfEvidenceApi; session?: Session; siteId?: string; readOnly?: boolean; inline?: boolean; showSearchExample?: boolean };

export function PfEvidenceSearch({ api, session, siteId, readOnly = false, inline = false, showSearchExample = false }: Props) {
  const [kind, setKind] = useState('project');
  const [term, setTerm] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [notice, setNotice] = useState('');
  const [items, setItems] = useState<PfObservation[]>([]);
  const [lookup, setLookup] = useState<Lookup>();
  const [offset, setOffset] = useState<number | null>(null);
  const [working, setWorking] = useState(false);

  async function run(source: Lookup, next = 0) {
    setWorking(true);
    setNotice('');
    if (!next) { setItems([]); setOffset(null); setLookup(source); }
    try {
      const reply = await source.load(next);
      setItems(previous => next ? [...previous, ...reply.items] : reply.items);
      setOffset(reply.next_offset);
      if (reply.identification?.state === 'unavailable')
        setNotice('사업지 식별 판본을 불러오지 못했습니다. 저장된 후보 또는 직접 검색을 이용할 수 있습니다.');
      else if (!reply.items.length)
        setNotice(reply.status === 'unresolved_site_identity' ? '공식 사업지 연결을 확인할 수 없습니다.'
          : reply.empty_reason === 'page_exhausted' ? '더 불러올 공시 관측이 없습니다. 이미 받은 목록은 그대로 둡니다.'
            : reply.empty_reason === 'no_evidence' ? '조회 범위에 적재된 PF 공시 관측이 없습니다. 차입이 없다는 뜻은 아닙니다.'
              : reply.empty_reason === 'no_match' ? '조건에 맞는 공시 관측을 찾지 못했습니다. 검색 조건을 바꿔 다시 찾아보세요.'
                : '해당 범위에서 공시 관측을 찾지 못했습니다.');
    } catch {
      setNotice('공시를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.');
    } finally {
      setWorking(false);
    }
  }

  const body = <>
    {session && <PfAssumptionSummary request={session.view.request} />}
    {siteId && <div>
      <button type="button" disabled={working} onClick={() => void run({
        label: '선택 사업지 연결 근거', load: page => api.pfSite(siteId, true, page),
      })}>연결 근거 조회</button>{' '}
      <button type="button" disabled={working} onClick={() => void run({
        label: '공식 연결 공시', load: page => api.pfSite(siteId, false, page),
      })}>공식 연결 조회</button>{' '}
      <button type="button" disabled={working} onClick={() => void run({
        label: '공식 연결 금융 사건', load: page => api.pfEvents(siteId, page),
      })}>연결된 금융 사건 조회</button>
    </div>}
    <form className={showSearchExample ? "pf-contract-search" : undefined} onSubmit={event => {
      event.preventDefault();
      if (!term.trim() && !from && !to) return;
      const params = new URLSearchParams({ limit: '30' });
      if (term.trim()) params.set(kind, term.trim());
      if (from) params.set('observed_from', from);
      if (to) params.set('observed_to', to);
      void run({ label: '독립 검색 · 참조 관측', load: page =>
        api.pfSearch(new URLSearchParams([...params, ['offset', String(page)]])) });
    }}>
      <div className={showSearchExample ? "pf-contract-search-bar" : undefined} style={showSearchExample ? undefined : { display: "contents" }}>
      <label style={showSearchExample ? { display: "contents" } : undefined}>{!showSearchExample && "검색 기준"} <select aria-label="검색 기준" value={kind} onChange={event => { setKind(event.target.value); setTerm(''); }}>
        <option value="project">사업명</option><option value="borrower">차주</option>
        <option value="receipt">공시 접수번호</option><option value="facility">금융 시설</option>
        <option value="institution">공시 기관·대주·보증인</option><option value="party">관계자</option>
        <option value="field">관측 항목</option>
      </select></label>
      {kind === 'field' ? <label style={showSearchExample ? { display: 'contents' } : undefined}>{!showSearchExample && '관측 항목'} <select aria-label="관측 항목" value={term} onChange={event => setTerm(event.target.value)}>
        <option value="">항목 선택</option>
        {Object.entries(pfLabels).map(([field, label]) => <option key={field} value={field}>{label}</option>)}
      </select></label> : <label style={showSearchExample ? { display: 'contents' } : undefined}>{!showSearchExample && '검색어'} <input aria-label="검색어" placeholder={showSearchExample ? (kind === 'project' ? '사업명 입력' : '검색어 입력') : undefined} value={term} maxLength={100} onChange={event => setTerm(event.target.value)} /></label>}
      {showSearchExample && <button type="submit" className="pf-contract-search-submit" aria-label="검색" title="검색" disabled={working || (!term.trim() && !from && !to) || Boolean(from && to && from > to)}><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/></svg></button>}
      </div>
      {showSearchExample ? <details className="atlas-disclosure-period"><summary><span>관측 기간</span><span>{from || to ? `${from || '시작 제한 없음'} ~ ${to || '종료 제한 없음'}` : '전체'}</span></summary><div>
      <label>관측 시작일 <input type="date" value={from} onChange={event => setFrom(event.target.value)} /></label>
      <label>관측 종료일 <input type="date" value={to} onChange={event => setTo(event.target.value)} /></label>
      </div></details> : <>
      <label>관측 시작일 <input type="date" value={from} onChange={event => setFrom(event.target.value)} /></label>
      <label>관측 종료일 <input type="date" value={to} onChange={event => setTo(event.target.value)} /></label>
      </>}
      {!showSearchExample && <button disabled={working || (!term.trim() && !from && !to) || Boolean(from && to && from > to)}>검색</button>}
    </form>
    {(!showSearchExample || working || notice || lookup) && <p role="status">{working ? (showSearchExample ? '검색 중…' : '공시 근거를 확인하고 있습니다.') : notice || (showSearchExample && lookup ? `검색 결과 ${items.length}건${offset !== null ? ' (더 보기 가능)' : ''} · ${lookup.label}` : lookup?.label) || '공시 근거 미조회'}</p>}
    {items.map(item => {
      const row = item.observation;
      const url = evidenceUrl(item.metadata.source_url) ?? evidenceUrl(item.disclosure_url);
      const validation = item.validation?.evidence_status;
      const relation = item.project_relationship?.status;
      return <section key={item.observation_id} className="peak-inset">
        <p><strong>{pfLabels[row.field] ?? row.field}</strong> · {String(row.value ?? row.conflicting_value ?? '미확인')} {row.unit ?? ''}
          {' · '}관측일 {row.as_of_date ?? '미확인'} · 공시일 {item.metadata.publication_date ?? '미확인'}
          {validation && <> · {validationLabels[validation] ?? validation}</>}
          {Boolean(item.potential_duplicate_count) && <> · 같은 시설·조건의 반복 관측 {item.potential_duplicate_count}건</>}
        </p>
        <p>사업명 {row.source_site ?? '미확인'} · 차주 {row.borrower ?? '미확인'} · 공시 제출자 {row.filer ?? '미확인'}
          {relation && <> · 선택 사업 관계 {relationshipLabels[relation] ?? relation}</>}
        </p>
        <p>공시 {item.receipt_no}{item.facility_id && <> · 시설 {item.facility_id}</>}
          {item.snapshot_id && <> · 판본 {item.snapshot_id}</>}{row.source_location && <> · 원문 위치 {row.source_location}</>}</p>
        {typeof row.field_semantics === 'string' && <p>원천 조건 구분 {row.field_semantics}</p>}
        {typeof row.execution_date === 'string' && <p>기록된 실행일 {row.execution_date}</p>}
        {url && <a href={url} target="_blank" rel="noreferrer">원문 보기</a>}{' '}
        <button type="button" disabled={working} onClick={() => void run({
          label: '공시의 다른 관측 · 참조', load: page => api.pfDisclosure(item.receipt_no, page),
        })}>공시의 다른 조건</button>{' '}
        {item.facility_id && <button type="button" disabled={working} onClick={() => void run({
          label: '시설의 다른 관측 · 참조', load: page => api.pfFacility(item.facility_id!, page),
        })}>시설의 다른 조건</button>}
        {(item.event_date || row.event_date || row.event_classification != null) && <p>금융 사건 · {item.event_date ?? row.event_date ?? '일자 미확인'}
          {' · '}{eventLabels[item.classification ?? row.event_classification ?? ''] ?? '분류 미확인'}</p>}
        {item.relationships?.map((rel, i) => <p key={i}>시설 관계 · {eventLabels[rel.kind ?? ''] ?? rel.kind ?? '관계 확인 필요'} · {rel.event_date ?? '일자 미확인'}</p>)}
        {!readOnly && session && (row.field === 'interest_rate'
          ? <p className="muted">참고용 관측 · 현재 모형에서는 공시 금리가 계산에 반영되지 않으므로 Finance 입력에 채택할 수 없습니다(일정 편집에서 월별 이자 직접 입력 사용).</p>
          : <p>이 관측은 Finance에서 직접 채택할 수 없습니다.</p>)}
      </section>;
    })}
    {offset !== null && lookup && <button type="button" disabled={working} onClick={() => void run(lookup, offset)}>더 보기</button>}
  </>;
  return inline ? <div className="pf-evidence-content">{body}</div> : <details className="peak-inset"><summary>{!readOnly ? 'PF 공시 근거 조회' : siteId ? 'PF 금융 조건·공시 사건 살펴보기' : 'PF 공시 독립 검색'}</summary>{body}</details>;
}

const pfStoredInput = z.object({
  value: z.union([z.string(), z.number()]), unit: z.string(), status: z.string(),
  note: z.string().startsWith('PF provenance: '),
});
const pfStoredProvenance = z.object({
  mode: z.enum(['project_specific', 'user_confirmed_reference']), source_url: z.string(),
  observation_date: z.string(), publication_date: z.string(), information_cutoff: z.string(),
});

export function PfAssumptionSummary({ request }: { request: Session['view']['request'] }) {
  const finance = request.finance;
  const loan = z.object({ annual_rate_bps: z.unknown() }).safeParse(finance.loan).data;
  const adopted = [
    ['연 금리', loan?.annual_rate_bps],
  ] as const;
  return <>{adopted.map(([label, raw]) => {
    const { data: value } = pfStoredInput.safeParse(raw);
    if (!value) return null;
    try {
      const source = pfStoredProvenance.parse(JSON.parse(value.note.slice('PF provenance: '.length)));
      const url = evidenceUrl(source.source_url);
      const labelMode = source.mode === 'user_confirmed_reference' ? '사용자 참조 가정'
        : value.status === 'assumed' ? '검증 연결 · 이월 가정' : '검증된 사업별 관측';
      return <p key={label}>{label}: {value.value} {value.unit} · {labelMode} · 관측일 {source.observation_date}
        {' · '}공시일 {source.publication_date} · 정보 기준일 {source.information_cutoff}
        {' '}{url && <a href={url} target="_blank" rel="noreferrer">원문 보기</a>}</p>;
    } catch {
      return null;
    }
  })}</>;
}

export function PfEvidenceDialog({ opener, onClose, ...props }: Props & { opener: HTMLElement; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  useEffect(() => {
    const node = dialog.current;
    if (node && !node.open) node.showModal();
    return () => { node?.close(); if (opener.isConnected) opener.focus(); };
  }, [opener]);
  return <dialog ref={dialog} className="pf-evidence-dialog" aria-labelledby={title}
    onCancel={event => { event.preventDefault(); onClose(); }}>
    <div className="pf-evidence-heading"><h2 id={title}>PF 공시 근거 조회</h2>
      <button type="button" className="cv-modal-close" aria-label="닫기" onClick={onClose}>
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg>
      </button>
    </div>
    <PfEvidenceSearch {...props} inline />
  </dialog>;
}
