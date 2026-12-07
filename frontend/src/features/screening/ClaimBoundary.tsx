import { useState } from 'react';
import type { ProjectReview, Session } from '../../contracts';
import { reviewState } from '../../state';
import { claimGuidance, evidenceProblem } from '../site-selection/candidate-copy';
import { CvModal } from '../../shared/ui/CvModal';
import { EvidenceReader } from '../evidence/EvidenceReader';
import { evidenceRightsRestricted, evidenceSourceIssue, evidenceUrl, sessionEvidence } from '../evidence/evidence-reader';
import { StatusBadge } from '../../shared/ui/StatusBadge';
import {
  claimVersionLabel, modeLabel, plainText, ratioEvalStatusLabels, ratioMetricLabels,
  reasonLabel, regulatoryReasonLabel, rightsLabel, spatialEvalStatusLabels, spatialLayerLabels,
} from './evidence-copy';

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
  const url = !project.identity_conflict && evidenceUrl(project.identity_url ?? project.registry_identity?.source_url);
  return <>{url ? <a href={url} target="_blank" rel="noopener noreferrer">공식 사업 번호 {official}</a>
    : project.identity_conflict ? '공식 사업 식별 자료 충돌' : <>공식 사업 번호 {official ?? '미확인'}</>} · 카탈로그 기준일 {project.catalog_date ?? '미제공'}</>;
}

/** 출처 레코드·URL·기준일·공식 사업 기록은 Reader와 같은 게이트(원천 상태·stale·결속·이용권)를 통과할 때만 연다.
 * 상태 사유 라벨·다음 할 일·배지는 게이트와 무관하게 남긴다. */
export function evidenceGate(session: Session) {
  const bound = sessionEvidence(session);
  const { view } = session;
  return bound.state === 'available' ? { permitted: true, notice: null } as const
    : { permitted: false, notice: evidenceProblem(bound.reason, evidenceSourceIssue(view.source_state, view.source.freshness, view.freshness)) } as const;
}
const hiddenDate = '표시 제한';

const badgeLabels = { eligible: '근거 확인', limited: '범위 제한', blocked: '미산정', unknown: '미확인', not_tested: '미확인' } as const;
const statusTone = { eligible: 'recorded', limited: 'limited', blocked: 'neutral', unknown: 'neutral', not_tested: 'neutral' } as const;

