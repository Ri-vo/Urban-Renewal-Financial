import {useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {StatusBadge} from '../../shared/ui/StatusBadge';
import {ClaimCard, EvidenceDetails, EvidenceDialog} from './components';
import {Accordion, Button, Card, Checkbox, Dialog, Input, Link, Metric, Navigation, Popover, Radio, Select, Switch, Table, Tabs, Textarea, Toast, Tooltip} from './primitives';
import {axisLabels, claimExamples, describeClaim, formatQuantity, mayShowNumber, type Axis, type Claim} from './model';
import './tokens.css';
import './product.css';

const axisOrder:Axis[]=['catalog','identity','spatial','administrative','legal','finance_input','scenario'];
const counter:Claim={...claimExamples[0], availability:'successful_empty', quantity:{kind:'known', value:0, unit:'건'}, reason:'원천 응답 성공 · 조건에 맞는 후보 0건', nextAction:'검색 조건 조정'};
const failure:Claim={...claimExamples[0], availability:'source_error', verification:'unknown', quantity:undefined, asOf:undefined, collectedAt:undefined, source:'합성 원천 호출 · 응답 실패', reason:'원천 호출 실패 · 결과 수를 확인할 수 없음', nextAction:'연결 복구 후 재조회'};
const absent:Claim={...claimExamples[5], quantity:{kind:'unknown',reason:'필수 비용이 입력되지 않음'}, availability:'not_calculable', reason:'비용 결측은 0원이 아닙니다', nextAction:'필수 비용 입력'};
type Group='needs'|'limited'|'normal';
function groupOf(claim:Claim):Group {
  if(claim.availability!=='available'||claim.freshness!=='current'||claim.verification==='unknown'||claim.rule==='off'||claim.rights==='unverified'||claim.rights==='restricted')return 'needs';
  return claim.verification==='limited'?'limited':'normal';
}
function displayValue(claim:Claim):{text:string;actual:boolean}{
  if(mayShowNumber(claim))return {text:formatQuantity(claim.quantity),actual:true};
  return {text:claim.quantity?'표시 보류':'판정 없음',actual:false};
}
function AppFrame({children,componentPage=false}:{children:React.ReactNode;componentPage?:boolean}){
  return <div className="d13-app d13-product"><a className="d13-skip" href="#main">본문으로 건너뛰기</a>
    <header className="d13-top"><div className="d13-top__inner"><a href="evidence-and-claims.html" className="d13-brand__mark" aria-label="peak 근거 상태 홈">peak</a><nav className="d13-global-nav" aria-label="주 메뉴"><span>Opportunity</span><span aria-current="page">Deal Studio</span><span>Decision</span></nav><label className="d13-project">프로젝트 <select aria-label="프로젝트 선택" defaultValue="synthetic"><option value="synthetic">합성 사업 예시</option></select></label></div></header>
    <main id="main" className="d13-page">{children}</main>
  </div>;
}
function Gallery(){const [tab,setTab]=useState('주장 검토'),[toast,setToast]=useState(false),[checked,setChecked]=useState(false);
 return <AppFrame componentPage><div className="d13-page-head"><div><p className="d13-breadcrumb">Deal Studio / 공통 컴포넌트</p><h1>공통 컴포넌트</h1><p>합성 데이터로 입력과 상태 표시를 검토합니다.</p></div><a className="d13-text-link" href="evidence-and-claims.html">← 근거 상태로 돌아가기</a></div>
 <div className="d13-ui-showcase__grid"><Card title="입력·선택"><Checkbox label="근거 확인 메모" checked={checked} onChange={e=>setChecked(e.target.checked)}/><Radio name="sample" label="재검토" defaultChecked/><Radio name="sample" label="보류"/><Switch label="알림 표시"/><Input label="검토 대상" placeholder="합성 사업 예시"/><Textarea label="검토 메모" rows={2}/><Select label="판본"><option>현재 판본</option><option>이전 판본</option></Select></Card>
 <Card title="버튼·링크·탭"><Navigation label="컴포넌트 탐색"><Link href="evidence-and-claims.html">근거 상태</Link></Navigation><p><Button onClick={()=>setToast(true)}>검토 알림 보기</Button> <Button onClick={()=>setToast(false)}>알림 닫기</Button></p><Tabs labels={['주장 검토','근거 확인']} value={tab} onChange={setTab}/><p>{tab==='주장 검토'?'주장 검토 범위':'근거 확인 범위'}</p><Accordion title="적용 범위 펼치기">원문 권리와 자료 판본은 각각 확인해야 합니다.</Accordion><Toast message="시안 알림: 서버 저장이나 법적 승인이 아닙니다." show={toast}/></Card>
 <Card title="표·수치"><Metric label="정상 조회 결과" value="0 건" detail="유효 0 · 장애가 아님"/><Table headers={['상태','값','다음 행동']} rows={[["정상 조회","0 건","검색 조건 확인"],["원천 장애","표시 보류","재조회"]]}/></Card>
 <Card title="대화·보조 정보"><Dialog label="검토 안내" trigger="대화상자 열기"><h3>근거 확인</h3><p>데모이며 실제 승인이 아닙니다.</p></Dialog> <Popover label="판본 정보">합성 Fixture · 현재 판본</Popover> <Tooltip label="미지원 설명">권리 미확인 수치는 표시하지 않습니다.</Tooltip></Card>
 <Card title="상태 반례"><ClaimCard claim={counter} compact/><ClaimCard claim={failure} compact/><ClaimCard claim={absent} compact/></Card></div></AppFrame>;
}
function Product(){const mode=new URLSearchParams(window.location.search).get('state');const claims=claimExamples.map(c=>c.axis==='catalog'&&mode==='error'?failure:c.axis==='catalog'&&mode==='empty'?counter:c);
 const sorted=[...claims].sort((a,b)=>{let rank:Record<Group,number>={needs:0,limited:1,normal:2};return rank[groupOf(a)]-rank[groupOf(b)]||axisOrder.indexOf(a.axis)-axisOrder.indexOf(b.axis)});
 const counts={needs:claims.filter(c=>groupOf(c)==='needs').length,limited:claims.filter(c=>groupOf(c)==='limited').length,normal:claims.filter(c=>groupOf(c)==='normal').length};
 const [selected,setSelected]=useState<Axis>(mode==='error'?'catalog':'scenario'); const [expanded,setExpanded]=useState<Axis|null>(mode==='error'?'catalog':null);const rowRefs=useRef<Partial<Record<Axis,HTMLButtonElement|null>>>({});
 const active=claims.find(c=>c.axis===selected)??claims[0];
 function selectRow(axis:Axis){setSelected(axis);setExpanded(prev=>prev===axis?null:axis)}
 function goTo(axis:Axis){setSelected(axis);setExpanded(axis);rowRefs.current[axis]?.focus()}
 return <AppFrame><div className="d13-page-head"><div><p className="d13-breadcrumb">Deal Studio / 근거 상태</p><h1>근거 상태</h1></div><span className="d13-page-note">합성 예시 · 법적 판정 아님</span></div>
 <section className="d13-judgment" aria-labelledby="judgment-title"><div><span className="d13-judgment__label">현재 판단</span><h2 id="judgment-title">{mode==='error'?'원천 응답 확인 불가':'시나리오 계산 보류'}</h2><p>{mode==='error'?'원천 장애는 결과 0건이 아닙니다. 연결 복구 후 재조회가 필요합니다.':'필수 비용이 누락됐고 이전 판본의 결과가 남아 있습니다. 현재 계산값으로 사용할 수 없습니다.'}</p></div><div className="d13-judgment__actions"><button type="button" className="d13-button d13-button--quiet" onClick={()=>goTo(mode==='error'?'catalog':'scenario')}>근거 보기</button><button type="button" className="d13-button" onClick={()=>goTo(mode==='error'?'catalog':'finance_input')}>{mode==='error'?'재조회 확인하기':'비용 입력하기'}</button></div></section>
 <div className="d13-counts" aria-label="주장 상태별 개수"><span>확인 필요 <strong>{counts.needs}</strong></span><span>범위 제한 <strong>{counts.limited}</strong></span><span>정상 <strong>{counts.normal}</strong></span></div>
 <div className="d13-workspace"><section className="d13-main" aria-labelledby="claims-heading"><div className="d13-table-heading"><div><h2 id="claims-heading">일곱 가지 주장</h2><p>각 주장은 독립적으로 판단합니다. 행을 열면 이유·다음 행동·근거가 표시됩니다.</p></div><div className="d13-view-links"><a href="evidence-and-claims.html?state=error">원천 장애 예시</a><a href="evidence-and-claims.html?state=empty">결과 0건 예시</a></div></div>
 <div className="d13-table-scroll"><table className="d13-claims-table"><thead><tr><th scope="col">주장</th><th scope="col">상태</th><th scope="col" className="d13-align-right">값</th><th scope="col" className="d13-align-right">기준일</th></tr></thead><tbody>{sorted.map(claim=>{const open=expanded===claim.axis;const value=displayValue(claim);return <FragmentRow key={claim.axis} claim={claim} open={open} selected={selected===claim.axis} value={value} onToggle={()=>selectRow(claim.axis)} setRef={el=>{rowRefs.current[claim.axis]=el}}/>})}</tbody></table></div></section>
 <aside className="d13-detail" aria-label="선택한 주장 상세"><div className="d13-detail__sticky"><span className="d13-detail__label">선택한 주장</span><p className="d13-detail__title">{axisLabels[active.axis]}</p><div className="d13-detail__badges">{describeClaim(active).map(label=><StatusBadge label={label} key={label}/>)}</div><dl className="d13-detail__facts"><div><dt>값</dt><dd className={displayValue(active).actual?'d13-actual':'d13-placeholder'}>{displayValue(active).text}</dd></div><div><dt>기준일</dt><dd>{active.asOf??'미확인'}</dd></div><div><dt>출처 유형</dt><dd>{active.origin==='assumed'?'가정':active.origin==='observed'?'관측':active.origin==='derived'?'유도':'미확인'}</dd></div></dl><p className="d13-detail__reason">{active.reason}</p><EvidenceDialog claim={active}>근거 상세 보기</EvidenceDialog><p className="d13-detail__caution">서로 다른 축의 상태를 합쳐 법적 판정으로 표시하지 않습니다.</p></div></aside></div>
 <footer className="d13-footer"><a href="evidence-and-claims.html?view=components">공통 컴포넌트 보기</a><span>합성 Fixture · 저장 및 법적 판정 기능 없음</span></footer></AppFrame>;
}
function FragmentRow({claim,open,selected,value,onToggle,setRef}:{claim:Claim;open:boolean;selected:boolean;value:{text:string;actual:boolean};onToggle:()=>void;setRef:(el:HTMLButtonElement|null)=>void}){
 return <><tr className={`d13-claim-row ${selected||open?'d13-claim-row--selected':''} ${groupOf(claim)==='normal'?'d13-claim-row--normal':''}`}><th scope="row"><button type="button" ref={setRef} aria-expanded={open} aria-controls={`details-${claim.axis}`} className="d13-row-button" onClick={onToggle}><span className="d13-axis-index">{String(axisOrder.indexOf(claim.axis)+1).padStart(2,'0')}</span><span>{axisLabels[claim.axis]}</span><span className={`d13-chevron ${open?'d13-chevron--open':''}`} aria-hidden="true"/></button></th><td><div className="d13-row-badges">{describeClaim(claim).map(label=><StatusBadge label={label} key={label}/>)}</div></td><td className={`d13-align-right ${value.actual?'d13-actual':'d13-placeholder'}`}>{value.text}</td><td className="d13-align-right d13-date">{claim.asOf??'미확인'}</td></tr>
 <tr id={`details-${claim.axis}`} className={`d13-expanded ${open?'d13-expanded--open':''}`} hidden={!open}><td colSpan={4}><div className="d13-expanded__grid"><div><span>이유</span><p>{claim.reason}</p></div><div><span>다음 행동</span><p>{claim.nextAction}</p></div><div><span>근거</span><p>{claim.source}</p><EvidenceDetails claim={claim}/></div></div></td></tr></>;
}
createRoot(document.getElementById('root')!).render(new URLSearchParams(window.location.search).get('view')==='components'?<Gallery/>:<Product/>);
