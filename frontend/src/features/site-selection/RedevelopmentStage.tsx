import { useId, useRef } from 'react';
import { displayLabel } from '../../shared/display-label';
import './redevelopment-stage.css';
import { compactStageLabel } from './stage-normalization';

const STAGES = [
  { number: '01', tone: 'muted-blue', label: '추진 준비', description: '후보지 선정이나 정비계획 준비', match: /^(추진준비|후보지([12]차|선정)?|사업지선정|안전진단|정비계획(입안|수립)|사전검토)$/ },
  { number: '02', tone: 'muted-blue', label: '정비예정구역', description: '정비 예정 범위가 기록된 단계', match: /^(정비)?예정구역(지정)?$/ },
  { number: '03', tone: 'blue', label: '구역·지구 지정', description: '정비구역 또는 촉진지구 등의 지정', match: /^(정비구역|구역|지구|촉진구역|재정비촉진지구)(지정)?$|^정비계획수립및정비구역지정$/ },
  { number: '04', tone: 'teal', label: '추진위·조합설립', description: '추진위원회 구성·승인 또는 조합설립', match: /^(추진위(원회)?(구성|승인)?(\(구역미지정\))?|조합설립(인가)?)$/ },
  { number: '05', tone: 'teal', label: '시공자 선정', description: '사업의 시공자가 선정된 단계', match: /^시공[자사]선정(완료)?$/ },
  { number: '06', tone: 'green', label: '사업시행인가', description: '사업시행계획 인가에 해당하는 원천 단계', match: /^사업시행(계획)?인가$|^사업시행$/ },
  { number: '07', tone: 'green', label: '관리처분인가', description: '관리처분계획 인가에 해당하는 원천 단계', match: /^관리처분(계획인가|인가)?$/ },
  { number: '08', tone: 'amber', label: '이주·철거', description: '이주 또는 철거가 관측된 단계', match: /^(이주|철거|이주[·및/]+철거)(중|완료)?$/ },
  { number: '09', tone: 'amber', label: '착공', description: '착공 또는 공사가 진행되는 단계', match: /^(착공|공사중|시공중)$/ },
] as const;

export function observedStage(raw: string) {
  // Exact labels avoid treating compound, conflicting or exceptional procedures as one milestone.
  return STAGES.find(stage => stage.match.test(compactStageLabel(raw)));
}

type Stage = (typeof STAGES)[number];

export function StageBadge({ stage }: { stage: Stage }) {
  return <span className="atlas-stage-badge" data-tone={stage.tone} aria-hidden="true">{stage.number}</span>;
}

export function StagePosition({ raw, stage }: { raw: string; stage?: Stage }) {
  const label = displayLabel(raw);
  if (!label) return null;
  return <span className="atlas-stage-position" data-tone={stage?.tone}>
    {stage && <span className="atlas-stage-segments" aria-hidden="true">
      {STAGES.map(position => <i key={position.number} data-position={
        position === stage ? 'current' : position.number < stage.number ? 'before' : 'after'
      } />)}
    </span>}
    <span>{label}</span>
  </span>;
}

export function StageStepper({ raw }: { raw: string | null }) {
  const label = displayLabel(raw);
  const current = label && raw ? observedStage(raw) : undefined;
  return <div className="redevelopment-stage-stepper">
    <div className="redevelopment-stage-heading"><strong>사업 추진 단계</strong><StageHelp /></div>
    {current && <ol className="redevelopment-stage-track" aria-label="정비사업 기준 단계" data-tone={current.tone}>
      {STAGES.map(stage => <li key={stage.number}
        title={stage === current ? label : undefined}
        data-position={stage === current ? 'current' : stage.number < current.number ? 'before' : 'after'}
        aria-current={stage === current ? 'step' : undefined}>
        {stage === current ? <StageBadge stage={stage} /> : <span className="redevelopment-stage-number">{stage.number}</span>}
        <span className="redevelopment-stage-line" aria-hidden="true" />
        <span>{stage.label}</span>
      </li>)}
    </ol>}
    {!current && <p>현재 단계 <strong>{label ?? '미확인'}</strong></p>}
  </div>;
}

export function StageHelp() {
  const id = useId();
  const panel = useRef<HTMLDivElement>(null);
  function show(button: HTMLButtonElement) {
    const popup = panel.current;
    if (!popup || popup.matches(':popover-open')) return;
    const anchor = button.getBoundingClientRect();
    popup.style.top = `${anchor.bottom + 6}px`;
    popup.style.left = `${Math.max(8, Math.min(anchor.left, window.innerWidth - 352))}px`;
    popup.showPopover();
  }
  function hide() {
    if (panel.current?.matches(':popover-open')) panel.current.hidePopover();
  }
  return <>
    <button type="button" className="atlas-stage-help" aria-label="정비사업 추진 단계 안내" aria-describedby={id}
      onMouseEnter={event => show(event.currentTarget)} onMouseLeave={event => {
        if (document.activeElement !== event.currentTarget) hide();
      }} onFocus={event => show(event.currentTarget)} onBlur={hide}
      onClick={event => show(event.currentTarget)}
      onKeyDown={event => { if (event.key === 'Escape') hide(); }}>ⓘ</button>
    <div id={id} ref={panel} popover="manual" className="atlas-stage-popover" role="tooltip">
      <strong>정비사업 추진 단계 안내</strong>
      <ol>{STAGES.map(stage => <li key={stage.number}>
        <span className="atlas-stage-badge" data-tone={stage.tone}>{stage.number}</span>
        <span><b>{stage.label}</b> <span>{stage.description}</span></span>
      </li>)}</ol>
      <p>재개발·재건축 등 사업 유형과 절차에 따라 순서가 달라질 수 있습니다. 표시는 관측된 위치이며 앞 단계의 완료를 뜻하지 않습니다. 준공·해산 등은 원천 단계명으로 표시합니다.</p>
    </div>
  </>;
}
