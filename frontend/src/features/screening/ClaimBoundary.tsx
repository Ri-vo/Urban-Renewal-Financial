import { useState } from 'react';
import type { ProjectReview, Session } from '../../contracts';
import { reviewState } from '../../state';
import { claimGuidance } from '../site-selection/candidate-copy';
import { EvidenceReader } from '../evidence/EvidenceReader';
import { StatusBadge } from '../../shared/ui/StatusBadge';
import { CvModal } from '../../shared/ui/CvModal';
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

// 합성(mock) 자료일 때 근거 열람에 보여줄 예시 값 · 캔버스 시안과 같은 문구
// TODO(API): 실제 원천(recorded·live)이면 이 표 대신 claim 값이 그대로 표시된다.
const exampleEvidence: Record<keyof typeof axisNames, { src: string; date: string; ver: string; scope: string; why: string }> = {
  catalog: { src: '합성 후보 목록', date: '미확인', ver: '합성 자료 v1', scope: '후보 1건', why: '목록 범위가 일부 지역으로 제한됨' },
  official_identity: { src: '미연결', date: '미확인', ver: '없음', scope: '미확인', why: '공식 사업 식별자와 연결되지 않음' },
  spatial: { src: '미연결', date: '미확인', ver: '없음', scope: '미확인', why: '법정 대지·필지 경계 미확인' },
  administrative_edition: { src: '미연결', date: '미확인', ver: '없음', scope: '미확인', why: '유효 인가·변경 고시를 찾지 못함' },
  legal_applicability: { src: '자동 판정 꺼짐', date: '해당 없음', ver: '해당 없음', scope: '판정하지 않음', why: '조례·예외 조건은 전문가 독립 검토 대상' },
  finance_input: { src: '사용자 가정', date: '입력 시점', ver: '가정', scope: '금융 계산에 사용하는 가정', why: '검토를 위해 입력한 가정' },
  scenario: { src: '없음', date: '해당 없음', ver: '없음', scope: '없음', why: '계산 실행 전' },
};

function OfficialProjectRecord({ project }: { project: ProjectReview }) {
  return <><a href={project.identity_url}>공식 사업 번호 {project.official_project_id}</a> · 카탈로그 기준일 {project.catalog_date}</>;
}

const badgeLabels = { eligible: '근거 확인', limited: '범위 제한', blocked: '미산정', unknown: '미확인', not_tested: '미확인' } as const;
const badgeTone = { eligible: 'muted', limited: 'neutral', blocked: 'muted', unknown: 'neutral', not_tested: 'neutral' } as const;

