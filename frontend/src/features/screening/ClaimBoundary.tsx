import { useId, useState, type ReactNode } from 'react';
import type { ProjectReview, Session } from '../../contracts';
import { reviewState } from '../../state';
import { claimGuidance } from '../site-selection/candidate-copy';
import { EvidenceReader } from '../evidence/EvidenceReader';
import { evidenceRightsRestricted, evidenceUrl, selectedEvidenceRow } from '../evidence/evidence-reader';
import { StatusBadge } from '../../shared/ui/StatusBadge';
import { claimVersionLabel, modeLabel, plainText, reasonLabel, rightsLabel, sourceName } from './evidence-copy';

const axisNames = {
  catalog: '후보 목록',
  official_identity: '공식 사업 식별',
  spatial: '공간 범위',
  administrative_edition: '적용 인가판본',
  legal_applicability: '법적 적용성',
  finance_input: '금융 입력',
  scenario: '가정 시나리오',
} as const;

const axisGroups = [
  { title: '사업지 및 공간', keys: ['catalog', 'official_identity', 'spatial'] },
  { title: '법률 및 인허가', keys: ['administrative_edition', 'legal_applicability'] },
  { title: '금융 및 사업성', keys: ['finance_input', 'scenario'] },
] as const satisfies ReadonlyArray<{ title: string; keys: ReadonlyArray<keyof typeof axisNames> }>;

const axisQuestions: Record<keyof typeof axisNames, string> = {
  catalog: '목록 출처와 기준일을 확인하세요.',
  official_identity: '공식 사업 식별 근거를 확인하세요.',
  spatial: '사업지 위치·경계·필지 근거를 확인하세요.',
  administrative_edition: '적용할 인가·변경판본을 확인하세요.',
  legal_applicability: '법정 대지·적용 조례·예외와 독립 검토가 필요합니다.',
  finance_input: '현재 입력의 가정과 지원 범위를 확인하세요.',
  scenario: '현재 입력으로 계산한 결과인지 확인하세요.',
};

function OfficialProjectRecord({ project }: { project: ProjectReview }) {
  const url = evidenceUrl(project.identity_url);
  const date = <>카탈로그 기준일 <time dateTime={project.catalog_date}>{project.catalog_date}</time></>;
  return <>{url ? <a href={url} target="_blank" rel="noopener noreferrer">공식 사업 번호 {project.official_project_id}</a>
    : <>공식 사업 번호 {project.official_project_id}</>} · {date}</>;
}

const badgeLabels = { eligible: '근거 확인', limited: '범위 제한', blocked: '미산정', unknown: '미확인', not_tested: '미확인' } as const;
const stateTones = { eligible: 'confirmed', limited: 'limited', blocked: 'neutral', unknown: 'neutral', not_tested: 'neutral' } as const;
const conciseReasons: Record<string, string> = {
  catalogued_snapshot: '현재 참여 가능 여부는 미판단',
  official_boundary_unverified: '공식 경계·필지·법정 대지 확인 필요',
  version_unverified: '현재 유효한 인가판본 확인 필요',
  needs_expert: '법적 적합성·예외 조건 별도 검토',
};

const priorities = [
  ['사업지와 대지 범위', '공식 사업 식별·경계·법정 대지와 필지 연결'],
  ['현재 적용할 판본', '유효 인가·변경 고시·효력일·변경 계보'],
  ['법적 적용 근거', '조례·예외 조건과 전문가의 독립 검토'],
] as const;

