import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { Session, SiteSource } from '../../contracts';
import { modeLabel, observationLabel, plainText, reasonLabel, rightsLabel, sourceName } from '../screening/evidence-copy';
import { evidenceProblem, sourceProblem } from '../site-selection/candidate-copy';
import {
  candidateEvidenceContext, evidenceContext, evidenceRightsRestricted, evidenceSourceIssue, evidenceUrl,
  projectCandidateEvidence, projectEvidence, selectedEvidenceRow, sessionEvidence,
  type EvidenceContext, type EvidenceEntry,
} from './evidence-reader';
import { RegionalEvidence } from './RegionalEvidence';

const staleNotice = '열람 중 후보·판본·입력 또는 자료 상태가 바뀌었습니다. 닫고 현재 근거를 다시 여세요.';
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

type NoticeEvidence = NonNullable<Extract<ReturnType<typeof projectEvidence>, { state: 'available' }>['notices']>;
const publishedRows = [
  ['site_area_m2', '대지면적', '㎡'],
  ['building_footprint_m2', '건축면적', '㎡'],
  ['gross_floor_area_m2', '총연면적', '㎡'],
  ['building_coverage_ratio_pct', '건폐율', '%'],
  ['floor_area_ratio_pct', '용적률', '%'],
] as const;

type Observation = Pick<Extract<ReturnType<typeof projectEvidence>, { state: 'available' }>,
  'observation' | 'source' | 'original' | 'rights'>;

function PublishedNotices({ evidence }: { evidence: NoticeEvidence }) {
  const { change_record: change } = evidence;
  const notices = evidence.history?.notices.length ? evidence.history.notices : evidence.notices;
  const authorities = [...new Set(notices.map(notice => notice.authority))];
  const priorAmendment = notices.find(notice => notice.cites_prior_amendment);
  const metadataUrl = evidenceUrl(change.official_url);
  const latest = notices.reduce((date, notice) => notice.publication_date > date ? notice.publication_date : date, '');
  const laterChange = latest && change.record_date > latest;
  return <div className="peak-reader-overview">
    <section className="peak-reader-comparison">
      <h3>고시별 공개 수치 비교</h3>
      <p className="peak-reader-muted">{authorities.join(' · ')}</p>
      <div className="evidence-table">
        <table aria-label="고시별 공개된 수치">
          <thead><tr><th scope="col">항목</th>{notices.map(notice =>
            <th scope="col" key={notice.number}>{notice.number}</th>)}</tr></thead>
          <tbody>
            <tr className="peak-reader-table-date"><th scope="row">고시일</th>{notices.map(notice =>
              <td key={notice.number}><time dateTime={notice.publication_date}>{notice.publication_date.replaceAll('-', '.')}</time></td>)}</tr>
            {publishedRows.map(([key, label, unit]) =>
              <tr key={key}><th scope="row">{label}</th>{notices.map(notice => {
                const value = notice.observations[key];
                const [integer, fraction] = value?.split('.') ?? [];
                return <td key={notice.number}>{integer === undefined ? '미확인' :
                  <span className="peak-reader-quantity">
                    <span>{integer.replace(/\B(?=(\d{3})+$)/g, ',')}</span>
                    <span>{fraction === undefined ? '' : `.${fraction}`}</span>
                    <span>{` ${unit}`}</span>
                  </span>}</td>;
              })}</tr>)}
            <tr className="peak-reader-table-links"><th scope="row">고시 원문</th>{notices.map(notice => {
              const url = evidenceUrl(notice.official_url);
              return <td key={notice.number}>{url
                ? <a href={url} aria-label={`${notice.number} 원문 열람 (새 탭)`} target="_blank" rel="noopener noreferrer">원문 열람 ↗</a>
                : '주소 미확인'}</td>;
            })}</tr>
          </tbody>
        </table>
      </div>
      <p className="peak-reader-muted">각 고시에 기록된 공개 수치입니다.</p>
    </section>
    <aside className="peak-reader-applicability">
      <h3>현재 적용 고시 확인 필요</h3>
      <p>{laterChange ? `${latest.slice(0, 4)}년 고시 이후에도 변경 기록이 있어, 비교표의 최신 수치가 현재도 유효한지는 확인되지 않았습니다.`
        : '확보한 고시만으로 현재 적용할 판본과 효력일을 확인할 수 없습니다.'}</p>
      <h4>검토 시 유의사항</h4>
      <p>비교표의 수치는 고시별 변화를 살펴보는 데 사용할 수 있습니다. 현재 법적 적용 여부는 미판정이며 법적 상한도 미확인입니다.</p>
      <h4>추가로 필요한 자료</h4>
      <p>후속 변경 고시 원문 및 효력 발생일</p>
      <p>{change.authority} · {change.number} · <time dateTime={change.record_date}>{change.record_date}</time></p>
      {change.document_access === 'contents_unavailable' &&
        <p>변경 기록은 확인했습니다. 문서 내용, 효력 발생일, 현재 공개 여부는 미확인입니다.</p>}
      {metadataUrl && <a className="peak-button" href={metadataUrl} target="_blank" rel="noopener noreferrer">변경 기록 열람 ↗</a>}
      {priorAmendment && <p className="peak-reader-muted">{priorAmendment.number}는 이전 변경 고시 {priorAmendment.cites_prior_amendment}을 인용합니다.</p>}
    </aside>
  </div>;
}

