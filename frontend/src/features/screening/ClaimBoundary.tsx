import { useId, useRef, useState } from 'react';
import type { Session } from '../../contracts';
import { WondaeNoticeReference } from '../../legal-history-view';
import { reviewState } from '../../state';
import { claimGuidance } from '../site-selection/candidate-copy';
import { EvidenceReader } from '../evidence/EvidenceReader';
import { StatusBadge } from '../../shared/ui/StatusBadge';
import { Screening165 } from '../peak-165/Screening165';

const axisNames = {
  catalog: '후보 목록',
  official_identity: '공식 사업 식별',
  spatial: '공간 범위',
  administrative_edition: '적용 인가판본',
  legal_applicability: '법적 적용성',
  finance_input: '금융 입력',
  scenario: '가정 시나리오',
} as const;

type AxisKey = keyof typeof axisNames;

const keys = Object.keys(axisNames) as AxisKey[];
const statusNames = { eligible: '근거 확인', limited: '범위 제한', blocked: '미산정', unknown: '미확인', not_tested: '미확인' } as const;

export function ClaimBoundary({ session, readerEntry = 'screening' }: { session: Session | null; readerEntry?: 'screening' | 'brief' }) {
  const [selected, setSelected] = useState<AxisKey>('legal_applicability');
  const evidenceTitle = useId();
  const evidenceHeading = useRef<HTMLHeadingElement>(null);
  const claim = reviewState.claim(session);
  const screening = readerEntry === 'screening';
  if (!claim) return <p className="bad">{screening ? '연결된 사업지 근거가 없습니다. 후보 자료를 선택해 주세요. 법적 적용 여부 미확인.' : '사업지 근거 미연결 · 공식 관계와 법적 적격 미판정'}</p>;

  const status = (key: AxisKey) => key === 'legal_applicability' ? '전문가 검토 필요' : statusNames[claim.axes[key].state];
  const current = claim.axes[selected];
  const sourceIds = current.source.flatMap(source => typeof source.source_id === 'string' ? [source.source_id] : []);

  function openEvidence(key: AxisKey) {
    setSelected(key);
    evidenceHeading.current?.focus({ preventScroll: true });
    evidenceHeading.current?.scrollIntoView({ block: 'start' });
  }

  if (screening) return <Screening165
    axes={keys.map(key => ({
      key, label: axisNames[key], status: status(key),
      source: claim.axes[key].source.flatMap(item => typeof item.source_id === 'string' ? [item.source_id] : []).join(', ') || '미확인',
      asOf: claim.axes[key].as_of.join(', ') || '미확인',
      scope: claim.axes[key].scope,
      reason: claim.axes[key].reason,
      nextAction: claim.axes[key].next_action,
      guidance: claimGuidance(key, claim.axes[key].state, claim.axes[key].reason) ?? '',
    }))}
    selected={selected}
    onSelect={key => { if (keys.includes(key as AxisKey)) openEvidence(key as AxisKey); }}
    detailHeadingRef={evidenceHeading}
    additional={<>{session && <EvidenceReader session={session} entry={readerEntry} />}<WondaeNoticeReference /></>}
    technical={<><p>Claim {claim.version} · {claim.mode} · 사용권 {claim.usage_rights}</p>
      <pre>{JSON.stringify(claim, null, 2)}</pre></>}
  />;
  return <section className={screening ? 'peak-screening' : 'd4-judgment'}>
    <div className="claim-warning">
      <strong>법적 적용 미판정 · 전문가 검토 필요</strong>
      <span>Rule OFF · 자동 법적 판정 꺼짐 · 법적 상한 미확인</span>
    </div>
    <div className={screening ? 'peak-screening-grid' : 'peak-stack'}>
      <div>
        <h3>항목별 확인 상태</h3>
        <dl className="claim-overview">
          {keys.map(key => <div key={key}>
            <dt>{axisNames[key]}</dt>
            <dd>
              <StatusBadge label={status(key)} />
              {screening
                ? <button className="peak-evidence-link" type="button" onClick={() => openEvidence(key)} aria-label={axisNames[key] + ' 사유·기준일·범위'}>사유·기준일·범위</button>
                : <details><summary>{axisNames[key]} 사유·기준일·범위</summary>
                  <p>자료 기준일 · {claim.axes[key].as_of.join(', ') || '미확인'}</p>
                  <p>{claim.axes[key].reason} · {claim.axes[key].scope}</p>
                  <p>{claim.axes[key].next_action}</p>
                </details>}
            </dd>
          </div>)}
        </dl>
        <details className="d4-technical"><summary>주장별 출처·조회일·범위 원문</summary><p>Claim {claim.version} · {claim.mode} · 사용권 {claim.usage_rights}</p><pre>{JSON.stringify(claim, null, 2)}</pre></details>
      </div>
      <aside className="peak-inset peak-next-evidence">
        <h3>먼저 확인할 자료</h3>
        <ol className="d4-due-diligence" aria-label="추가 실사 자료">
          <li><strong>사업지와 대지 범위</strong><span>공식 사업 식별·법정 대지·필지 연결 근거</span></li>
          <li><strong>현재 적용할 판본</strong><span>유효 인가·변경 고시·효력일과 변경 계보</span></li>
          <li><strong>법적 적용 근거</strong><span>적용 조례·예외 조건과 전문가의 독립 검토</span></li>
        </ol>
        {session && <EvidenceReader session={session} entry={readerEntry} />}
        {screening && <WondaeNoticeReference />}
        <p className="d4-action-note">금융 분석은 별도 가정으로 합니다</p>
      </aside>
    </div>
    {screening && <section className="peak-inline-evidence" aria-labelledby={evidenceTitle}>
      <h2 id={evidenceTitle} tabIndex={-1} ref={evidenceHeading}>항목별 근거 열람하기</h2>
      <div className="card peak-evidence-grid">
        <div className="peak-evidence-options" role="group" aria-label="확인할 항목">
          {keys.map(key => <button key={key} type="button" aria-pressed={key === selected} onClick={() => setSelected(key)}>
            {axisNames[key]} <StatusBadge label={status(key)} />
          </button>)}
        </div>
        <div className="peak-inset">
          <div className="peak-section-head"><h3>{axisNames[selected]}</h3><StatusBadge label={status(selected)} /></div>
          <dl className="peak-evidence-facts">
            <div><dt>출처</dt><dd>{sourceIds.join(', ') || '미확인'}</dd></div>
            <div><dt>기준일</dt><dd>{current.as_of.join(', ') || '미확인'}</dd></div>
            <div><dt>적용 범위</dt><dd>{current.scope}</dd></div>
          </dl>
          <div className="peak-evidence-reason"><strong>확인 상태와 사유</strong><p>{claimGuidance(selected, current.state, current.reason)}</p><p>{current.reason}</p></div>
          <p className="muted">{current.next_action}</p>
        </div>
      </div>
    </section>}
  </section>;
}
