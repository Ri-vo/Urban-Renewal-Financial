import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { Session, SiteSource } from '../../contracts';
import { modeLabel, observationLabel, plainText, reasonLabel, rightsLabel, sourceName } from '../screening/evidence-copy';
import {
  candidateEvidenceContext, evidenceContext, evidenceRightsRestricted, evidenceUrl, projectCandidateEvidence, projectEvidence, selectedEvidenceRow,
  type EvidenceContext, type EvidenceEntry,
} from './evidence-reader';
import { publishedRows, ScreeningEvidenceOverview, type NoticeEvidence } from './ScreeningEvidenceOverview';

const entries = { inspector: '후보 상세', screening: '자료 확인', brief: '판단 보고서' };
const fieldLabels: Record<string, string> = {
  site_name: '사업지 이름', bcr: '자료에 나온 건폐율', far: '자료에 나온 용적률',
  jurisdiction: '관할 지역', district: '관할 지역', sigungu: '시군구', project_type: '사업 유형',
  business_type: '사업 유형', project_stage: '추진 단계', stage: '추진 단계', housing_total: '기록 총세대', lot_address: '기록 주소',
};

const originalAccess = {
  attachment_unavailable: ['첨부파일 열람 불가', '공고 본문에서 대체 게시 위치를 확인하거나 발행 기관에 첨부파일을 요청하세요.'],
  not_found: ['원문을 찾을 수 없음 (404)', '발행 기관의 고시·인가 목록에서 문서 번호로 최신 주소를 확인하세요.'],
  access_denied: ['원문 접근 권한 없음', '발행 기관에 열람 권한이나 공개본 제공을 요청하세요.'],
  not_verified: ['원문 접근 미확인', '발행 기관에서 원문 주소와 첨부 여부, 열람 조건을 확인하세요.'],
} as const;

const effectiveStatus = {
  effective: '효력 있음', not_yet_effective: '효력 발생 전', superseded: '대체됨', unknown: '미확인',
};

const applicabilityLabels: Record<NoticeEvidence['currentApplicability'], string> = {
  unresolved: '현재 적용 고시 미확정',
};
function PublishedNotices({ evidence, audit = false }: { evidence: NoticeEvidence; audit?: boolean }) {
  const { change_record: change } = evidence;
  const notices = evidence.history?.notices.length ? evidence.history.notices : evidence.notices;
  const priorAmendment = notices.find(notice => notice.cites_prior_amendment);
  const metadataUrl = evidenceUrl(change.official_url);
  const heading = audit ? '전체 고시 판본 비교' : '고척4구역 고시 비교';
  return <section aria-label={heading}>
    <h3>{heading}</h3>
    <p>공식 사업번호 {evidence.official_project_id} · {applicabilityLabels[evidence.currentApplicability]}</p>
    {audit && <ul className="cv-evidence-audit-documents" aria-label="고시 원문과 문서 위치">
      {notices.map(notice => {
        const url = evidenceUrl(notice.official_url);
        return <li className="cv-panel" key={notice.number}>
          <time dateTime={notice.publication_date}>{notice.publication_date}</time>
          <strong>{notice.number}</strong>
          <span>{notice.authority} · PDF p. {notice.pdf_page} · §{notice.section}</span>
          {url && <a href={url} target="_blank" rel="noopener noreferrer">구로구보 제{notice.gazette_number}호 (새 탭)</a>}
        </li>;
      })}
    </ul>}
    <div className="evidence-table" role={audit ? 'region' : undefined}
      aria-label={audit ? '공개 수치 비교표 스크롤 영역' : undefined} tabIndex={audit ? 0 : undefined}>
      <table aria-label="고시별 공개된 수치">
        <thead><tr><th scope="col">항목</th>{notices.map(notice => {
          const url = evidenceUrl(notice.official_url);
          return <th scope="col" key={notice.number}>{audit
            ? <time dateTime={notice.publication_date}>{notice.publication_date}</time> : <>
            공개된 수치<br />
            {notice.authority}<br />
            {notice.number}<br />
            <time dateTime={notice.publication_date}>{notice.publication_date}</time><br />
            {url && <a href={url} target="_blank" rel="noopener noreferrer">구로구보 제{notice.gazette_number}호 (새 탭)</a>}<br />
            PDF p. {notice.pdf_page} · §{notice.section}</>}
          </th>;
        })}</tr></thead>
        <tbody>{publishedRows.map(([key, label, unit]) =>
          <tr key={key}><th scope="row">{label}</th>{notices.map(notice => {
            const value = notice.observations[key];
            // Group the integer part without changing the notice's decimal precision.
            const formatted = value?.replace(/^\d+/, integer => integer.replace(/\B(?=(\d{3})+$)/g, ','));
            return <td key={notice.number}>{formatted == null ? '미확인' : `${formatted} ${unit}`}</td>;
          })}</tr>
        )}</tbody>
      </table>
    </div>
    {priorAmendment && <p>{priorAmendment.number}는 이전 변경 고시 {priorAmendment.cites_prior_amendment}을 인용합니다.</p>}
    <section className={audit ? 'cv-panel cv-evidence-audit-change' : undefined}>
    <h4>이후 고시 변경 내역</h4>
    <p>{change.authority} · {change.number} · <time dateTime={change.record_date}>{change.record_date}</time></p>
    {change.document_access === 'contents_unavailable' && <p>변경 기록은 확인했으나 문서 내용을 열람할 수 없습니다.</p>}
    <p>변경 내용·효력 발생일·현재 공개 여부 미확인.
      {metadataUrl && <> <a href={metadataUrl} target="_blank" rel="noopener noreferrer">정보공개포털 기록 (새 탭)</a></>}
    </p>
    </section>
  </section>;
}