function ObservationDetail({ value, notices, officialId }: {
  value: Observation; notices?: NoticeEvidence | null; officialId?: string;
}) {
  const { observation, source, original, rights } = value;
  const noticeRows = notices?.history?.notices.length ? notices.history.notices : notices?.notices;
  return <div className="peak-reader-observation" aria-live="polite">
    <section>
      <h4>자료에 기록된 정보</h4>
      <p data-testid="reader-observation"><strong>{observation.value == null ? '미확인' : String(observation.value)}</strong>
        {observation.value != null && observation.unit ? ` ${observation.unit}` : ''} · {observationLabel(observation.status)}</p>
    </section>
    <section>
      <h4>어떤 자료에서 확인했나요?</h4>
      <dl className="peak-reader-provenance">
        <div><dt>자료명</dt><dd>{sourceName(source.id)}</dd></div>
        <div><dt>기준일</dt><dd>{source.referenceDate ?? '미확인'}</dd></div>
        <div><dt>판본</dt><dd>{source.version ?? '미확인'}</dd></div>
      </dl>
    </section>
    <section>
      <h4>어디까지 활용할 수 있나요?</h4>
      <p>{plainText(source.scope, '자료의 적용 범위는 미확인입니다. 자세한 내용은 원문에서 확인해 주세요.')}</p>
      {original.conflicts.length > 0 && <p className="peak-reader-warning">상충 판본이 있습니다. 발행 기관의 변경 고시와 효력일을 대조해 적용 판본을 확인하세요.</p>}
    </section>
    <section>
      <h4>연결된 원문 자료</h4>
      <p><strong>{originalAccess[original.access][0]}</strong> · {originalAccess[original.access][1]}</p>
      {source.url && <a href={source.url} target="_blank" rel="noopener noreferrer">출처 참고 주소 열기 ↗</a>}
    </section>
    <details className="peak-reader-metadata">
      <summary>자료 상세 정보</summary>
      <dl className="peak-reader-provenance">
        {(notices?.official_project_id ?? officialId) && <div><dt>공식 사업번호</dt><dd>{notices?.official_project_id ?? officialId}</dd></div>}
        <div><dt>자료 조회일</dt><dd>{source.retrievedAt ?? '미확인'}</dd></div>
        <div><dt>자료 수집 방식 / 상태</dt><dd>{modeLabel(source.mode)} / {reasonLabel(source.state)}</dd></div>
        <div><dt>자료 이용권</dt><dd>{rightsLabel(rights.status)} · 문서 열람·복제 권한 미확인</dd></div>
        <div><dt>원문 접근</dt><dd>{originalAccess[original.access][0]}</dd></div>
        <div><dt>문서 내 위치</dt><dd>{original.locator ?? '미확인'}</dd></div>
        <div><dt>적용 판본</dt><dd>미확정</dd></div>
      </dl>
      {!!noticeRows?.length && <dl className="peak-reader-provenance">{noticeRows.map(notice =>
        <div key={notice.number}><dt>{notice.number}</dt><dd>{notice.authority} · 구보 제{notice.gazette_number}호 · PDF p. {notice.pdf_page} · §{notice.section}</dd></div>)}</dl>}
      {original.conflicts.length > 0 && <div className="evidence-table">
        <table>
          <caption>상충 판본 · 적용 판본 미확정</caption>
          <thead><tr><th scope="col">비교 항목</th>{original.conflicts.map((version, i) =>
            <th scope="col" key={i}>{version.version ?? '판본 미확인'}</th>)}</tr></thead>
          <tbody>
            <tr><th scope="row">출처</th>{original.conflicts.map((version, i) => <td key={i}>{sourceName(version.sourceId)}</td>)}</tr>
            <tr><th scope="row">기준일</th>{original.conflicts.map((version, i) => <td key={i}>{version.referenceDate ?? '미확인'}</td>)}</tr>
            <tr><th scope="row">효력 상태</th>{original.conflicts.map((version, i) => <td key={i}>{effectiveStatus[version.effectiveStatus]}</td>)}</tr>
          </tbody>
        </table>
      </div>}
    </details>
  </div>;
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
  // 열람 중 근거가 닫히면 그 시점의 사유 문구를 고정한다(닫힌 뒤에는 projection이 null이 된다).
  const [invalidated, setInvalidated] = useState<string | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const title = useId();
  const current = 'session' in props
    ? evidenceContext(props.session, entry)
    : props.candidate;
  const source = 'session' in props ? props.session.view.source : props.source;
  const row = current && source && selectedEvidenceRow(source, current.siteId, current.siteVersion);
  const fields = row ? Object.keys(fieldLabels).filter(key => Object.hasOwn(row.fields, key)) : [];
  const sourceIssue = source
    ? evidenceSourceIssue(source.state, source.freshness, ...('session' in props ? [props.session.view.freshness] : []))
    : null;
  // 지역 근거는 사업지 단위 자료라 필드 하나가 아니라 세션·원천·행 이용권으로 연다.
  const regionalPermitted = 'session' in props ? sessionEvidence(props.session).state === 'available'
    : !!source && !!row && !evidenceRightsRestricted(source.usage_rights) && !evidenceRightsRestricted(row.usage_rights);
  const project = (key: string) => !context || invalidated ? null : 'sessionId' in context
    ? ('session' in props ? projectEvidence(props.session, context, key) : null)
    : ('source' in props ? projectCandidateEvidence(props.source, props.candidate, context, key) : null);
  const projection = project(field);
  const site = field === 'site_name' ? projection : project('site_name');
  const siteName = site?.state === 'available' && typeof site.observation.value === 'string'
    ? site.observation.value : null;
  const overview = site?.state === 'available' ? site : projection?.state === 'available' ? projection : null;
  const notices = overview?.notices;
  // 원천 0건·실패·stale·제공 범위 밖은 상태별 문구로, 그 밖의 결속 불일치는 일반 문구로 둔다.
  const invalidation = projection?.state === 'stale' ? staleNotice
    : projection?.state === 'unavailable' && projection.reason !== 'field_unavailable' && projection.reason !== 'rights_restricted'
      ? evidenceProblem(projection.reason, projection.reason === 'source_unavailable' ? sourceIssue : null) : null;
  const notice = invalidated ?? invalidation;
  useLayoutEffect(() => {
    if (invalidation && !invalidated) setInvalidated(invalidation);
  }, [invalidation, invalidated]);
  useEffect(() => {
    if (context && !dialog.current?.open) dialog.current?.showModal();
  }, [context]);

  function reset() {
    setContext(null);
    setExpanded(false);
    setInvalidated(null);
  }

  function close() {
    dialog.current?.close();
    reset();
    const button = opener.current;
    if (button?.isConnected && !button.disabled) button.focus();
    else if ('focusFallback' in props) props.focusFallback()?.focus();
  }

  const trigger = <button type="button" className="secondary" ref={opener} disabled={!fields.length}
    onClick={() => { setField(fields[0]); setContext(current); }}>
    {entry === 'screening' ? '근거·판본 열람' : `${'openerContainer' in props ? '선택 후보' : entries[entry]} 근거·판본 열람`}
  </button>;
  return <>
    {/* The dialog stays mounted when the Inspector and its opener disappear. */}
    {'openerContainer' in props
      ? props.openerContainer && createPortal(trigger, props.openerContainer)
      : <>{trigger}{!fields.length && <p className="muted">{sourceIssue ? sourceProblem(sourceIssue) : evidenceProblem('selected_site_unavailable', null)}</p>}</>}
    <dialog ref={dialog} className={`product-evidence-reader peak-evidence-reader${expanded ? ' is-expanded' : ''}`} aria-labelledby={title}
      onCancel={event => { event.preventDefault(); close(); }}>
      <div className="peak-reader-head">
        <div><h2 id={title}>근거·판본 열람</h2>{siteName && <p>{siteName}</p>}</div>
        <div className="peak-reader-tools">
          <button type="button" autoFocus aria-label="전체 화면으로 읽기" title={expanded ? '기본 크기로 돌아가기' : '전체 화면으로 읽기'}
            aria-pressed={expanded} onClick={() => setExpanded(value => !value)}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <path d={expanded ? 'M4 9h5V4m11 5h-5V4M4 15h5v5m11-5h-5v5' : 'M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5'} />
            </svg>
          </button>
          <button type="button" aria-label="근거 열람 닫기" onClick={close}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </div>
      </div>
      <div className="peak-reader-body">
        {context && notice ? <p role="status">{notice}</p> : context && <>
          {notices?.comparison === 'available' ? <PublishedNotices evidence={notices} /> :
            <section className="peak-reader-applicability">
              <h3>현재 적용 고시 확인 필요</h3>
              <p>연결된 고시 비교 자료가 없습니다. 법적 적용 여부는 미판정이며 법적 상한도 미확인입니다.</p>
              <p>공식 사업 식별, 고시·인가 원문, 변경 계보·효력일, 법정 대지·필지 범위, 예외 조건과 원문 이용권을 확인하세요. 관할 기관과 접근 경로는 현재 자료에서 미확인입니다.</p>
            </section>}
          {regionalPermitted && source?.project_review?.regional_evidence &&
            <RegionalEvidence project={source.project_review} session={'session' in props ? props.session : undefined} />}
          {notices && <p className="peak-reader-muted">법정 대지·필지 범위와 예외 조건도 함께 확인하세요.</p>}
          {overview?.applicability.nextAction && <p className="peak-reader-muted">{plainText(overview.applicability.nextAction)}</p>}
          {!!overview?.original.conflicts.length &&
            <p className="peak-reader-warning">관측 자료에서 상충 판본이 확인되었습니다. 세부 관측값에서 각 판본의 효력 상태를 확인하세요.</p>}
          <details className="peak-reader-details">
            <summary>세부 관측값 및 자료 출처</summary>
            <p className="peak-reader-muted">항목을 선택하면 기록값과 출처, 활용 범위를 확인할 수 있습니다.</p>
            <div className="peak-reader-fields">
              <div role="group" aria-label="확인할 관측 항목" className="peak-reader-field-list">
                {fields.map((key, index) => <button type="button" key={key} aria-pressed={key === field} onClick={() => setField(key)}>
                  {Object.hasOwn(fieldLabels, key) ? fieldLabels[key] : `기타 관측 항목 ${index + 1}`} <span aria-hidden="true">›</span>
                </button>)}
              </div>
              {projection?.state === 'available' ? <ObservationDetail key={field} value={projection} notices={notices}
                officialId={'session' in props ? props.session.view.source.project_review?.official_project_id ?? undefined : undefined} />
                : <p role="status">{projection?.reason === 'rights_restricted'
                  ? '이용 제한으로 이 항목의 근거를 표시할 수 없습니다.'
                  : '이 항목에 연결된 관측 자료가 없습니다.'}</p>}
            </div>
          </details>
        </>}
      </div>
      <div className="peak-reader-footer"><button type="button" className="primary" onClick={close}>검토 화면으로 돌아가기</button></div>
    </dialog>
  </>;
}
