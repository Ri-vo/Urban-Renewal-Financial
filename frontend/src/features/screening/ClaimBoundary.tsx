import { useState } from 'react';
import type { ProjectReview, Session } from '../../contracts';
import { reviewState } from '../../state';
import { claimGuidance } from '../site-selection/candidate-copy';
import { CvModal } from '../../shared/ui/CvModal';
import { EvidenceReader } from '../evidence/EvidenceReader';
import { evidenceRightsRestricted, evidenceUrl, selectedEvidenceRow } from '../evidence/evidence-reader';
import { StatusBadge } from '../../shared/ui/StatusBadge';
import { claimVersionLabel, modeLabel, plainText, reasonLabel, rightsLabel } from './evidence-copy';

const axisNames = {
  catalog: '후보 목록',
  official_identity: '공식 사업 식별',
  spatial: '공간 범위',
  administrative_edition: '적용 인가판본',
  legal_applicability: '법적 적용성',
  finance_input: '금융 입력',
  scenario: '가정 시나리오',
} as const;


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
  const official = project.official_project_id ?? project.registry_identity?.official_project_id;
  const url = evidenceUrl(project.identity_url ?? project.registry_identity?.source_url);
  return <>{url ? <a href={url} target="_blank" rel="noopener noreferrer">공식 사업 번호 {official}</a>
    : <>공식 사업 번호 {official}</>} · 카탈로그 기준일 {project.catalog_date}</>;
}

const badgeLabels = { eligible: '근거 확인', limited: '범위 제한', blocked: '미산정', unknown: '미확인', not_tested: '미확인' } as const;
const badgeTone = { eligible: 'muted', limited: 'neutral', blocked: 'muted', unknown: 'neutral', not_tested: 'neutral' } as const;
const capabilities = {
  supply_quantity: '공급 총량', sale_allocation: '공급 배분', revenue: '근거가 연결된 수입',
  partial_financial_analysis: '일부 사업수지 지표', cash_flow: '월별 현금흐름',
} as const;