function ScreeningClaims({ session, claim, usedMaterials }: {
  session: Session;
  claim: NonNullable<ReturnType<typeof reviewState.claim>>;
  usedMaterials?: ReactNode;
}) {
  const { source, mapping } = session.view;
  const row = selectedEvidenceRow(source, mapping.site_id, mapping.site_version);
  const permitted = !!row && ![row.usage_rights, claim.usage_rights, source.usage_rights].some(evidenceRightsRestricted);
  const project = permitted ? source.project_review : undefined;
  const keys = axisGroups.flatMap(group => [...group.keys]);
  const [materialsOpen, setMaterialsOpen] = useState(false);
  const materialsId = useId();
  const label = (key: keyof typeof axisNames) => key === 'legal_applicability' ? '전문가 검토 필요'
    : key === 'official_identity' && project ? '기록 연결' : badgeLabels[claim.axes[key].state];
  const tone = (key: keyof typeof axisNames) => key === 'legal_applicability' ? 'expert'
    : key === 'official_identity' && project ? 'confirmed' : stateTones[claim.axes[key].state];
  const allowedSources = (key: keyof typeof axisNames) => permitted
    ? claim.axes[key].source.filter(item => !evidenceRightsRestricted(item.usage_rights)) : [];
  const siteEvidence = permitted && !evidenceRightsRestricted(row?.fields.site_name?.evidence.usage_rights)
    ? row?.fields.site_name?.evidence : undefined;
  const catalogSource = siteEvidence ?? allowedSources('catalog')[0];
  const catalogUrl = catalogSource?.document_access !== 'access_denied' ? evidenceUrl(catalogSource?.source_url) : null;
  const catalogName = sourceName(typeof catalogSource?.source_id === 'string' ? catalogSource.source_id : undefined);
  const referenceDate = typeof catalogSource?.reference_date === 'string' ? catalogSource.reference_date : null;
  const retrievedAt = typeof catalogSource?.retrieved_at === 'string' ? catalogSource.retrieved_at : null;
  const projectUrl = evidenceUrl(project?.identity_url);

  return <div className="cv-screening-integrated">
    <section aria-labelledby="screening-status" className="cv-stack">
      <h3 id="screening-status" className="cv-h2">항목별 확인 상태 및 근거</h3>
      <div className="cv-screening-grid">{axisGroups.map(group => <section key={group.title} className="cv-surface cv-screening-group">
        <h4 className="cv-screening-inset">{group.title}</h4>
        <ul className="cv-screening-inset">{group.keys.map(key => {
          const item = claim.axes[key];
          const reason = reasonLabel(item.reason, key);
          const detail = key === 'official_identity' && project ? '공식 사업지 기록 연결'
            : key === 'scenario' ? plainText(item.scope, reason) : conciseReasons[item.reason] ?? reason;
          return <li className="cv-screening-item" key={key}>
            <div className="cv-screening-item-heading">
              <strong>{axisNames[key]}</strong>
              <span className={`cv-screening-state cv-screening-state-${tone(key)}`}>{label(key)}</span>
            </div>
            <p>{detail}</p>
          </li>;
        })}</ul>
      </section>)}</div>
    </section>
    <section aria-label="자료 출처 및 기준일" className="cv-panel cv-screening-band">
      <div className="cv-screening-grid cv-screening-provenance">
        <div className="cv-screening-inset">
          <h4>자료 출처·기준일</h4>
          <p>{catalogUrl ? <a href={catalogUrl} target="_blank" rel="noopener noreferrer">{catalogName}</a> : catalogName}</p>
          <p>자료 기준일 {referenceDate ?? '미확인'}</p>
        </div>
        <div className="cv-screening-inset">
          <h4>공식 사업지 기록</h4>
          {project ? <>
            <p>{projectUrl ? <a href={projectUrl} target="_blank" rel="noopener noreferrer">공식 사업 번호 {project.official_project_id}</a>
              : <>공식 사업 번호 {project.official_project_id}</>}</p>
            <p>카탈로그 기준일 <time dateTime={project.catalog_date}>{project.catalog_date}</time></p>
          </> : <p>공식 사업지 기록 미확인</p>}
        </div>
        <div className="cv-screening-inset">
          <h4>전체 자료</h4>
          <button type="button" className="cv-link-button" aria-expanded={materialsOpen} aria-controls={materialsId}
            onClick={() => setMaterialsOpen(open => !open)}>이 사업지에 사용한 자료</button>
        </div>
      </div>
      <div id={materialsId} hidden={!materialsOpen} className="cv-screening-inset">
        {materialsOpen && <div className="cv-stack">
          <p>조회일 {retrievedAt ?? '미확인'} · {claimVersionLabel(claim.version)} · {modeLabel(claim.mode)} · {rightsLabel(claim.usage_rights)}</p>
          <dl className="cv-screening-evidence-records">{keys.map(key => {
            const axis = claim.axes[key];
            const sources = allowedSources(key);
            const links = [...new Set(sources.flatMap(item => {
              const url = item.document_access !== 'access_denied' && evidenceUrl(item.source_url);
              return url ? [url] : [];
            }))];
            const names = [...new Set(sources.flatMap(item => typeof item.source_id === 'string' ? [sourceName(item.source_id)] : []))];
            return <div key={key}>
              <dt>{axisNames[key]}</dt>
              <dd><strong>사유</strong> {reasonLabel(axis.reason, key)}</dd>
              <dd><strong>기준일</strong> {axis.as_of.join(', ') || '미확인'}</dd>
              <dd><strong>적용 범위</strong> {plainText(axis.scope)}</dd>
              <dd><strong>다음 할 일</strong> {plainText(axis.next_action, axisQuestions[key])}</dd>
              <dd><strong>출처</strong> {names.join(', ') || '미확인'}{links.length > 0 ? links.map((url, index) =>
                <a key={url} href={url} target="_blank" rel="noopener noreferrer">원문 {index + 1}</a>)
                : permitted ? ' · 연결된 원문 주소 미확인' : ' · 이용 제한 또는 연결된 근거 없음'}</dd>
            </div>;
          })}</dl>
          {permitted && usedMaterials}
        </div>}
      </div>
    </section>
    <aside aria-labelledby="screening-next" className="cv-panel cv-screening-band cv-next-aside">
      <h3 id="screening-next" className="cv-h2 cv-screening-inset">먼저 확인할 자료</h3>
      <ol className="cv-screening-grid cv-screening-priorities">
        {priorities.map(([title, detail], index) => <li className="cv-screening-inset" key={title}>
          <span className="cv-screening-priority-number" aria-hidden="true">0{index + 1}</span>
          <h4>{title}</h4><p>{detail}</p>
        </li>)}
      </ol>
      <div className="cv-screening-inset cv-screening-next-footer">
        <p className="cv-tech">자동 법적 판정 꺼짐 · 자료 부족은 사업 부적격 판정이 아닙니다.<br />금융 분석은 별도 가정에 따릅니다.</p>
        <EvidenceReader session={session} entry="screening" />
      </div>
    </aside>
  </div>;
}

