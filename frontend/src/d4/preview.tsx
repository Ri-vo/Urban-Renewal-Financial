import { useEffect, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';
import { StatusBadge } from '../d13/components';
import { areaLabel, axes, candidates, messages, sourceProjection, stateLabels, unavailable } from './model';
import type { Candidate, Layout, Page, PreviewState } from './model';

function Badge({children}: {children: string}) { return <span className="badge"><StatusBadge label={children === 'Rule OFF' ? '법적 Rule OFF' : children}/></span>; }
function Facts({candidate,state}: {candidate:Candidate;state:PreviewState}) {
  return <dl className="facts">
    <div><dt>공식 식별</dt><dd>{candidate.identity}</dd></div>
    <div><dt>추진단계</dt><dd>미확인 — 시안에서 추정하지 않음</dd></div>
    <div><dt>문서 기준일</dt><dd>{candidate.referenceDate}</dd></div>
    <div><dt>수집일 예시</dt><dd>{candidate.retrievedAt}</dd></div>
    <div><dt>문서 면적</dt><dd data-testid="area">{areaLabel(candidate.area,state)}</dd></div>
    <div><dt>근거</dt><dd>{candidate.document}</dd></div>
  </dl>;
}
function Research() {
  return <section className="research">
    <p className="eyebrow">REFERENCE → COPY → A/B → FINAL</p><h1>화면 구조를 비교하는 실험</h1>
    <p>외부 원본의 로고·본문·코드를 복제하지 않고 공간 위계와 탐색 원리를 독립적으로 재현했습니다.</p>
    <div className="reference-grid">
      <article className="panel padded"><h2>01 · 확인 내용 → 다음 행동</h2><a href="https://design-system.service.gov.uk/patterns/check-answers/default/" target="_blank" rel="noreferrer">GOV.UK Check answers 전체 화면 원본</a><p>한 방향 읽기, 섹션별 사실 정렬, 마지막 행동. 문서 검토를 끝낸 뒤 다음 확인으로 이동하는 B안의 독립 검토 화면에 변형.</p><div className="copy-experiment" aria-label="확인 내용 재현 실험"><h3>관측 내용 확인</h3><dl className="facts"><div><dt>문서</dt><dd>합성 문서</dd></div><div><dt>판본</dt><dd>미확인</dd></div></dl><span className="copy-action">다음 확인 →</span></div></article>
      <article className="panel padded"><h2>02 · 과업 묶음 → 상태 → 진입</h2><a href="https://design-system.service.gov.uk/patterns/complete-multiple-tasks/default/" target="_blank" rel="noreferrer">GOV.UK Task list 전체 화면 원본</a><p>섹션과 상태의 반복 리듬. A안 목록의 고정 필드 위치, B안 Screening의 근거·제약·행동 세 구역으로 변형. 진행률이나 적격성 점수로 바꾸지 않음.</p><div className="copy-experiment" aria-label="과업 구조 재현 실험"><h3>조사할 내용</h3><p className="copy-row">출처 확인 <Badge>미확인</Badge></p><p className="copy-row">판본 확인 <Badge>추가 조사</Badge></p><span className="copy-action">근거 열람 →</span></div></article>
    </div>
    <p>확인일 2026-11-11 · 원문은 OGL v3.0 표시. 개별 제외 자산의 권리를 추정하지 않으며, 원문 링크만 제공합니다. 현재 화면은 D13 #104에서 승인된 네이비 틴트 토큰을 적용했습니다. 기존 A v0.7 화면은 비교 이력입니다.</p>
    <table><caption>전체 화면 구조 대안 비교</caption><thead><tr><th>안</th><th>중심 콘텐츠·공간</th><th>탐색 동선</th><th>제작 판단</th></tr></thead><tbody><tr><th>A · 병렬 조사</th><td>목록 + Inspector 병렬 / Screening 7축 표 + 행동</td><td>선택을 바꾸며 옆의 근거 비교</td><td>기존 승인 구조 유지. 반복 탐색에 적합하다는 제작 가설</td></tr><tr><th>B · 단계 검토</th><td>전체 폭 목록 → 독립 문서 / Screening은 근거→제약→행동</td><td>목록을 떠나 한 후보를 순서대로 읽고 복귀</td><td>단일 후보 집중 대안. 왕복 단계 증가, 새 승인 없음</td></tr></tbody></table>
    <p>사용자 성공률·소요 시간은 측정하지 않았습니다. B는 비교 실험이며 기존 A 승인을 대체하지 않습니다.</p>
  </section>;
}

export function D4Preview() {
  const params = new URLSearchParams(location.search);
  const [layout,setLayout]=useState<Layout>(params.get('layout')==='b'?'b':'a');
  const [page,setPage]=useState<Page>('atlas');
  const [state,setState]=useState<PreviewState>('normal');
  const [draft,setDraft]=useState(''); const [query,setQuery]=useState('');
  const [selectedId,setSelectedId]=useState<string|null>(null);
  const [detail,setDetail]=useState(false);
  const [dialogKind,setDialogKind]=useState<'evidence'|'finance'>('evidence');
  const [announcement,setAnnouncement]=useState('');
  const heading=useRef<HTMLHeadingElement>(null); const detailHeading=useRef<HTMLHeadingElement>(null);
  const dialog=useRef<HTMLDialogElement>(null); const opener=useRef<HTMLElement|null>(null);
  const pendingFocus=useRef<'heading'|'detail'|'candidate'|null>(null);
  const filtered=candidates.filter(c=>(c.name+c.district+c.type).includes(query));
  const candidate=unavailable(state)?undefined:filtered.find(c=>c.id===selectedId);
  useEffect(()=>{
    if(pendingFocus.current==='detail') detailHeading.current?.focus();
    if(pendingFocus.current==='heading') heading.current?.focus();
    if(pendingFocus.current==='candidate') document.querySelector<HTMLButtonElement>('[data-selected="true"]')?.focus();
    pendingFocus.current=null;
  },[page,selectedId,detail,layout]);
  useEffect(()=>{if(!candidate&&dialog.current?.open)dialog.current.close();},[candidate]);
  function navigate(next:Page) { pendingFocus.current='heading';setPage(next); }
  function select(c:Candidate) { pendingFocus.current='detail';setSelectedId(c.id);setDetail(true);setAnnouncement(`${c.name} 상세를 표시했습니다.`); }
  function backToList() { pendingFocus.current='candidate';setDetail(false); }
  function changeState(next:PreviewState) { setState(next);setAnnouncement(messages[next]);if(unavailable(next)){setSelectedId(null);setDetail(false);} }
  function search() {setQuery(draft);setDetail(false);if(!candidates.some(c=>c.id===selectedId&&(c.name+c.district+c.type).includes(draft)))setSelectedId(null);setAnnouncement(`검색 조건을 적용했습니다. ${candidates.filter(c=>(c.name+c.district+c.type).includes(draft)).length}개 합성 후보.`);}
  function open(kind:'evidence'|'finance',target:HTMLElement) {if(!candidate)return;opener.current=target;setDialogKind(kind);dialog.current?.showModal();}
  function modalKeys(event:KeyboardEvent<HTMLDialogElement>) {
    if(event.key!=='Tab')return;
    const items=[...event.currentTarget.querySelectorAll<HTMLElement>('button,a[href],input,select,[tabindex="0"]')];
    const first=items[0],last=items[items.length-1];
    if(event.shiftKey&&document.activeElement===first){event.preventDefault();last?.focus();}
    else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus();}
  }
  const inspector=candidate&&<>
    <button className="back-list" onClick={backToList}>← 후보 목록으로</button>
    <p className="eyebrow">선택한 검토 대상 · {sourceProjection(candidate).site_id}</p>
    <h2 ref={detailHeading} tabIndex={-1}>{candidate.name}</h2><p className="muted">{candidate.district} · {candidate.type}</p>
    <section className="judgment-summary" aria-label="현재 판단과 미확인 사항">
      <h3>현재 확인할 수 있는 사실</h3><p>합성 후보의 문서값과 출처 표시를 검토할 수 있습니다. 실제 사업지 확인 결과가 아닙니다.</p>
      <h3>아직 확인되지 않은 사항</h3><p>추진단계·법적 적용·공간 경계·표시권리는 미확인입니다. 공식 식별 여부만으로 승인 상태를 추정하지 않습니다.</p>
    </section>
    <div className="notice"><strong>법적 적용 미판정 · Rule OFF</strong><p>문서값 확인과 법적 적격 판단은 별개입니다.</p></div>
    <details className="evidence-disclosure"><summary>문서값·출처·판본 상세 확인</summary><Facts candidate={candidate} state={state}/></details>
    <div className="actions"><button onClick={e=>open('evidence',e.currentTarget)}>근거 확인</button><button className="primary" onClick={()=>navigate('screening')}>법적 미판정·추가 확인 보기 →</button></div>
    <details className="map"><summary>지도 표시 보류 이유</summary><p>공간 근거·표시권리 미확인. 실사업 좌표와 공식 경계를 그리지 않습니다. 목록 탐색은 가능합니다.</p></details>
  </>;
  return <div className={`d4 layout-${layout}`}>
    <div className="lab"><strong>D4 · TSX v1.3 정보 위계 검토안</strong><label>구조 <select aria-label="구조" value={layout} onChange={e=>{setLayout(e.target.value as Layout);setDetail(false);}}><option value="a">A · 병렬 조사 (기존 승인 구조)</option><option value="b">B · 단계 검토 (비교 실험)</option></select></label><label>상태 <select aria-label="상태" value={state} onChange={e=>changeState(e.target.value as PreviewState)}>{Object.entries(stateLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label><span>D13 #104 승인 토큰·공통 배지 적용 · D4 최종 수락 대기</span></div>
    <a className="skip" href="#content">본문으로 이동</a>
    <header><strong>peak <span>정비사업 검토</span></strong><Badge>합성 예시 · 실제 조회 아님</Badge></header>
    <div className="shell"><nav aria-label="주요 화면"><button aria-current={page==='atlas'?'page':undefined} onClick={()=>navigate('atlas')}>01　사업지 탐색</button><button aria-current={page==='screening'?'page':undefined} onClick={()=>navigate('screening')}>02　사전 검토</button><button aria-current={page==='research'?'page':undefined} onClick={()=>navigate('research')}>시각 연구·구조 비교</button><p>자료를 확인하고<br/>다음 검토를 결정하세요.</p></nav>
      <main id="content" tabIndex={-1}>
        {page==='research'?<Research/>:<>
          <div className="heading"><div><p className="eyebrow">{page==='atlas'?'01 / OPPORTUNITY ATLAS':'02 / SCREENING'}</p><h1 ref={heading} tabIndex={-1}>{page==='atlas'?'다음 검토할 사업지를 찾으세요':'확인된 자료와 남은 검토'}</h1><p className="muted">{page==='atlas'?'위치보다 먼저, 자료와 확인 범위를 살펴보세요.':candidate?`${candidate.name} · ${candidate.id} · 합성 예시`:'이번 조회의 사전 검토 대상 없음'}</p></div>{page==='screening'?<button onClick={()=>navigate('atlas')}>← 탐색으로 복귀</button>:<Badge>투자 순위가 아닌 검토 목록</Badge>}</div>
          {state!=='normal'&&<div className="notice" data-testid="state-notice">{messages[state]}</div>}
          {page==='atlas'?<>
            <form className="filter" onSubmit={e=>{e.preventDefault();search();}}><label>후보명 · 지역 검색<input value={draft} onChange={e=>setDraft(e.target.value)} placeholder="예: 상도, 동작구"/></label><button className="primary">검색</button><button type="button" onClick={()=>{setDraft('');setQuery('');setSelectedId(null);setDetail(false);changeState('normal');}}>초기화</button></form>
            <div className={`workspace ${detail?'detail-open':''}`}>
              <section className="panel list-panel" aria-label="검토 후보"><div className="panel-title"><h2>검토 후보</h2><span className="muted">{unavailable(state)?'조회 상태 확인':`${filtered.length}개 · 등록 순서`}</span></div><p className="source-note muted">자료 출처: 합성 예시 · 4개 시험 후보 · 실제 제공 범위 미검증</p>
                {unavailable(state)?<div className="empty"><h3>{state==='loading'?'조회 중':state==='empty'?'정상 조회 · 0건':state==='error'?'원천 조회 실패':'합성 범위 밖'}</h3><p>{messages[state]}</p>{state!=='loading'&&<button onClick={()=>changeState('normal')}>예시 재조회</button>}</div>:filtered.length===0?<div className="empty"><h3>검색 조건에 맞는 후보가 없습니다</h3><button onClick={()=>{setDraft('');setQuery('');}}>검색 조건 해제</button></div>:<ul className="candidates">{filtered.map(c=><li key={c.id}><button className="candidate" data-selected={selectedId===c.id} aria-pressed={selectedId===c.id} onClick={()=>select(c)}><span className="candidate-top"><strong>{c.name}</strong><span>{c.id}</span></span><span className="muted">{c.district} · {c.type} · 추진단계 미확인</span><span className="tags"><Badge>{c.identity}</Badge><Badge>좌표·표시권리 미확인</Badge></span><span className="muted">문서 기준일 {c.referenceDate} · 합성</span></button></li>)}</ul>}
              </section>
              {(layout==='a'||detail)&&<aside className="panel padded detail-panel" aria-label="선택 후보 상세">{inspector||<div className="empty"><h2>검토할 후보를 선택하세요</h2><p>선택 전에는 근거·수치를 표시하지 않습니다.</p><p>지도는 공간 근거·표시권리 확인 전까지 보류합니다.</p></div>}</aside>}
            </div>
          </>:!candidate?<section className="panel empty"><h2>이번 조회의 사전 검토 대상 없음</h2><p>이전 후보의 수치·근거·Claim을 표시하지 않습니다.</p><button onClick={()=>navigate('atlas')}>후보 선택으로 돌아가기</button></section>:<>
            <div className="notice legal" role="note"><strong>법적 적용 미판정 · Rule OFF / needs_expert</strong><p>법적 적격 여부는 판단하지 않았습니다. 공식 식별·문서 관측·법적 적용·계산 유효성은 서로 다른 판단입니다.</p><p><strong>다음 확인:</strong> 법정 대지·유효 조례·인가/변경판본·예외·독립 검산 근거를 확보해야 합니다.</p></div>
            <div className="screen-grid">
              <section className="panel"><div className="panel-title"><h2>{layout==='a'?'자료 확인 현황':'01 · 확인된 사실과 근거'}</h2><Badge>7개 독립 축</Badge></div>
                {layout==='a'?<div className="table-scroll" tabIndex={0} role="region" aria-label="자료 확인표, 좁은 화면에서 가로 스크롤"><table><caption className="sr-only">합성 후보의 독립 Claim 상태</caption><thead><tr><th scope="col">확인 항목</th><th scope="col">현재 상태</th><th scope="col">의미와 확인할 내용</th></tr></thead><tbody>{axes(candidate,state).map(([name,status,reason])=><tr key={name}><th scope="row">{name}</th><td><Badge>{status}</Badge></td><td>{reason}</td></tr>)}</tbody></table></div>:<div className="padded"><Facts candidate={candidate} state={state}/><h3>02 · 미판정·제약을 축별로 확인</h3>{axes(candidate,state).map(([name,status,reason])=><details className="axis" key={name}><summary>{name} <Badge>{status}</Badge></summary><p>{reason}</p></details>)}</div>}
                <div className="padded">{layout==='a'&&<><h3>문서 관측값 · 법적 허용값 아님</h3><dl className="facts"><div><dt>문서 면적</dt><dd data-testid="area">{areaLabel(candidate.area,state)}</dd></div><div><dt>법적 허용면적</dt><dd>미판정 · 문서 면적과 별개</dd></div></dl></>}<button onClick={e=>open('evidence',e.currentTarget)}>출처·판본·확인 범위 보기</button></div>
              </section>
              <aside className="panel padded next"><p className="eyebrow">NEXT ACTION · RULE OFF</p><h2>{layout==='a'?'다음 확인할 일':'03 · 다음 확인할 일'}</h2><p className="next-intro">법적 판단 전에 필요한 근거를 먼저 확인하세요. 가정 분석은 별도 경로이며 법적 승인과 무관합니다.</p><ol><li><strong>공식 문서 확보</strong><p>식별자와 문서 판본을 대조합니다.</p></li><li><strong>공간·권리 확인</strong><p>위치·경계의 근거와 표시권리를 확인합니다.</p></li><li><strong>가정을 분리해 검토</strong><p>관측값을 자동으로 금융 입력으로 전환하지 않습니다.</p></li></ol><div className="next-actions"><button className="primary" onClick={e=>open('evidence',e.currentTarget)}>확인할 근거·판본 보기 →</button><button onClick={e=>open('finance',e.currentTarget)}>독립 가정 분석 안내</button></div></aside>
            </div>
          </>}
        </>}
        <footer>D4 TSX v1.3 · 영선 검토 의견 반영 · 디자인 검토용 · 모든 사업지·수치·날짜는 합성 Fixture · 실제 API·지도·계산 미연결</footer>
      </main>
    </div>
    <p className="sr-only" role="status" aria-live="polite" aria-atomic="true">{announcement}</p>
    <dialog ref={dialog} aria-labelledby="evidence-title" onKeyDown={modalKeys} onClose={()=>{if(opener.current?.isConnected)opener.current.focus();}}>
      <button className="close" aria-label="근거 닫기" onClick={()=>dialog.current?.close()}>닫기</button><h2 id="evidence-title">{dialogKind==='evidence'?'근거와 확인 범위':'가정 분석 진입 경계'}</h2>
      {candidate&&<><p>{candidate.name} · {candidate.id}</p>{dialogKind==='evidence'?<><Facts candidate={candidate} state={state}/><p>출처: 합성 Fixture / 공간 범위·표시권리: 실사업 미확인</p><p>원문을 확보하지 않았습니다. 예시 문서값은 법적 허용값이나 투자 판단 근거가 아닙니다.</p></>:<><p>공식 Site에 연결되지 않은 가정 분석으로 이동하는 경계입니다. 관측 자료는 승인된 금융 입력으로 자동 승격하지 않습니다.</p><p>이 프리뷰는 계산·세션 생성을 수행하지 않습니다. 실제 진입·명시 가정 확인은 기존 D9/FM2-B 경로가 담당합니다.</p></>}</>}
    </dialog>
  </div>;
}