/** 확인 항목 점검 · 캔버스 v0.4 배치(상태 표 | 다음 검토, 항목별 근거 열람). */
function ScreeningClaims({ session, claim }: { session: Session; claim: NonNullable<ReturnType<typeof reviewState.claim>> }) {
  const project = session.view.source.project_review;
  const identityRecord = (key: keyof typeof axisNames) => key === 'official_identity'
    && claim.axes[key].state === 'eligible' && (project?.official_project_id || project?.registry_identity) ? project : undefined;
  const keys = Object.keys(axisNames) as (keyof typeof axisNames)[];
  const [selected, setSelected] = useState<keyof typeof axisNames>('legal_applicability');
  const [sourceOpen, setSourceOpen] = useState(false);
  const label = (key: keyof typeof axisNames) => key === 'legal_applicability' ? '전문가 검토 필요' : identityRecord(key) ? '기록 연결' : badgeLabels[claim.axes[key].state];
  const tone = (key: keyof typeof axisNames) => key === 'legal_applicability' ? 'sand' : identityRecord(key) ? 'muted' : badgeTone[claim.axes[key].state];
  const assessmentKeys: Partial<Record<keyof typeof axisNames, string>> = {
    catalog: 'catalog', official_identity: 'identity', spatial: 'spatial',
    administrative_edition: 'approval', legal_applicability: 'legal', finance_input: 'finance',
  };
  const assessment = project?.assessment?.[assessmentKeys[selected] ?? ''];
  const axis = claim.axes[selected];
  const selectedRow = selectedEvidenceRow(session.view.source, session.view.mapping.site_id, session.view.mapping.site_version);
  const permitted = !!selectedRow && !evidenceRightsRestricted(selectedRow.usage_rights) &&
    !evidenceRightsRestricted(claim.usage_rights) && !evidenceRightsRestricted(session.view.source.usage_rights);
  const sources = permitted ? axis.source.filter(item => !evidenceRightsRestricted(item.usage_rights)) : [];
  const sourceNames = [...new Set(sources.map(item => item.source_id || item.source_record_id || item.source_version).filter(Boolean))];
  const urls = [...new Set(sources.flatMap(item => {
    if (item.document_access === 'access_denied') return [];
    const url = evidenceUrl(item.source_url);
    return url ? [url] : [];
  }))];
  const open = (key: keyof typeof axisNames) => {
    setSelected(key);
    const heading = document.getElementById('screening-evidence-title');
    heading?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    heading?.focus({ preventScroll: true });
  };
  return <div className="cv-stack-32">
    <div className="cv-legal-pill"><strong>법적 적용 미판정 · 전문가 검토 필요</strong><span>자동 법적 판정 꺼짐 · 법적 상한 미확인</span></div>
    <div className="cv-split-right">
      <section aria-labelledby="screening-status" className="cv-stack">
        <h3 id="screening-status" className="cv-h2">항목별 확인 상태</h3>
        <div className="cv-surface cv-claim-rows claim-overview">{keys.map(key => {
          const item = claim.axes[key];
          const record = identityRecord(key);
          return <div className="cv-claim-row" key={key}>
            <strong>{axisNames[key]}</strong>
            <span><span className={`cv-badge cv-b-${tone(key)}`}>{label(key)}</span></span>
            <details className="cv-claim-details"><summary onClick={() => setSelected(key)}><span className="peak-sr-only">{axisNames[key]} </span>사유·기준일·범위</summary>
              {record ? <p><OfficialProjectRecord project={record} /></p> : <dl className="cv-claim-facts">
                <div><dt>사유</dt><dd>{reasonLabel(item.reason, key)} · {axisQuestions[key].replace(/\.$/, '')}</dd></div>
                <div><dt>기준일</dt><dd>{item.as_of.join(', ') || '미확인'}</dd></div>
                <div><dt>범위</dt><dd>{plainText(item.scope)}</dd></div>
                {key === 'scenario' && claim.analytical_capabilities && <div><dt>현재 계산</dt><dd>
                  {Object.entries(capabilities).filter(([id]) =>
                    claim.analytical_capabilities?.[id as keyof typeof capabilities]).map(([, name]) => name).join(', ') || '산출 항목 없음'}
                </dd></div>}
                <div><dt>다음 할 일</dt><dd>{plainText(item.next_action)}</dd></div>
              </dl>}
              <button type="button" className="cv-link-button" aria-label={`${axisNames[key]} 근거 열람으로 이동`} onClick={() => open(key)}>근거 열람으로 이동</button>
            </details>
          </div>;
        })}</div>
        <button type="button" className="peak-button cv-claim-source-open" onClick={() => setSourceOpen(true)}>자료별로 어디까지 확인했는지 보기</button>
        <CvModal open={sourceOpen} onClose={() => setSourceOpen(false)} title="자료별로 어디까지 확인했는지 보기" wide>
          <p>자동 법적 판정 꺼짐 · 문서에 적힌 수치의 법적 적용 여부는 별도로 확인하세요</p>
          <table className="cv-table cv-claim-source-table"><caption className="peak-sr-only">자료별로 어디까지 확인했는지 보기</caption>
            <thead><tr><th scope="col">항목</th><th scope="col">상태</th><th scope="col">조회일·기준일</th><th scope="col">이 자료로 확인할 수 있는 내용</th><th scope="col">사유</th></tr></thead>
            <tbody>{keys.map(key => <tr key={key}><th scope="row">{axisNames[key]}</th><td>{label(key)}</td><td>{identityRecord(key)?.catalog_date ?? (claim.axes[key].as_of.join(', ') || '미확인')}</td>{identityRecord(key) && project ? <td colSpan={2}><OfficialProjectRecord project={project} /></td> : <><td>{plainText(claim.axes[key].scope)}</td><td>{reasonLabel(claim.axes[key].reason, key)}</td></>}</tr>)}</tbody>
          </table>
          <p className="cv-tech">{claimVersionLabel(claim.version)} · {modeLabel(claim.mode)} · {rightsLabel(claim.usage_rights)}</p>
        </CvModal>
      </section>
      <aside aria-labelledby="screening-next" className="cv-panel cv-next-aside">
        <span className="cv-eyebrow">다음 검토</span>
        <h3 id="screening-next" className="cv-decision-title" style={{ marginTop: -12 }}>먼저 확인할 자료</h3>
        <ol className="cv-numbered" aria-label="추가 실사 자료">
          {keys.filter(key => claim.axes[key].state !== 'eligible').map((key, index) =>
            <li key={key}><b>{index + 1}</b><span><strong>{axisNames[key]}</strong>
              <span>{plainText(claim.axes[key].next_action)}</span></span></li>)}
        </ol>
        <EvidenceReader session={session} entry="screening" />
        <p className="cv-tech">자료가 부족하다는 것은 사업이 부적합하다는 판정이 아닙니다<br />금융 분석은 별도 가정으로 합니다</p>
      </aside>
    </div>
    <section id="screening-evidence" aria-labelledby="screening-evidence-title" className="cv-stack" style={{ gap: 16, paddingTop: 24 }}>
      <h3 id="screening-evidence-title" className="cv-evidence-title" tabIndex={-1}>항목별 근거 열람하기</h3>
      <div className="cv-surface cv-evidence">
        <div role="group" aria-label="확인할 항목" className="cv-evidence-list">{keys.map(key =>
          <button key={key} type="button" className="cv-list-button" aria-pressed={selected === key} onClick={() => setSelected(key)}>{axisNames[key]}<span className={`cv-badge cv-b-${tone(key)}`}>{label(key)}</span></button>)}</div>
        <div className="cv-panel cv-evidence-detail" aria-live="polite">
          <div className="cv-evidence-head"><h4>{axisNames[selected]}</h4><span className={`cv-badge cv-b-${tone(selected)}`}>{label(selected)}</span></div>
          {identityRecord(selected) && project && <p><OfficialProjectRecord project={project} /></p>}
          <div className="cv-evidence-meta">{[['출처', sourceNames.join(', ') || '미확인'], ['기준일', axis.as_of.join(', ') || '미확인'], ['적용 범위', plainText(axis.scope)]].map(([k, v]) =>
            <div key={k}><span className="cv-small">{k}</span><strong>{v}</strong></div>)}</div>
          {assessment && <p>자료 범위 · {({ partial: '일부 자료 조회 실패', record_scope: '기록 범위', reference_records: '참고 기록', catalog_row: '카탈로그 행', linked_records: '연결 기록', unchecked: '미조회', reviewed_project: '검토 사업', candidate_records: '후보 기록', source_scoped_identity: '선택한 목록 행과 기관 사업 기록의 연결' } as Record<string, string>)[assessment.coverage] ?? assessment.coverage}</p>}
          {sources.map((item, index) => <p key={index}>{String(item.source_record_id ?? item.source_id ?? '원천 기록')} · 판본 {String(item.source_version ?? '미확인')} · 기준일 {String(item.reference_date ?? '미확인')}{typeof item.relationship === 'string' && <> · 관계 {({ verified: '검증', supported: '근거 연결', candidate: '후보', ambiguous: '복수 후보', conflicting: '충돌' } as Record<string, string>)[item.relationship] ?? item.relationship}</>}</p>)}
          <div className="cv-evidence-source"><span className="cv-small">원문</span>{urls.length ? urls.map((url, index) => <a key={url} href={url} target="_blank" rel="noopener noreferrer">출처 주소 {index + 1} 열기 (새 탭)</a>) : <p>{permitted ? '연결된 원문 주소 미확인' : '이용 제한으로 원문을 표시할 수 없습니다'}</p>}</div>
          <p className="cv-tech">이 근거는 법적 적용 여부를 판정하지 않습니다<br />사유: {reasonLabel(axis.reason, selected)}</p>
          <p className="cv-tech">다음 할 일 · {plainText(axis.next_action)}</p>
        </div>
      </div>
    </section>
  </div>;
}

export function ClaimBoundary({ session, readerEntry = 'screening' }: { session: Session | null; readerEntry?: 'screening' | 'brief' }) {
  const claim = reviewState.claim(session);
  if (claim && session && readerEntry === 'screening') return <ScreeningClaims session={session} claim={claim} />;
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