export function ClaimBoundary({ session, readerEntry = 'screening', usedMaterials }: { session: Session | null; readerEntry?: 'screening' | 'brief'; usedMaterials?: ReactNode }) {
  const claim = reviewState.claim(session);
  if (claim && session && readerEntry === 'screening') return <ScreeningClaims session={session} claim={claim} usedMaterials={usedMaterials} />;
  if (!claim) return <p className="bad">{readerEntry === 'screening' ? '연결된 사업지 근거가 없습니다. 후보 자료를 선택해 주세요. 법적 적용 여부 미확인.' : '사업지 근거 미연결 · 공식 관계와 법적 적격 미판정'}</p>;
  return <div className={`d4-judgment ${readerEntry === 'screening' ? 'd4-screening-layout' : ''}`}>
    <div className="claim-warning">
      <strong><span aria-hidden="true">∅ </span>{readerEntry === 'screening' ? '법적 적용 미판정 · 전문가 검토 필요' : '법적 적용 미판정 · 전문가 검토 필요'}</strong>
      <p>{readerEntry === 'screening' ? '자동 법적 판정 꺼짐 · 문서에 적힌 수치의 법적 적용 여부는 별도로 확인하세요' : '자동 법적 판정 꺼짐 · 법적 상한 미확인'}</p>
      {readerEntry !== 'screening' && <p>다음 확인: 법정 대지, 유효 인가·변경판본, 적용 조례·예외 및 독립 검토 근거</p>}
    </div>
    <div className="d4-next-action">
      {readerEntry === 'screening' ? <>
        <p className="eyebrow">다음 검토</p><h4>먼저 확인할 자료</h4>
      </> : <p><strong>먼저 근거·판본을 확인하세요.</strong> 자료가 부족하면 추가 실사 또는 보류를 검토하세요. 금융 분석은 별도 가정입니다.</p>}
      {session && <EvidenceReader session={session} entry={readerEntry} />}
      {readerEntry === 'screening' && <><ol className="d4-due-diligence" aria-label="추가 실사 자료">
        <li><strong>사업지·대지 범위</strong><span>공식 사업 식별·법정 대지·필지 연결 근거</span></li>
        <li><strong>인가·변경 고시와 효력일</strong><span>유효 인가·변경 고시·효력일과 변경 계보</span></li>
        <li><strong>적용 조례·예외 조건</strong><span>적용 조례·예외 조건과 전문가의 독립 검토</span></li>
      </ol>
      <p className="d4-action-note">자료 부족은 사업 부적합 판정이 아닙니다. 금융 분석은 별도 가정입니다.</p></>}
    </div>
    <h4>항목별 확인 상태</h4>
    <dl className="claim-overview">
      {(Object.keys(axisNames) as (keyof typeof axisNames)[]).map(key => {
        const project = session?.view.source.project_review;
        if (key === 'official_identity' && project) return <div key={key}><dt>{axisNames[key]}</dt>
          <dd><OfficialProjectRecord project={project} /></dd></div>;
        const axis = claim.axes[key];
        const guidance = readerEntry === 'screening' ? claimGuidance(key, axis.state, axis.reason) : null;
        return <div key={key}><dt>{axisNames[key]}</dt>
          <dd><StatusBadge label={key === 'legal_applicability' ? '전문가 검토 필요' :
            ({ eligible: '근거 확인', limited: '범위 제한', blocked: '미산정', unknown: '미확인', not_tested: '미확인' } as const)[axis.state]} />
            {guidance && <p className="d4-axis-guidance">{guidance}</p>}
            <details><summary>{axisNames[key]} 사유·기준일·범위</summary>
              <p>{axisQuestions[key]}</p>
              <p>자료 기준일 · {axis.as_of.join(', ') || '미확인'}</p>
              <p>상태 · {reasonLabel(axis.reason, key)}</p>
              <p>범위 · {plainText(axis.scope)}</p>
              <p>다음 할 일 · {plainText(axis.next_action)}</p>
            </details></dd></div>;
      })}
    </dl>
    <details className="d4-technical"><summary>자료별로 어디까지 확인했는지 보기</summary><p>{claimVersionLabel(claim.version)} · {modeLabel(claim.mode)} · {rightsLabel(claim.usage_rights)}</p></details>
  </div>;
}
