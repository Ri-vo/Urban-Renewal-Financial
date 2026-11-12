import {useId, useRef, useState, type ReactNode} from 'react';
import {axisLabels, describeClaim, formatQuantity, mayShowNumber, type Claim} from './model';

const icon: Record<string, string> = {
  '원천 장애':'!', '정상 조회 · 결과 0건':'0', '미지원':'×', '미산정':'—',
  '이전 판본':'↺', '법적 Rule OFF':'∅', '전문가 검토 필요':'?',
  '이용권 미확인':'?', '이용 제한':'×', '근거 확인':'·', '범위 제한':'△', '미확인':'?'
};

function tone(label: string): string {
  if (['원천 장애','이용 제한'].includes(label)) return 'error';
  if (['미산정','이전 판본','법적 Rule OFF','전문가 검토 필요','미지원'].includes(label)) return 'warning';
  if (['미확인','이용권 미확인'].includes(label)) return 'unknown';
  return 'neutral'; // 근거 확인은 법적 PASS가 아니므로 녹색 성공 토큰을 쓰지 않는다.
}

export function StatusBadge({label}: {label:string}) {
  return <span className={`d13-badge d13-badge--${tone(label)}`}><span aria-hidden="true" className="d13-badge__icon">{icon[label] ?? '·'}</span>{label}</span>;
}

export function StatusStrip({claim}: {claim:Claim}) {
  return <div className="d13-status-strip" aria-label={`${axisLabels[claim.axis]} 상태`}>
    {describeClaim(claim).map(label=><StatusBadge key={label} label={label}/>)}
    <span className="d13-origin">{claim.origin === 'observed' ? '관측' : claim.origin === 'derived' ? '유도' : claim.origin === 'assumed' ? '가정' : '출처 유형 미확인'}</span>
  </div>;
}

export function EvidenceDetails({claim}: {claim:Claim}) {
  return <dl className="d13-evidence">
    <div><dt>출처</dt><dd>{claim.sourceUrl ? <a href={claim.sourceUrl} target="_blank" rel="noopener noreferrer">{claim.source} ↗</a> : claim.source}</dd></div>
    <div><dt>자료 기준일</dt><dd>{claim.asOf ?? '미확인'}</dd></div>
    <div><dt>수집일</dt><dd>{claim.collectedAt ?? '미확인'}</dd></div>
    <div><dt>적용 범위</dt><dd>{claim.coverage}</dd></div>
    <div><dt>판본</dt><dd>{claim.edition ?? '미확인'}</dd></div>
    <div><dt>이용권</dt><dd>{claim.rights === 'permitted' ? '해당 용도 확인' : claim.rights === 'restricted' ? '제한' : '미확인 · 지도 표시 보류'}</dd></div>
  </dl>;
}

export function ClaimCard({claim, compact=false}: {claim:Claim;compact?:boolean}) {
  const titleId=useId();
  return <article className={`d13-claim ${compact?'d13-claim--compact':''}`} aria-labelledby={titleId}>
    <header className="d13-claim__head"><div><span className="d13-claim__eyebrow">CLAIM / {claim.axis.toUpperCase()}</span><h3 id={titleId}>{axisLabels[claim.axis]}</h3></div><StatusStrip claim={claim}/></header>
    <div className="d13-claim__body">
      {claim.quantity && <div className="d13-quantity"><span>표시 값</span><strong>{mayShowNumber(claim)?formatQuantity(claim.quantity):'표시 보류'}</strong><small>{!mayShowNumber(claim) ? (claim.quantity.kind==='unknown' ? claim.quantity.reason : '이전 판본 또는 미산정') : claim.quantity.kind === 'known' && claim.quantity.value===0?'명시적으로 입력된 유효 0':''}</small></div>}
      {compact?<details className="d13-row-expand"><summary>이유·다음 행동·근거 펼치기</summary><div><p className="d13-reason"><strong>판단 제한</strong>{claim.reason}</p><p className="d13-action"><strong>다음 행동</strong>{claim.nextAction}</p><EvidenceDetails claim={claim}/></div></details>:<><p className="d13-reason"><strong>판단 제한</strong>{claim.reason}</p><p className="d13-action"><strong>다음 행동</strong>{claim.nextAction}</p><details className="d13-disclosure"><summary>근거와 적용 범위 보기</summary><EvidenceDetails claim={claim}/></details></>}
    </div>
  </article>;
}

export function EvidenceDialog({claim, children}: {claim:Claim;children:ReactNode}) {
  const ref=useRef<HTMLDialogElement>(null);
  const opener=useRef<HTMLButtonElement>(null);
  function close(){ref.current?.close();opener.current?.focus();}
  return <><button ref={opener} type="button" className="d13-button d13-button--quiet" onClick={()=>ref.current?.showModal()}>{children}</button>
    <dialog ref={ref} className="d13-dialog" onCancel={event=>{event.preventDefault();close();}} aria-label={`${axisLabels[claim.axis]} 근거 상세`}>
      <h2>{axisLabels[claim.axis]} · 근거 상세</h2><p>{claim.reason}</p><EvidenceDetails claim={claim}/>
      <button type="button" className="d13-button" onClick={close}>닫고 이전 위치로</button>
    </dialog></>;
}

export function ReviewControls(){
  const [ack,setAck]=useState(false);const [mode,setMode]=useState<'review'|'hold'>('review');
  return <fieldset className="d13-controls"><legend>검토 작업 · 합성 예시</legend>
    <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/> 미확인 근거를 확인했습니다</label>
    <div className="d13-radio"><label><input type="radio" name="review-mode" checked={mode==='review'} onChange={()=>setMode('review')}/> 추가 실사</label><label><input type="radio" name="review-mode" checked={mode==='hold'} onChange={()=>setMode('hold')}/> 판단 보류</label></div>
    <button type="button" className="d13-button" disabled={!ack} onClick={()=>window.alert('시안: 실제 저장 기능은 연결되지 않았습니다.')}>검토 메모로 이동</button>
    <small>체크 해제 기본값. 체크는 근거 확인을 기록할 뿐 법적 승인이나 Rule ON을 뜻하지 않습니다.</small>
  </fieldset>;
}