/** 확인 항목 점검 · 캔버스 v0.4 배치(상태 표 | 다음 검토, 항목별 근거 열람). */
function ScreeningClaims({ session, claim }: { session: Session; claim: NonNullable<ReturnType<typeof reviewState.claim>> }) {
  const project = session.view.source.project_review;
  const identityRecord = (selectedKey: keyof typeof axisNames) => selectedKey === 'official_identity' ? project : undefined;
  const keys = Object.keys(axisNames) as (keyof typeof axisNames)[];
  const [selected, setSelected] = useState<keyof typeof axisNames>('legal_applicability');
  const [sourceOpen, setSourceOpen] = useState(false);
  const label = (key: keyof typeof axisNames) => key === 'legal_applicability' ? '전문가 검토 필요' : identityRecord(key) ? '기록 연결' : badgeLabels[claim.axes[key].state];
  const tone = (key: keyof typeof axisNames) => key === 'legal_applicability' ? 'sand' : identityRecord(key) ? 'muted' : badgeTone[claim.axes[key].state];
  const axis = claim.axes[selected];
  const example = claim.mode === 'mock' ? exampleEvidence[selected] : null;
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
          const guidance = !record && claimGuidance(key, item.state, item.reason);
          return <div className="cv-claim-row" key={key}>
            <strong>{axisNames[key]}</strong>
            <span><span className={`cv-badge cv-b-${tone(key)}`}>{label(key)}</span></span>
            <details className="cv-claim-details"><summary onClick={() => setSelected(key)}><span className="peak-sr-only">{axisNames[key]} </span>사유·기준일·범위</summary>
              {record ? <p><OfficialProjectRecord project={record} /></p> : <dl className="cv-claim-facts">
                <div><dt>사유</dt><dd>{reasonLabel(item.reason, key)} · {axisQuestions[key].replace(/\.$/, '')}</dd></div>
                <div><dt>기준일</dt><dd>{item.as_of.join(', ') || '미확인'}</dd></div>
                <div><dt>범위</dt><dd>{plainText(item.scope)}</dd></div>
                <div><dt>다음 할 일</dt><dd>{plainText(item.next_action)}</dd></div>
              </dl>}
              <button type="button" className="cv-link-button" aria-label={`${axisNames[key]} 근거 열람으로 이동`} onClick={() => open(key)}>근거 열람으로 이동</button>
            </details>
            {guidance && <p className="cv-claim-guidance">{guidance}</p>}
          </div>;
        })}</div>
        <button type="button" className="peak-button cv-claim-source-open" onClick={() => setSourceOpen(true)}>자료별로 어디까지 확인했는지 보기</button>
        <CvModal open={sourceOpen} onClose={() => setSourceOpen(false)} title="자료별로 어디까지 확인했는지 보기" wide>
          <p>자동 법적 판정 꺼짐 · 문서에 적힌 수치의 법적 적용 여부는 별도로 확인하세요</p>
          <table className="cv-table cv-claim-source-table"><caption className="peak-sr-only">자료별로 어디까지 확인했는지 보기</caption>
            <thead><tr><th scope="col">항목</th><th scope="col">상태</th><th scope="col">조회일·기준일</th><th scope="col">이 자료로 확인할 수 있는 내용</th><th scope="col">사유</th></tr></thead>
            <tbody>{keys.map(key => <tr key={key}><th scope="row">{axisNames[key]}</th><td>{label(key)}</td><td>{identityRecord(key)?.catalog_date ?? (claim.axes[key].as_of.join(', ') || '미확인')}</td>{key === 'official_identity' && project ? <td colSpan={2}><OfficialProjectRecord project={project} /></td> : <><td>{plainText(claim.axes[key].scope)}</td><td>{reasonLabel(claim.axes[key].reason, key)}</td></>}</tr>)}</tbody>
          </table>
          <p className="cv-tech">{claimVersionLabel(claim.version)} · {modeLabel(claim.mode)} · {rightsLabel(claim.usage_rights)}</p>
        </CvModal>
      </section>
      <aside aria-labelledby="screening-next" className="cv-panel cv-next-aside">
        <span className="cv-eyebrow">다음 검토</span>
        <h3 id="screening-next" className="cv-decision-title" style={{ marginTop: -12 }}>먼저 확인할 자료</h3>
        <ol className="cv-numbered" aria-label="추가 실사 자료">
          <li><b>1</b><span><strong>사업지와 대지 범위</strong><span>공식 사업 식별·법정 대지·필지 연결 근거</span></span></li>
          <li><b>2</b><span><strong>현재 적용할 판본</strong><span>유효 인가·변경 고시·효력일과 변경 계보</span></span></li>
          <li><b>3</b><span><strong>법적 적용 근거</strong><span>적용 조례·예외 조건과 전문가의 독립 검토</span></span></li>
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
          {selected === 'official_identity' && project ? <p><OfficialProjectRecord project={project} /></p> : <>
          <div className="cv-evidence-meta">{[['출처', example?.src ?? `${modeLabel(claim.mode)} · ${rightsLabel(claim.usage_rights)}`], ['기준일', axis.as_of.join(', ') || example?.date || '미확인'], ['판본', example?.ver ?? claimVersionLabel(claim.version)], ['적용 범위', example?.scope ?? plainText(axis.scope)]].map(([k, v]) =>
            <div key={k}><span className="cv-small">{k}</span><strong>{v}</strong></div>)}</div>
          <div className="cv-evidence-source"><span className="cv-small">원문</span><p>{example ? <>원문이 제공되지 않은 합성 자료입니다<br />실제 화면에서는 고시·인가 문서의 해당 조항을 그대로 보여주고, 판본이 바뀐 경우 변경 계보를 함께 표시합니다</> : `원문 미제공 · ${reasonLabel(axis.reason, selected)}`}</p></div>
          <p className="cv-tech">이 근거는 법적 적용 여부를 판정하지 않습니다<br />사유: {example?.why ?? axisQuestions[selected]}</p>
          {!example && <p className="cv-tech">다음 할 일 · {plainText(axis.next_action)}</p>}
          </>}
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