function ScreeningClaims({ session, claim }: { session: Session; claim: NonNullable<ReturnType<typeof reviewState.claim>> }) {
  const project = session.view.source.project_review;
  const { permitted, notice } = evidenceGate(session);
  const identityRecord = (key: keyof typeof axisNames) => permitted && key === 'official_identity'
    && claim.axes[key].state === 'eligible' && (project?.official_project_id || project?.registry_identity) ? project : undefined;
  const asOf = (key: keyof typeof axisNames) => permitted ? claim.axes[key].as_of.join(', ') || '미확인' : hiddenDate;
  const keys = Object.keys(axisNames) as (keyof typeof axisNames)[];
  const [selected, setSelected] = useState<keyof typeof axisNames>('legal_applicability');
  const [sourceOpen, setSourceOpen] = useState(false);
  const regulatory = reviewState.regulatoryEvaluations(session);
  const spatialSummary = (() => {
    if (!regulatory) return null;
    if (!permitted) return { label: '표시 제한', tone: 'neutral' as const };
    if (regulatory.state === 'binding_conflict') return { label: '결속 충돌', tone: 'review' as const };
    const layers = Object.values(regulatory.evaluations.spatial);
    const states = new Set(layers.map(item => item.status));
    if (states.has('binding_conflict')) return { label: '결속 충돌', tone: 'review' as const };
    if (states.size === 1 && states.has('source_failure')) return { label: '원천 실패', tone: 'review' as const };
    if (states.has('confirmed_observation') && !states.has('partial_coverage') && !states.has('source_failure')) {
      return { label: '범위 내 관측', tone: 'recorded' as const };
    }
    if (states.has('partial_coverage') || states.has('confirmed_observation') ||
        states.has('verified_absence') || states.has('source_failure')) {
      return { label: '근거별 평가', tone: 'limited' as const };
    }
    return { label: '근거 누락', tone: 'neutral' as const };
  })();
  const ratioSummary = (() => {
    if (!regulatory) return null;
    if (!permitted) return { label: '표시 제한', tone: 'neutral' as const };
    if (regulatory.state === 'binding_conflict') return { label: '결속 충돌', tone: 'review' as const };
    const ratios = Object.values(regulatory.evaluations.ratios);
    if (ratios.some(item => item.status === 'binding_conflict')) return { label: '결속 충돌', tone: 'review' as const };
    if (ratios.some(item => item.status === 'evidence_conflict')) return { label: '고시 판본 충돌', tone: 'review' as const };
    if (ratios.some(item => item.status === 'source_failure')) return { label: '원천 실패', tone: 'review' as const };
    if (ratios.some(item => item.status === 'observed')) return { label: '고시 관측', tone: 'recorded' as const };
    return null;
  })();
  const label = (key: keyof typeof axisNames) => key === 'legal_applicability' ? '전문가 검토 필요'
    : key === 'spatial' && spatialSummary ? spatialSummary.label
    : key === 'administrative_edition' && ratioSummary ? ratioSummary.label
    : identityRecord(key) ? '기록 연결' : badgeLabels[claim.axes[key].state];
  const tone = (key: keyof typeof axisNames) => key === 'legal_applicability' ? 'review'
    : key === 'spatial' && spatialSummary ? spatialSummary.tone
    : key === 'administrative_edition' && ratioSummary ? ratioSummary.tone
    : identityRecord(key) ? 'recorded' : statusTone[claim.axes[key].state];
  const assessmentKeys: Partial<Record<keyof typeof axisNames, string>> = {
    catalog: 'catalog', official_identity: 'identity', spatial: 'spatial',
    administrative_edition: 'approval', legal_applicability: 'legal', finance_input: 'finance',
  };
  const assessment = project?.assessment?.[assessmentKeys[selected] ?? ''];
  const axis = claim.axes[selected];
  const sources = permitted ? axis.source.filter(item => !evidenceRightsRestricted(item.usage_rights)) : [];
  const sourceNames = [...new Set(sources.map(item => item.source_id || item.source_record_id || item.source_version).filter(Boolean))];
  const urls = [...new Set(sources.flatMap(item => {
    if (item.document_access === 'access_denied') return [];
    const url = evidenceUrl(item.source_url);
    return url ? [url] : [];
  }))];
  const record = identityRecord(selected);
  const reason = reasonLabel(axis.reason, selected);
  const nextAction = plainText(axis.next_action);
  const scope = plainText(axis.scope);

  return <section className="cv-screening-claims" aria-labelledby="screening-status">
    <div className="cv-screening-claims-head">
      <h3 id="screening-status">항목별 확인 현황</h3>
      <button type="button" className="peak-button" onClick={() => setSourceOpen(true)}>자료별 확인 현황</button>
    </div>
    <CvModal open={sourceOpen} onClose={() => setSourceOpen(false)} title="자료별 확인 현황" wide>
          <p>자동 법적 판정 꺼짐 · 문서에 적힌 수치의 법적 적용 여부는 별도로 확인하세요</p>
          <table className="cv-table cv-claim-source-table"><caption className="peak-sr-only">자료별 확인 현황</caption>
            <thead><tr><th scope="col">항목</th><th scope="col">상태</th><th scope="col">조회일·기준일</th><th scope="col">이 자료로 확인할 수 있는 내용</th><th scope="col">사유</th></tr></thead>
            <tbody>{keys.map(key => <tr key={key}><th scope="row">{axisNames[key]}</th><td>{label(key)}</td><td>{identityRecord(key)?.catalog_date ?? asOf(key)}</td>{identityRecord(key) && project ? <td colSpan={2}><OfficialProjectRecord project={project} /></td> : <><td>{plainText(claim.axes[key].scope)}</td><td>{reasonLabel(claim.axes[key].reason, key)}</td></>}</tr>)}</tbody>
          </table>
          <p className="cv-tech">{claimVersionLabel(claim.version)} · {modeLabel(claim.mode)} · {rightsLabel(claim.usage_rights)}</p>
    </CvModal>
    <div className="cv-screening-claims-grid">
      <div className="cv-surface cv-screening-axes" role="group" aria-label="확인할 항목">
        {keys.map(key => <button type="button" key={key} aria-pressed={selected === key}
          aria-controls="screening-evidence" onClick={() => setSelected(key)}>
          <strong>{axisNames[key]}</strong>
          <span className="cv-axis-status" data-tone={tone(key)}>{label(key)}</span>
        </button>)}
      </div>
      <section id="screening-evidence" className="cv-surface cv-screening-evidence" aria-labelledby="screening-evidence-title" aria-live="polite">
        <div className="cv-screening-evidence-head">
          <h4 id="screening-evidence-title">{axisNames[selected]}</h4>
          <strong className="cv-axis-status" data-tone={tone(selected)}>{label(selected)}</strong>
        </div>
        <div>
          <h5>현재 확인 내용</h5>
          <p>{selected === 'legal_applicability' ? '법적 적용 미판정'
            : record ? '공식 사업지 기록이 연결되어 있습니다.' : reason}</p>
          {selected === 'legal_applicability' && reason !== label(selected) && <p>사유 · {reason}</p>}
          {permitted && regulatory && selected === 'spatial' && (
            regulatory.state === 'binding_conflict'
              ? <p role="status">규제 근거 결속 충돌 · {regulatoryReasonLabel(regulatory.reason)}</p>
              : <ul>{(['LT_C_UQ111', 'LT_C_UQ121', 'LT_C_UQ123', 'LT_C_UPISUQ161'] as const).map(layerKey =>
                  <li key={layerKey}>{spatialLayerLabels[layerKey]} · {spatialEvalStatusLabels[regulatory.evaluations.spatial[layerKey].status]}</li>)}</ul>
          )}
          {permitted && regulatory && selected === 'administrative_edition' && (
            regulatory.state === 'binding_conflict'
              ? <p role="status">규제 근거 결속 충돌 · {regulatoryReasonLabel(regulatory.reason)}</p>
              : <ul>{(['BCR', 'FAR'] as const).map(metric =>
                  <li key={metric}>{ratioMetricLabels[metric]} · {ratioEvalStatusLabels[regulatory.evaluations.ratios[metric].status]}</li>)}</ul>
          )}
        </div>
        <dl className="cv-screening-evidence-meta">
          <div><dt>자료 출처</dt><dd>{record ? '공식 사업지 기록' : sourceNames.join(', ') || '미확인'}</dd></div>
          <div><dt>기준일</dt><dd>{record?.catalog_date ?? asOf(selected)}</dd></div>
        </dl>
        <div>
          <h5>적용 범위 및 한계</h5>
          <p>{scope}</p>
          {selected === 'legal_applicability' && !scope.includes('자동 법적 판정 꺼짐') &&
            <p>자동 법적 판정 꺼짐</p>}
          {selected === 'legal_applicability' && !/법적 상한 (미확인|없음)/.test(scope) && <p>법적 상한 미확인</p>}
        </div>
        <div className="cv-panel cv-screening-evidence-next">
          <h5>추가 확인할 사항</h5>
          <p>{axisQuestions[selected]}</p>
          {nextAction !== axisQuestions[selected] && <p>{nextAction}</p>}
        </div>
        {(assessment || sources.length > 0) && <div>
          <h5>자료 범위 및 출처</h5>
          {assessment && <p>자료 범위 · {({ partial: '일부 자료 조회 실패', record_scope: '기록 범위', reference_records: '참고 기록', catalog_row: '카탈로그 행', linked_records: '연결 기록', unchecked: '미조회', reviewed_project: '검토 사업', candidate_records: '후보 기록', source_scoped_identity: '선택한 목록 행과 기관 사업 기록의 연결' } as Record<string, string>)[assessment.coverage] ?? assessment.coverage}</p>}
          {sources.map((item, index) => <p key={index}>{String(item.source_record_id ?? item.source_id ?? '원천 기록')} · 판본 {String(item.source_version ?? '미확인')} · 기준일 {String(item.reference_date ?? '미확인')}{typeof item.relationship === 'string' && <> · 관계 {({ verified: '검증', supported: '근거 연결', candidate: '후보', ambiguous: '복수 후보', conflicting: '충돌' } as Record<string, string>)[item.relationship] ?? item.relationship}</>}</p>)}
        </div>}
        <div>
          <h5>원문 자료</h5>
          {record ? <p><OfficialProjectRecord project={record} /></p>
            : urls.length ? <ul>{urls.map((url, index) => <li key={url}>
              <a href={url} target="_blank" rel="noopener noreferrer">출처 주소 {index + 1} 열기 (새 탭)</a>
            </li>)}</ul>
            : <p>{notice ?? '연결된 원문 주소 미확인'}</p>}
        </div>
      </section>
    </div>
  </section>;
}