type CandidateContext = ReturnType<typeof candidateEvidenceContext>;
type ReaderProps = { entry: EvidenceEntry; session: Session } | {
  entry: 'inspector';
  source: SiteSource | undefined;
  candidate: CandidateContext | null;
  openerContainer: HTMLElement | null;
  focusFallback: () => HTMLElement | null;
};

export function EvidenceReader(props: ReaderProps) {
  const { entry } = props;
  const [context, setContext] = useState<EvidenceContext | CandidateContext | null>(null);
  const [field, setField] = useState('');
  const [expanded, setExpanded] = useState(false);
  const [audit, setAudit] = useState(false);
  const [invalidated, setInvalidated] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const auditTrigger = useRef<HTMLButtonElement>(null);
  const auditHeading = useRef<HTMLHeadingElement>(null);
  const auditFocus = useRef(false);
  const title = useId();
  const current = 'session' in props
    ? evidenceContext(props.session, entry)
    : props.candidate;
  const source = 'session' in props ? props.session.view.source : props.source;
  const row = current && source && selectedEvidenceRow(source, current.siteId, current.siteVersion);
  const fields = row ? Object.keys(fieldLabels).filter(key => Object.hasOwn(row.fields, key)) : [];
  const isScreening = entry === 'screening';
  const auditVisible = !isScreening || audit;
  const evidenceField = auditVisible ? field : fields[0] ?? '';
  const projection = !context || invalidated ? null : 'sessionId' in context
    ? ('session' in props ? projectEvidence(props.session, context, evidenceField) : null)
    : ('source' in props ? projectCandidateEvidence(props.source, props.candidate, context, field) : null);
  const stale = invalidated || projection?.state === 'stale';
  const unavailable = projection?.state === 'unavailable' && projection.reason !== 'field_unavailable' &&
    projection.reason !== 'rights_restricted';
  useLayoutEffect(() => {
    if (stale || unavailable) setInvalidated(true);
  }, [stale, unavailable]);
  useEffect(() => {
    if (context && !dialog.current?.open) dialog.current?.showModal();
  }, [context]);
  useLayoutEffect(() => {
    if (!auditFocus.current) return;
    auditFocus.current = false;
    if (audit) {
      if (dialog.current) dialog.current.scrollTop = 0;
      auditHeading.current?.focus({ preventScroll: true });
    } else {
      auditTrigger.current?.focus();
    }
  }, [audit]);

  function reset() {
    setContext(null);
    setExpanded(false);
    setAudit(false);
    setInvalidated(false);
  }

  function close() {
    dialog.current?.close();
    reset();
    const button = opener.current;
    if (button?.isConnected && !button.disabled) button.focus();
    else if ('focusFallback' in props) props.focusFallback()?.focus();
  }

  function toggleAudit() {
    auditFocus.current = true;
    setAudit(value => !value);
  }

  const siteName = projection?.state === 'available' && !evidenceRightsRestricted(row?.fields.site_name?.evidence.usage_rights)
    && typeof row?.fields.site_name?.value === 'string' ? row.fields.site_name.value : '';
  const heading = isScreening ? (siteName ? `${siteName} · 사업계획 검토 근거` : '사업계획 검토 근거') : '판단 전에 확인할 근거';
  const trigger = <button type="button" className="secondary" ref={opener} disabled={!fields.length}
    onClick={() => { setField(fields[0]); setContext(current); }}>
    {entry === 'screening' ? '근거·판본 열람' : `${'openerContainer' in props ? '선택 후보' : entries[entry]} 근거·판본 열람`}
  </button>;
  return <>
    {/* The dialog stays mounted when the Inspector and its opener disappear. */}
    {'openerContainer' in props
      ? props.openerContainer && createPortal(trigger, props.openerContainer)
      : <>{trigger}{!fields.length && <p className="muted">선택 사업지의 연결된 근거가 없습니다.</p>}</>}
    <dialog ref={dialog} className={`product-evidence-reader${isScreening ? ' cv-screening-evidence-reader' : ''}${expanded || audit ? ' is-expanded' : ''}`} aria-labelledby={title}
      onCancel={event => { event.preventDefault(); close(); }}>
      <div className="cv-modal-head"><h2 id={title}>{heading}</h2>
        <button type="button" className="cv-modal-close" aria-label="근거 열람 닫기" onClick={close}><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg></button>
      </div>
      {!isScreening && <><button type="button" className="secondary" aria-pressed={expanded}
        onClick={() => setExpanded(value => !value)}>전체 화면으로 읽기</button>
      <p className="bad">법적 적용 미판정 · 법적 상한 미확인</p>
      <p>{'source' in props ? 'Atlas에서 후보 자료를 열람합니다.' : `${entries[entry]}에서 열람 · 닫으면 검토 화면으로 돌아갑니다.`}</p>
      </>}
      {isScreening && !audit && context && !stale && !unavailable && <ScreeningEvidenceOverview
        evidence={projection?.state === 'available' ? projection.notices : null} />}
      {isScreening && audit && <div className="cv-evidence-audit-heading">
        <h3 tabIndex={-1} ref={auditHeading}>전체 근거 및 원문</h3>
        <button type="button" className="secondary" onClick={toggleAudit}>요약으로 돌아가기</button>
      </div>}
      {auditVisible && <div className={isScreening ? 'cv-evidence-audit' : undefined}>
      {projection?.state === 'available' && projection.notices?.comparison === 'available' &&
        <PublishedNotices evidence={projection.notices} audit={isScreening} />}
      <div className={isScreening ? 'cv-evidence-audit-field cv-panel' : undefined}>
      {isScreening && <h3>관측 항목과 출처</h3>}
      {context && !stale && !unavailable && fields.length > 0 &&
        <label>확인할 관측 항목<select value={field} onChange={event => setField(event.target.value)}>
          {fields.map((key, index) => <option key={key} value={key}>{Object.hasOwn(fieldLabels, key) ? fieldLabels[key] : `기타 관측 항목 ${index + 1}`}</option>)}
        </select></label>}
      {projection?.state === 'available' ? <>
        <h3>{projection.notices ? '서울시 사업지 목록에 나온 값' : '자료에 나온 값'}</h3>
        <p data-testid="reader-observation">{projection.observation.value == null ? '미확인' : String(projection.observation.value)}
          {(!isScreening || field !== 'site_name') && <> {projection.observation.unit ?? '단위 미확인'}</>} · {observationLabel(projection.observation.status)}</p>
        <details><summary>어떤 자료를 사용했나요?</summary><dl>
          <dt>자료 이름</dt><dd>{sourceName(projection.source.id)}</dd>
          <dt>자료 판본</dt><dd>{projection.source.version ?? '미확인'}</dd>
          <dt>기준일 / 조회일</dt><dd>{projection.source.referenceDate ?? '미확인'} / {projection.source.retrievedAt ?? '미확인'}</dd>
          <dt>이 자료로 확인할 수 있는 내용</dt><dd>{plainText(projection.source.scope, '자세한 내용은 원문에서 확인해 주세요')}</dd>
          <dt>자료 방식 / 상태</dt><dd>{modeLabel(projection.source.mode)} / {reasonLabel(projection.source.state)}</dd>
          <dt>이용권</dt><dd>{rightsLabel(projection.rights.status)} · 문서 열람·복제 권한 미확인</dd>
        </dl></details>
        <details open><summary>원문과 현재 적용 여부</summary>
          <dl>
            <dt>원문 접근</dt><dd>{originalAccess[projection.original.access][0]}</dd>
            <dt>문서 내 위치</dt><dd>{projection.original.locator ?? '미확인'}</dd>
            <dt>적용 판본</dt><dd>미확정</dd>
          </dl>
          <p>{originalAccess[projection.original.access][1]}</p>
          {projection.source.url && <p>출처 참고 주소 <a href={projection.source.url} target="_blank" rel="noopener noreferrer">제공된 출처 주소 열기 (새 탭)</a></p>}
          {projection.original.conflicts.length > 0 && <div className="evidence-table">
            <table>
              <caption>상충 판본 · 적용 판본 미확정</caption>
              <thead><tr><th scope="col">비교 항목</th>{projection.original.conflicts.map((version, i) =>
                <th scope="col" key={i}>{version.version ?? '판본 미확인'}</th>)}</tr></thead>
              <tbody>
                <tr><th scope="row">출처</th>{projection.original.conflicts.map((version, i) => <td key={i}>{sourceName(version.sourceId)}</td>)}</tr>
                <tr><th scope="row">기준일</th>{projection.original.conflicts.map((version, i) => <td key={i}>{version.referenceDate ?? '미확인'}</td>)}</tr>
                <tr><th scope="row">효력 상태</th>{projection.original.conflicts.map((version, i) => <td key={i}>{effectiveStatus[version.effectiveStatus]}</td>)}</tr>
              </tbody>
            </table>
            <p>발행 기관의 변경 고시와 효력일을 대조해 적용 판본을 확인하세요.</p>
          </div>}
        </details>
        {!isScreening && <><h3>다음에 확인할 자료</h3>
        <p>{projection.notices
          ? '구로구에서 이후 고시 변경 내역의 원문과 효력일을 확인하고, 법정 대지·필지 범위와 예외 조건을 대조하세요.'
          : '공식 사업 식별, 고시·인가 원문, 변경 계보·효력일, 법정 대지·필지 범위, 예외 조건과 원문 이용권을 확인하세요. 관할 기관과 접근 경로는 현재 자료에서 미확인입니다.'}</p>
        {projection.applicability.nextAction && <p>{plainText(projection.applicability.nextAction)}</p>}</>}
      </> : context && <p role="status">{stale ? '열람 중 후보·판본·입력 또는 자료 상태가 바뀌었습니다. 닫고 현재 근거를 다시 여세요.' : '현재 연결된 근거를 확인할 수 없습니다.'}</p>}
      </div>
      </div>}
      {isScreening ? <>
        {!audit && context && (stale || unavailable) && <p role="status">{stale
          ? '열람 중 후보·판본·입력 또는 자료 상태가 바뀌었습니다. 닫고 현재 근거를 다시 여세요.'
          : '현재 연결된 근거를 확인할 수 없습니다.'}</p>}
        <footer className="cv-evidence-finance-footer">
          <p>법적 적용 미판정 · 법적 상한 미확인</p>
          {!audit && !stale && !unavailable && <button type="button" className="secondary" ref={auditTrigger} onClick={toggleAudit}>전체 근거 및 원문 열람</button>}
          <button type="button" onClick={close}>닫기</button>
        </footer>
      </> : <button type="button" onClick={close}>{entries[entry]}으로 돌아가기</button>}
    </dialog>
  </>;
}
