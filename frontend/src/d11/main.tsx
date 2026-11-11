import {useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {StatusBadge} from '../d13/components';
import {byView,fields,presentation,stages,viewMeta,type Field,type Fixture,type View} from './model';
import '../d13/tokens.css';
import './style.css';
import './theme-dark.css';

const views:View[]=['project','association','contractor','stage'];
const fixtureLabels:Record<Fixture,string>={baseline:'기본 · 가정 Plan v3',stale:'이전 Run · Plan v4',unknown:'자료 결측',zero:'유효한 수입 0',restricted:'원문 이용 제한',source_error:'원천 조회 장애'};

function EvidenceButton({field,fixture}:{field:Field;fixture:Fixture}){
  const dialog=useRef<HTMLDialogElement>(null);
  const opener=useRef<HTMLButtonElement>(null);
  const state=presentation(field,fixture);
  function close(){dialog.current?.close();opener.current?.focus()}
  return <><button type="button" className="d11-link" ref={opener} onClick={()=>dialog.current?.showModal()} aria-label={`${field.id} ${field.label} 근거 보기`}>근거·범위 보기 <span aria-hidden="true">↗</span></button>
    <dialog className="d11-dialog" ref={dialog} aria-label={`${field.id} 근거 상세`} onCancel={event=>{event.preventDefault();close()}}>
      <span className="d11-overline">P22 / {field.id} · {field.subject}</span><h2>{field.label}</h2>
      <p>{state.note}</p><dl>
        <div><dt>화면 표시</dt><dd>{state.text} · {state.status}</dd></div>
        <div><dt>출처</dt><dd>{field.source}</dd></div>
        <div><dt>자료 판본</dt><dd>{fixture==='stale'&&field.view==='project'?(field.id==='F03'?'Plan v3 / 현재 Plan v4 불일치':'Run r3 / 현재 Plan v4 불일치'):field.edition}</dd></div>
        <div><dt>기준일</dt><dd>{field.asOf}</dd></div>
        <div><dt>범위</dt><dd>{field.coverage}</dd></div>
        <div><dt>권리</dt><dd>{field.rights==='restricted'||(fixture==='restricted'&&field.support==='read_only')?'열람 제한':field.rights==='unverified'?'미확인':'합성 시안 내 사용'}</dd></div>
      </dl>
      <p className="d11-fine">합성 Fixture는 원문 또는 실사업지 근거가 아닙니다. 개인 권리값의 원문 열람·다운로드 기능은 연결되지 않았습니다.</p>
      <button type="button" className="d11-primary" onClick={close}>닫고 검토로 돌아가기</button>
    </dialog></>;
}

function FieldRow({field,fixture}:{field:Field;fixture:Fixture}){
  const data=presentation(field,fixture);
  return <div className="d11-field"><div className="d11-field__name"><span className="d11-overline">{field.id} / {field.subject}</span><h3>{field.label}</h3></div>
    <div className="d11-field__value"><strong>{data.text}</strong><StatusBadge label={data.status}/><p>{data.note}</p></div>
    <EvidenceButton field={field} fixture={fixture}/></div>;
}

function StageStrip(){return <div className="d11-stage-strip" role="list" aria-label="정비 단계 2D 개념표">{stages.map(stage=><div className="d11-stage" role="listitem" key={stage.step}><span>{stage.step}</span><strong>{stage.name}</strong><small>{stage.source}</small><em>{stage.edition}</em></div>)}</div>}

const highlights:Record<View,string[]>={project:['F04','F05','F06'],association:['F07','F10','F14'],contractor:['F12','F13'],stage:['F02','F15','F16']};
function ScopeHighlights({view,fixture}:{view:View;fixture:Fixture}){
  return <div className="d11-metrics" aria-label={`${viewMeta[view].label} 핵심 상태`}>{highlights[view].map(id=>{
    const field=fields.find(item=>item.id===id)!;
    const state=presentation(field,fixture);
    return <div className="d11-metric" key={id}><span>{id} · {field.label}</span><strong>{state.text}</strong><StatusBadge label={state.status}/></div>;
  })}</div>;
}

function App(){
  const [view,setView]=useState<View>('project');
  const [variant,setVariant]=useState<'a'|'b'>('a');
  const [draft,setDraft]=useState<Fixture>('baseline');
  const [fixture,setFixture]=useState<Fixture>('baseline');
  const [notice,setNotice]=useState('가정 Plan v3와 Run r3가 일치하는 합성 예시입니다.');
  function apply(){setFixture(draft);setNotice(`${fixtureLabels[draft]} 시나리오 적용 · 숫자·근거 표시 경계를 다시 확인하세요.`)}
  return <div className={`d11-app d11-variant-${variant}`}><a href="#d11-main" className="d11-skip">본문으로 건너뛰기</a>
    <header className="d11-top"><div className="d11-top__brand"><span className="d11-seal" aria-hidden="true">◈</span><b>FinFormFarm</b></div><nav className="d11-product-nav" aria-label="제품 영역"><span>Opportunity</span><span aria-current="page">Deal Studio</span><span>Decision</span></nav><span className="d11-top__status">D11 · 합성 데이터 시안 <i aria-hidden="true">•</i> 법적 Rule OFF</span></header>
    <main id="d11-main" className="d11-page">
      <div className="d11-heading"><div><span className="d11-overline">DEAL STUDIO / REDEVELOPMENT · SITE s-demo / PLAN {fixture==='stale'?'v4':'v3'}</span><h1>Redevelopment <span>정비사업 검토</span></h1><p>사업 수지·조합 권리·시공사·정비 단계를 주체별로 검토합니다. 이 화면의 금액은 합성 가정이며 분배액·시공사 마진·법적 적합성 판정이 아닙니다.</p></div><div className="d11-variants" role="group" aria-label="전체 화면 시안"><button aria-pressed={variant==='a'} onClick={()=>setVariant('a')}>A · 관점별 검토</button><button aria-pressed={variant==='b'} onClick={()=>setVariant('b')}>B · 범위 대조</button></div></div>
      <section className="d11-workbar" aria-label="시안 Fixture 선택"><div><span className="d11-overline">01 / 작업 조건</span><label htmlFor="d11-fixture">검토할 상태</label><select id="d11-fixture" value={draft} onChange={e=>setDraft(e.target.value as Fixture)}>{Object.entries(fixtureLabels).map(([key,value])=><option key={key} value={key}>{value}</option>)}</select><button className="d11-primary" onClick={apply}>상태 시안 적용</button><button className="d11-secondary" onClick={()=>{setDraft('baseline');setFixture('baseline');setNotice('합성 기본 시안으로 복귀했습니다.')}}>기본으로 복귀</button></div><p role="status" aria-live="polite">{notice}</p></section>
      <div className="d11-a">
        <div className="d11-workspace"><nav className="d11-rail" aria-label="업무 관점"><span className="d11-overline">02 / 관점 선택</span><h2>누구의 계정인가</h2>{views.map((key,index)=><button key={key} aria-current={view===key?'page':undefined} onClick={()=>setView(key)}><span>0{index+1}</span><b>{viewMeta[key].label}</b><small>{viewMeta[key].intro}</small></button>)}</nav>
          <section className="d11-board" aria-labelledby="d11-question"><span className="d11-overline">SELECTED / {view.toUpperCase()} · {fixtureLabels[fixture]}</span><h2 id="d11-question">{viewMeta[view].question}</h2><p>{viewMeta[view].intro}</p>
            <ScopeHighlights view={view} fixture={fixture}/>
            {view==='stage'&&<StageStrip/>}
            <div className="d11-field-list">{byView(view).map(field=><FieldRow key={field.id} field={field} fixture={fixture}/>)}</div></section>
          <aside className="d11-aside"><span className="d11-overline">03 / 다음 확인</span><h2>{viewMeta[view].next}</h2><p>지원되지 않는 계산을 화면의 결과나 결론으로 바꾸지 않습니다.</p><div className="d11-alert"><StatusBadge label="법적 Rule OFF"/><p>공식 적용성·권리 판정은 전문가와 원문으로 별도 확인합니다.</p></div><h3>현재 연결</h3><dl><div><dt>Site</dt><dd>s-demo · 합성</dd></div><div><dt>Plan</dt><dd>{fixture==='stale'?'v4':'v3'} · 가정</dd></div><div><dt>Run</dt><dd>{fixture==='stale'?'r3 · 이전 판본':'r3 · 가정'}</dd></div></dl><p className="d11-aside__end">실제 프로젝트·원문 조회와 저장 기능은 없습니다.</p></aside></div>
      </div>
      <div className="d11-b"><div className="d11-b__intro"><span className="d11-overline">02 / FOUR SCOPE INDEX</span><h2>한 행에 한 회계·권리 범위</h2><p>네 관점의 경계와 다음 행동을 동시에 대조합니다. 세부 필드는 아래에서 선택합니다.</p></div><div className="d11-columns">{views.map((key,index)=><section key={key} className={view===key?'d11-column is-active':'d11-column'}><span className="d11-overline">0{index+1} / {key}</span><h3>{viewMeta[key].label}</h3><p>{viewMeta[key].intro}</p><div className="d11-column__fields">{byView(key).map(field=><div key={field.id}><span>{field.id} · {field.label}</span><StatusBadge label={presentation(field,fixture).status}/></div>)}</div><button type="button" className="d11-secondary" aria-pressed={view===key} onClick={()=>setView(key)}>{viewMeta[key].label} 세부 확인</button></section>)}</div>
        <section className="d11-ledger" aria-label={`${viewMeta[view].label} 세부 필드`}><div className="d11-ledger__title"><div><span className="d11-overline">03 / SELECTED DOSSIER</span><h2>{viewMeta[view].label} · 판본과 범위</h2></div><p>{viewMeta[view].question}</p></div><ScopeHighlights view={view} fixture={fixture}/>{view==='stage'&&<StageStrip/>}<div className="d11-field-list">{byView(view).map(field=><FieldRow key={field.id} field={field} fixture={fixture}/>)}</div></section>
      </div>
      <section className="d11-bottom" aria-label="판정 금지와 인계"><span className="d11-overline">04 / SCOPE BOUNDARY</span><h2>다른 주체의 값을 합산하거나 확정하지 않습니다.</h2><div><p><b>프로젝트</b> 지원 계정의 가정 현금흐름만. 0은 명시된 Run에서만 유효.</p><p><b>조합·권리</b> 종전·종후·비례율·분담금은 권한과 판본이 있는 원문만 읽기 전용.</p><p><b>시공사</b> 시행자 비용은 도급자 매출과 주체가 다름. 내부 마진은 미지원.</p><p><b>정비 단계</b> 2D 개념표는 실제 인가 도형이나 3D 장면이 아님.</p></div><small>D13 상태 언어·색채는 현재 검토용 임시값입니다. 제품 API/법적 판정·신규 재무 산식은 연결되지 않았습니다.</small></section>
    </main></div>;
}
createRoot(document.getElementById('root')!).render(<App/>);
