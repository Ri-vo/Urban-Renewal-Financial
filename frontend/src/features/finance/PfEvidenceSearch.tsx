import { useState } from 'react';
import { z } from 'zod';
import type { createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { evidenceUrl } from '../evidence/evidence-reader';
import { pfLabels, pfTargets, type PfObservation, type PfSelection } from './pf-contract';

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
export type PfEvidenceApi = Pick<Api, 'pfSearch' | 'pfSite' | 'pfEvents' | 'pfFacility' | 'pfDisclosure' | 'pfPreview' | 'pfApply'>;
type Lookup = { label: string; load: (offset: number) => ReturnType<Api['pfSearch']> };
type Props = { api: PfEvidenceApi; session?: Session; siteId?: string; disabled: boolean; onApply?: (reply: Session) => void; readOnly?: boolean };

export function PfEvidenceSearch({ api, session, siteId, disabled, onApply, readOnly = false }: Props) {
  const [kind, setKind] = useState('project');
  const [term, setTerm] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [notice, setNotice] = useState('');
  const [items, setItems] = useState<PfObservation[]>([]);
  const [selected, setSelected] = useState<PfObservation | null>(null);
  const [lookup, setLookup] = useState<Lookup>();
  const [offset, setOffset] = useState<number | null>(null);
  const [carry, setCarry] = useState(false);
  const [cutoff, setCutoff] = useState(new Date().toISOString().slice(0, 10));
  const [mode, setMode] = useState<PfSelection['mode']>('user_confirmed_reference');
  const [working, setWorking] = useState(false);

  async function run(source: Lookup, next = 0) {
    setWorking(true);
    setNotice('');
    setSelected(null);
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

  async function adopt(item: PfObservation) {
    const target = pfTargets[item.observation.field];
    if (!session || !onApply || !target) return;
    const selection: PfSelection = {
      observation_id: item.observation_id, target, revision: session.view.revision, event_version: session.event_version,
      mode, carry_forward_confirmed: carry, information_cutoff: cutoff,
    };
    setWorking(true);
    setNotice('');
    try {
      const preview = await api.pfPreview(session, selection);
      if (preview.state !== 'eligible' || !preview.confirmation_token) {
        setNotice(preview.reasons.includes('calculation_date_required') ? '먼저 금융 일정에서 계산 시작 월을 입력해 주세요.'
          : preview.reasons.includes('different_pf_facility') ? '서로 다른 시설의 조건을 하나의 대출에 함께 적용할 수 없습니다.'
          : preview.reasons.includes('facility_binding_mismatch') || preview.reasons.includes('borrower_binding_mismatch')
            ? '현재 금융 입력의 시설과 차주가 공시와 일치해야 사업 조건으로 적용할 수 있습니다.'
            : preview.reasons.includes('interest_rate_not_used_by_current_mode') ? '금리로 이자를 계산하는 방식에서 적용해 주세요.'
              : '이 조건은 적용할 수 없습니다. 기준일과 공시의 값·출처를 확인해 주세요.');
        return;
      }
      const basis = mode === 'project_specific' ? '선택 사업의 공시 조건' : '사용자 참조 가정';
      const loan = preview.candidate?.loan_binding;
      const identity = loan ? `
시설 ${loan.facility_id} · 차주 ${loan.borrower_id}` : '';
      if (!window.confirm(`${pfLabels[item.observation.field]} · ${String(item.observation.value)} ${item.observation.unit ?? ''}${identity}
${basis}으로 적용할까요?`)) return;
      onApply(await api.pfApply(session, selection, preview.confirmation_token));
      setSelected(null);
    } catch {
      setNotice('적용하지 못했습니다. 현재 입력과 공시 상태를 확인한 뒤 다시 시도해 주세요.');
    } finally {
      setWorking(false);
    }
  }

  return <details className="peak-inset">
    <summary>{!readOnly ? 'PF 공시 근거 찾아 적용' : siteId ? 'PF 금융 조건·공시 사건 살펴보기' : 'PF 공시 독립 검색'}</summary>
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
    <form onSubmit={event => {
      event.preventDefault();
      if (!term.trim() && !from && !to) return;
      const params = new URLSearchParams({ limit: '30' });
      if (term.trim()) params.set(kind, term.trim());
      if (from) params.set('observed_from', from);
      if (to) params.set('observed_to', to);
      void run({ label: '독립 검색 · 참조 관측', load: page =>
        api.pfSearch(new URLSearchParams([...params, ['offset', String(page)]])) });
    }}>
      <label>검색 기준 <select value={kind} onChange={event => { setKind(event.target.value); setTerm(''); }}>
        <option value="project">사업명</option><option value="borrower">차주</option>
        <option value="receipt">공시 접수번호</option><option value="facility">금융 시설</option>
        <option value="institution">공시 기관·대주·보증인</option><option value="party">관계자</option>
        <option value="field">관측 항목</option>
      </select></label>
      {kind === 'field' ? <label>관측 항목 <select value={term} onChange={event => setTerm(event.target.value)}>
        <option value="">항목 선택</option>
        {Object.entries(pfLabels).map(([field, label]) => <option key={field} value={field}>{label}</option>)}
      </select></label> : <label>검색어 <input value={term} maxLength={100} onChange={event => setTerm(event.target.value)} /></label>}
      <label>관측 시작일 <input type="date" value={from} onChange={event => setFrom(event.target.value)} /></label>
      <label>관측 종료일 <input type="date" value={to} onChange={event => setTo(event.target.value)} /></label>
      <button disabled={working || (!term.trim() && !from && !to) || Boolean(from && to && from > to)}>검색</button>
    </form>
    <p role="status">{working ? '공시 근거를 확인하고 있습니다.' : notice || lookup?.label || '공시 근거 미조회'}</p>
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
        {!readOnly && session && (pfTargets[row.field] && row.value != null && !item.conflicting
          ? <button type="button" disabled={disabled || working} onClick={() => {
            setCarry(false); setMode('user_confirmed_reference'); setSelected(item);
          }}>이 조건 선택</button> : <p>이 관측은 Finance에서 직접 채택할 수 없습니다.</p>)}
      </section>;
    })}
    {offset !== null && lookup && <button type="button" disabled={working} onClick={() => void run(lookup, offset)}>더 보기</button>}
    {selected && <section className="peak-inset">
      <h4>{pfLabels[selected.observation.field]} 적용</h4>
      <p>{String(selected.observation.value)} {selected.observation.unit ?? ''} · 원문 관측일 {selected.observation.as_of_date ?? '미확인'}</p>
      {selected.observation.field === 'interest_rate' && mode === 'user_confirmed_reference' &&
        <p>선택한 공시 금리를 시뮬레이션의 연 금리 가정으로 사용합니다.</p>}
      {!selected.facility_id && <p>공시에 시설 식별자가 없어 다른 조건과 동일한 시설인지 확인할 수 없습니다.</p>}
      {session && selected.site_links.some(link => link.status === 'verified' && link.site_id === session.view.mapping.site_id) && <label>적용 방식
        <select value={mode} onChange={event => setMode(event.target.value as PfSelection['mode'])}>
          <option value="user_confirmed_reference">사용자 참조 가정</option><option value="project_specific">검증된 사업별 조건</option>
        </select>
      </label>}
      <label>정보 기준일 <input type="date" value={cutoff} onChange={event => setCutoff(event.target.value)} /></label>
      {['outstanding_amount', 'commitment_amount'].includes(selected.observation.field) && <label>
        <input type="checkbox" checked={carry} onChange={event => setCarry(event.target.checked)} /> 관측일과 계산 시작일이 다르면 이 값을 시작 조건으로 가정
      </label>}
      <button type="button" disabled={disabled || working || !cutoff} onClick={() => void adopt(selected)}>
        {mode === 'project_specific' ? '사업별 조건 적용' : '참조 가정에 적용'}
      </button>{' '}<button type="button" onClick={() => setSelected(null)}>취소</button>
    </section>}
  </details>;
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
  const loan = z.object({ limit: z.unknown(), annual_rate_bps: z.unknown() }).safeParse(finance.loan).data;
  const adopted = [
    ['시작 차입잔액', finance.opening_debt], ['대출 한도', loan?.limit],
    ['연 금리', loan?.annual_rate_bps], ['대출 만기', request.pf_maturity_adoption],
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
