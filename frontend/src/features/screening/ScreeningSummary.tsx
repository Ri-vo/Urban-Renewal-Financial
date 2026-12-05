import type { Session } from '../../contracts';
import { reviewState } from '../../state';
import { CandidateFacts, sourceLabel, CandidateEvidenceDetails } from '../site-selection/CandidateSelection';
import { ProjectEvidenceStatus } from '../site-selection/ProjectReviewEvidence';
import { EvidenceReader, RegulatoryEvaluationDetails } from '../evidence/EvidenceReader';
import { RegionalEvidence } from '../evidence/RegionalEvidence';
import { evidenceRightsRestricted, evidenceUrl } from '../evidence/evidence-reader';
import { ClaimBoundary, evidenceGate } from './ClaimBoundary';

export function CandidateSummary({ session }: { session: Session | null }) {
  if (!session) return <ClaimBoundary session={null} />;
  const { view, source_selection: selection } = session;
  const selected = view.source.records?.find(site => site.site_id === view.mapping.site_id && site.version === view.mapping.site_version);
  const project = view.source.project_review;
  const regulatory = reviewState.regulatoryEvaluations(session);
  // 열람 자료·사업지 기록·후보 값은 근거 열람과 같은 게이트를 통과할 때만 연다. 상태 문구는 남긴다.
  const { permitted, notice } = evidenceGate(session);
  // 이용 제한 필드는 후보 사실 목록에서 빼고, 상세에서 제한 사유를 보인다.
  const facts = selected && { ...selected, fields: Object.fromEntries(Object.entries(selected.fields)
    .filter(([, field]) => !evidenceRightsRestricted(field.evidence.usage_rights))) };
  const documents = new Map<string, { title: string; date: string; url: string }>();
  const observations = project?.spatial ?? [];
  for (const row of permitted ? observations : []) {
    const url = evidenceUrl(row.url);
    if (!row.applied || row.status !== 'observed' || !url) continue;
    const title = row.version.includes('입주자모집공고') ? '최초 분양공고'
      : row.version.includes('고시') ? '인가 물량' : row.version;
    documents.set(row.version, { title, date: row.date, url });
  }
  const needsReview = project ? [
    '공식 필지 소속',
    '현재 인가 내용',
    '후속 변경',
    '금융 약정',
    ...(observations.some(row => row.version.includes('입주자모집공고')) ? ['실제 계약 및 수납'] : ['일반분양 배분', '현행 설계']),
  ] : [];

  return <div className="cv-screening-overview">
    <section className="cv-screening-materials" aria-label="사업지 검토 자료">
      <section className="cv-surface cv-screening-card" aria-labelledby="screening-readable">
        <h3 id="screening-readable">열람 가능 자료 <span className="cv-screening-count is-available">{documents.size}건</span></h3>
        {documents.size ? <ul className="cv-screening-documents">{Array.from(documents, ([version, doc]) =>
          <li key={version}>
            <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none"
              stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
              <path d="M13 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9zm0 0v6h6M9 13h6m-6 4h6" />
            </svg>
            <div><strong>{doc.title}</strong><time dateTime={doc.date}>{doc.date.replaceAll('-', '.')}</time></div>
            <a className="peak-button" href={doc.url} target="_blank" rel="noopener noreferrer"
              aria-label={`${doc.title} 열람 (새 탭)`}>열람 <span aria-hidden="true">›</span></a>
          </li>
        )}</ul> : <p className="muted">{notice ?? '연결된 열람 자료가 없습니다.'}</p>}
      </section>
      <section className="cv-surface cv-screening-card" aria-labelledby="screening-unverified">
        <h3 id="screening-unverified">추가 확인 필요 {project && <span className="cv-screening-count">{needsReview.length}항목</span>}</h3>
        {project ? <ul className="cv-screening-checks">{needsReview.map(item => <li key={item}>{item}</li>)}</ul>
          : <p className="muted">사업지 자료가 연결되면 확인 항목을 볼 수 있습니다.</p>}
      </section>
    </section>
    <section className="cv-legal-pill cv-screening-legal" aria-label="법적 적용 상태">
      <div className="cv-screening-legal-head">
        <h3>법적 적용 상태</h3><span>전문가 검토 필요</span>
      </div>
      <strong className="cv-screening-verdict">미판정</strong>
      <p><strong>우선 확인</strong> 사업지·대지 범위, 현재 적용할 인가판본, 법적 적용 근거</p>
    </section>
    {regulatory && <section className="cv-surface cv-screening-card cv-regulatory-section" aria-labelledby="screening-regulatory">
      <div className="cv-screening-legal-head">
        <h3 id="screening-regulatory">개별 규제 근거 평가</h3>
        <span>{regulatory.state === 'binding_conflict' ? '결속 충돌' : '근거 기반 평가 · 법적 적합성 별도'}</span>
      </div>
      <RegulatoryEvaluationDetails
        evaluations={regulatory.evaluations}
        bindingState={regulatory.state === 'binding_conflict' ? 'binding_conflict' : 'bound'}
        bindingReason={regulatory.state === 'binding_conflict' ? regulatory.reason : undefined}
        permitted={permitted}
        notice={notice}
      />
    </section>}
    <details className="peak-inset cv-screening-details">
      <summary>상세 확인 상태 및 자료 출처</summary>
      <ClaimBoundary session={session} />
      <details className="cv-screening-record">
        <summary>사업지 기록 및 사용 자료</summary>
        {!permitted && <p>{notice}</p>}
        {/* 게이트가 닫혀도 항목별 상태·사유는 남기고 출처·판본·기준일만 뺀다. */}
        {!permitted && project?.assessment && <ProjectEvidenceStatus project={{ ...project, assessment: Object.fromEntries(
          Object.entries(project.assessment).map(([key, row]) => [key, { ...row, sources: [] }])) }} />}
        {permitted && project && (() => {
          const identityUrl = !project.identity_conflict && evidenceUrl(project.identity_url ?? project.registry_identity?.source_url);
          return <>
            <p>{identityUrl
              ? <a href={identityUrl} target="_blank" rel="noopener noreferrer">공식 사업지 기록</a>
              : project.identity_conflict ? '공식 사업 식별 자료 충돌' : '공식 사업지 기록 미확인'} · 카탈로그 기준일 {project.catalog_date ?? '미제공'}</p>
            <RegionalEvidence project={project} session={session} />
            <ProjectEvidenceStatus project={project} />
          </>;
        })()}
        <p className="muted">자료 확인 시점 · {sourceLabel(view.freshness.retrieval)} / 기준일 {sourceLabel(view.freshness.reference)}</p>
        {selection && <p className="d4-assumption-note">직접 선택한 후보 · {sourceLabel(selection.original_state)}
          {selection.use_fallback ? ' · 기록 후보 사용' : ''} · 금융 입력은 별도 미검증 가정</p>}
        <details><summary>이 사업지에 사용한 자료</summary>
          {permitted && facts && <CandidateFacts site={facts} />}
          {permitted && selected && <details><summary>자료에 나온 내용과 기준일</summary>
            <CandidateEvidenceDetails key={selected.site_id} site={selected} />
          </details>}
        </details>
      </details>
    </details>
    <section className="cv-screening-next" aria-labelledby="screening-next">
      <h3 id="screening-next">다음 단계</h3>
      <div className="cv-screening-options">
        <div className="cv-surface cv-screening-card">
          <h4>자료 추가 확인</h4>
          <p>자료의 유효성과 적용 근거 확인</p>
          <EvidenceReader session={session} entry="screening" />
        </div>
        <div className="cv-surface cv-screening-card">
          <h4>개발안 검토 진행</h4>
          <p>미확인 자료의 한계를 고려해 가정으로 검토</p>
          <a className="peak-button primary" href="#/spatial">개발안 물량 확인 <span aria-hidden="true">→</span></a>
        </div>
      </div>
    </section>
    <p className="cv-tech">문서에 적힌 수치의 법적 적용 여부는 별도 확인이 필요합니다. 자료 부족만으로 사업 적격성을 판단할 수 없습니다. 금융 분석은 별도 가정에 따릅니다.</p>
  </div>;
}