export function ClaimBoundary({ session, readerEntry = 'screening' }: { session: Session | null; readerEntry?: 'screening' | 'brief' }) {
  const claim = reviewState.claim(session);
  const permitted = !!session && evidenceGate(session).permitted;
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
    <table className="cv-brief-claim-table"><caption className="peak-sr-only">항목별 확인 상태</caption>
      <thead><tr><th scope="col">확인 항목</th><th scope="col">현재 상태 및 사유</th></tr></thead>
      <tbody>{(Object.keys(axisNames) as (keyof typeof axisNames)[]).map(key => {
        const project = session?.view.source.project_review;
        const axis = claim.axes[key];
        if (key === 'official_identity' && project && permitted && axis.state === 'eligible') return <tr key={key}><th scope="row">{axisNames[key]}</th><td><OfficialProjectRecord project={project} /></td></tr>;
        const guidance = readerEntry === 'screening' ? claimGuidance(key, axis.state, axis.reason) : null;
        return <tr key={key}><th scope="row">{axisNames[key]}</th><td><details className="cv-brief-axis">
          <summary><span><StatusBadge label={key === 'legal_applicability' ? '전문가 검토 필요' : badgeLabels[axis.state]} /><small>{reasonLabel(axis.reason, key)}</small></span></summary>
          <div className="cv-brief-axis-detail">
            {guidance && <p>{guidance}</p>}<p>{axisQuestions[key]}</p><dl>
              <div><dt>자료 기준일</dt><dd>{permitted ? axis.as_of.join(', ') || '미확인' : hiddenDate}</dd></div>
              <div><dt>범위</dt><dd>{plainText(axis.scope)}</dd></div>
              <div><dt>다음 할 일</dt><dd>{plainText(axis.next_action)}</dd></div>
            </dl>
          </div>
        </details></td></tr>;
      })}</tbody>
    </table>
    <details className="d4-technical"><summary>자료별로 어디까지 확인했는지 보기</summary><p>{claimVersionLabel(claim.version)} · {modeLabel(claim.mode)} · {rightsLabel(claim.usage_rights)}</p></details>
  </div>;
}
