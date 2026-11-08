'use strict';
const $=id=>document.getElementById(id), H=window.ReviewState, KEY='urban-review-context';
const clone=x=>JSON.parse(JSON.stringify(x));
let state={case:'synthetic',a:null,b:null,comparison:null,decision:'',note:'',restoreA:null,restoreB:null,sourceSelection:null};
let busy=false, epoch=0, reviewHistory=[];
window.addEventListener('pageshow', event=>{if(event.persisted)location.reload();});
const labels={revenue:'수입',cost_before_finance:'금융 전 비용',finance_cost:'금융비용',project_profit:'범위 내 이익',closing_cash:'최종 현금',maximum_cash_deficit:'최대 부족금액',peak_debt_before_repayment:'상환 전 최대 차입'};
const num=x=>typeof x==='number'&&Number.isFinite(x)?x.toLocaleString('ko-KR'):'미산정';
function node(tag,text,className){const n=document.createElement(tag);n.textContent=text;if(className)n.className=className;return n;}
function message(s){$('message').textContent=s;}
function invalidateDisplay(keys){
 state.comparison=null;
 for(const key of keys){if(state[key]){state[key].view={...state[key].view,result:null,calculation_state:'stale'};}}
 render();
}
function save(){try{sessionStorage.setItem(KEY,H.save(state));}catch{message('탭 저장을 사용할 수 없습니다. 입력은 현재 화면에서만 유지됩니다.');}}
function controls(){document.querySelectorAll('button,input,select,textarea').forEach(x=>x.disabled=busy);}
async function task(fn){if(busy)return;busy=true;controls();try{await fn();}catch(e){state.comparison=null;message('작업 실패: '+e.message+' · 이전 수치는 숨겼습니다. 다시 조회하거나 재계산하세요.');state.a=null;state.b=null;render();}finally{busy=false;controls();}}
async function api(path,body){const r=await fetch(path,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined,cache:'no-store'});const v=await r.json();if(!r.ok)throw Error(v.error||String(r.status));return v;}
async function command(which,operation,extra={}){const old=state[which];if(!old)throw Error('세션을 먼저 구성하세요');const reply=await api('/api/x1/sessions/'+old.session_id+'/commands',{operation,operation_id:crypto.randomUUID(),revision:old.view.revision,...extra});if(!H.accept(old,reply))throw Error('오래된/다른 세션 응답');state[which]=reply;return reply;}
function table(headers,rows){const t=document.createElement('table'),head=document.createElement('tr');headers.forEach(x=>head.append(node('th',x)));const thead=document.createElement('thead');thead.append(head);t.append(thead);const body=document.createElement('tbody');rows.forEach(row=>{const tr=document.createElement('tr');row.forEach(x=>tr.append(node('td',String(x))));body.append(tr)});t.append(body);return t;}
function fill(){const r=state.b?.view.request||state.restoreB;if(!r)return;$('price').value=r.scenario.price_rows[0].price_krw;$('cost').value=r.scenario.construction_rate_krw_m2;$('rate').value=r.finance.loan.annual_rate_bps.value??'';$('footprint').value=r.plan.areas.building_footprint_m2??'';}
function renderBoundaries(holder,envelope){
 const c=H.boundary(envelope),s=H.financeSupport(envelope);
 const names={catalog:'후보 목록',official_identity:'공식 사업 식별',spatial:'공간 범위',administrative_edition:'적용 인가판본',legal_applicability:'법적 적용성',finance_input:'금융 입력',scenario:'가정 시나리오'};
 const reasons={filter_empty:'정상 조회 0건',auth_error:'인증 오류',timeout:'조회 시간 초과',source_failure:'원천 조회 실패',stale:'오래된 입력 / 재계산 필요',not_calculable:'필수 입력 부족 / 미산정',scenario_only:'명시 가정 계산',needs_expert:'법적 미판정',version_unverified:'인가판본 연결 미확인',official_crosswalk_unverified:'공식 사업 연결 미확인',official_boundary_unverified:'공식 경계 미확인',cash_deficit:'월말 자금 부족',maturity_unpaid:'만기 미상환',distribution_during_funding_shortfall:'자금 부족·만기 미상환 상태의 분배 입력'};
 if(!c)holder.append(node('p','Claim 계약 미연결 또는 버전 불일치: 공식 관계·법적 적격을 판단할 수 없습니다.','bad'));
 else {
  holder.append(node('p',`Claim ${c.version} · ${c.mode} · 사용권 ${c.usage_rights} · Rule OFF / 법적 상한 미확인`,'muted'));
  holder.append(table(['확인 축','상태 / 이유','기준일','범위 / 다음 행동'],H.CLAIM_AXES.map(k=>{const x=c.axes[k];return [names[k],`${x.state} / ${reasons[x.reason]||x.reason}`,x.as_of?.join(', ')||'원천 미확보 / 기준일 미확인',`${x.scope} / ${x.next_action}`];})));
  const d=document.createElement('details');d.append(node('summary','주장별 출처·조회일·범위 원문'),node('pre',JSON.stringify(c,null,2)));holder.append(d);
 }
 if(s){
  const financeReasons={semantic_classification_required:'금융 항목 분류·포함범위 확인 필요',refundability_unresolved:'환급 여부 미확인',refundable_amount_unsupported:'환급성 금액 미지원',finance_inclusive_cost_unsupported:'금융비 포함 비용 구조 미지원',finance_cost_scope_unresolved:'금융비 포함범위·근거·기간·VAT 확인 필요',scenario_only_declared_scope:'명시한 분류·포함범위에 따른 가정 계산'};
  holder.append(node('p',`Model Unsupported / 금융 지원 범위: ${s.unsupported.join(', ')}. ${financeReasons[s.reason]||s.reason}`,'bad'));
  holder.append(node('p','X1 입력 경계는 분류 미확인·환급성 금액·금융비 포함 비용을 차단합니다. 명시 가정의 진실성이나 실제 회계·PF 적격을 보증하지 않습니다. 분배 가능성은 미지원입니다.','bad'));
  for(const reason of s.warnings)holder.append(node('p',reasons[reason]||reason,'bad'));
  holder.append(node('p',s.next_action,'muted'));
 }else holder.append(node('p','금융 의미 안전성 계약 미연결: 지원 범위를 확인하세요.','muted'));
}
function render(){
 const a=state.a?.view,b=state.b?.view; $('source').replaceChildren();$('finance').replaceChildren();$('comparison').replaceChildren();$('brief').replaceChildren();
 $('restore').hidden=!(state.restoreA&&state.restoreB&&!state.a);$('run').textContent=b?`대안 revision ${b.revision} · event ${state.b.event_version} · ${b.calculation_state} · ${b.legal_status}`:'현재 Run 없음 · 입력을 재구성하고 재계산하세요.';
 if(b){const src=b.source; $('source').append(node('p',`${b.mapping.site_id} · ${b.mode} / ${b.source_state}`),node('p',`원천 ${src.source_version} · 조회 ${src.freshness.retrieval} / 기준일 ${src.freshness.reference}`,'muted'),node('p',`법규: ${b.legal_status} · Screening ${b.screening_state} · 실제 활성 Rule 0`,'bad'));
 if(state.sourceSelection)$('source').append(node('p',`명시 선택: ${state.sourceSelection.site_id}. 원천은 식별·근거만 사용하며 면적·세대수·가격·금융은 사용자 가정입니다. ${state.sourceSelection.use_fallback?'원 조회 오류 후 기록 후보를 명시 선택했습니다.':''}`,'bad'));
 $('source').append(node('p',`Plan ${b.request.plan.plan_id} v${b.request.plan.version} · Site ${b.request.plan.site_id} · 금융 기준일 ${b.request.plan.reference_date}`,'muted'));
 const f=src.records[0]?.fields;if(f){Object.entries(f).forEach(([k,v])=>{const e=v.evidence;$('source').append(node('p',`${k}: ${v.value===null?'Unknown':JSON.stringify(v.value)} · ${e.status} · ${e.reference_date??'기준일 미확인'} · ${e.unit??'단위 없음'}`,'muted'));});}
 const d=document.createElement('details');d.append(node('summary','원천·매핑·버전 상세'),node('pre',JSON.stringify({mapping:b.mapping,screening_mapping:b.screening_mapping,snapshot:b.snapshot_id,contract:b.contract_version},null,2)));$('source').append(d);
 }
 if(H.current(state.b)){const r=b.result;$('finance').append(table(['대안 월','수납','지급','차입','상환','이자','월말 현금','월말 차입','부족'],r.periods.map(p=>[p.month,...['receipts','payments','debt_draw','principal_repayment','interest_paid','closing_cash','closing_debt','cash_deficit'].map(k=>num(p[k]))])));$('finance').append(node('p',`수량 / 건축연면적 가정: ${r.quantity?.values?.total_gfa_m2??'미산정'} ㎡ · ${r.binding.model_version}`,'muted'));}
 else $('finance').append(node('p',b?.calculation_error?`계산 오류: ${b.calculation_error.code}`:'미산정 · 수정/복원 후 이전 숫자를 표시하지 않습니다.','bad'));
 const c=state.comparison;
 if(c?.state==='comparable'&&H.current(state.a)&&H.current(state.b)){
 $('comparison').append(table(['지표 (원)','기준 A','대안 B','차이 B−A'],Object.entries(c.metrics).map(([k,v])=>[labels[k]||k,num(v.baseline),num(v.alternative),v.reason?'미산정: '+v.reason:num(v.delta)])));
 $('comparison').append(table(['월','현금 차이','차입잔액 차이','상환 차이','이자 차이'],c.periods.map(p=>[p.month,...['closing_cash','closing_debt','principal_repayment','interest_paid'].map(k=>num(p.metrics[k].delta))])));
 $('comparison').append(node('p','변경 입력: '+c.changed_input_paths.join(', '),'muted'));
 }else $('comparison').append(node('p','비교 불가: '+(c?.reason||'현재 A/B Run 두 건이 필요합니다.'),'bad'));
 $('brief').append(node('p','Assumed: 개발·가격·공사비·금융 입력은 고정 합성 계약에서 출발합니다. Derived: 유효한 현재 Run의 월별 수지와 A/B 차이만 계산 결과로 표시합니다.'),node('p','Observed: 이 화면은 실사업 원문 관찰을 주장하지 않습니다. Unknown: 공식 구역·법정 면적·최신 인가/금융약정·실제 법규 적용은 미확인입니다. needs_expert 유지.','muted'));
 if(c?.state==='comparable'&&H.current(state.a)&&H.current(state.b))$('brief').append(node('p',`대안 최대 부족 ${num(c.metrics.maximum_cash_deficit.alternative)}원 · 최종 현금 변화 ${num(c.metrics.closing_cash.delta)}원. 이익과 자금조달 충분성은 별도로 검토하세요.`));
 $('brief').append(node('p','다음 확인: 승인 면적/변경대비표, 비용 범위·VAT, 수납 일정, 차주·인출/상환·금리 근거. 조건 수정 방향은 입력을 바꿔 재계산하여 확인하세요. 자동 투자·PF 승인 판단은 제공하지 않습니다.'));
 $('decision').value=state.decision;$('note').value=state.note;
 renderBoundaries($('source'),state.b);
 renderBoundaries($('brief'),state.b);
}
async function attach(which){const s=state[which],v=s.view; // Reuse the original explicit unverified fixture mapping, never invent cadastral truth.
 const template=state.templates[which];const mapping=clone(template.screening_mapping);mapping.plan_version=v.request.plan.version;
 await command(which,'attach_screening',{input:template.screening_input,rule_id:template.rule_id,mapping});
}
async function create(restore){const token=++epoch;const old=[state.a?.session_id,state.b?.session_id];state.a=state.b=null;state.comparison=null;render();
 const endpoint=state.sourceSelection?'/api/review/sessions':'/api/x1/sessions';
 const body=state.sourceSelection||{case:state.case};
 const aa=await api(endpoint,body),bb=await api(endpoint,body);if(token!==epoch)return;
 if(restore&&state.sourceSnapshot&&(aa.view.snapshot_id!==state.sourceSnapshot||bb.view.snapshot_id!==state.sourceSnapshot)){
  await Promise.allSettled([aa,bb].map(s=>fetch('/api/x1/sessions/'+s.session_id,{method:'DELETE'})));
  throw Error('저장 입력의 원천 snapshot이 변경되었습니다.');
 }
 state.a=aa;state.b=bb;state.templates={a:clone(aa.view),b:clone(bb.view)};
 if(restore){await command('a','edit',{request:state.restoreA});await command('b','edit',{request:state.restoreB});}
 state.restoreA=clone(state.a.view.request);state.restoreB=clone(state.b.view.request);fill();save();render();
 // Bounded server storage: release the superseded pair only after replacement succeeds.
 for(const sid of old.filter(Boolean))await fetch('/api/x1/sessions/'+sid,{method:'DELETE'});
 message(restore?'입력·메모 복원 완료. 현재 서버로 재계산해야 숫자가 표시됩니다.':'후보 선택 완료. 가정과 출처를 확인하고 재계산하세요.');
}
$('select').onclick=()=>task(async()=>{state.case=$('case').value;state.sourceSelection=null;state.sourceSnapshot=undefined;state.restoreA=state.restoreB=null;state.decision='';state.note='';reviewHistory=[];await create(false)});
$('restore').onclick=()=>task(()=>create(true));
$('edit').onsubmit=e=>{e.preventDefault();task(async()=>{if(!state.b)throw Error('세션 재구성 필요');const r=clone(state.b.view.request);const price=Number($('price').value),rate=Number($('rate').value),cost=$('cost').value,footprint=$('footprint').value;
 if(!Number.isSafeInteger(price)||price<0||!Number.isSafeInteger(rate)||rate<0||!cost||!footprint)throw Error('유효한 입력 필요');
 r.scenario.price_rows[0].price_krw=price;r.scenario.construction_rate_krw_m2=cost;r.finance.loan.annual_rate_bps.value=rate;r.plan.areas.building_footprint_m2=footprint;
 invalidateDisplay(['b']);await command('b','edit',{request:r});state.restoreB=clone(state.b.view.request);save();render();message('조건 적용 완료. 이전 결과를 숨겼습니다. 재계산하세요.');});};
$('undo').onclick=()=>task(async()=>{invalidateDisplay(['b']);await command('b','undo');state.restoreB=clone(state.b.view.request);fill();save();render();message('직전 대안 입력 복원. 결과는 재계산 전 미산정입니다.');});
$('calculate').onclick=()=>task(async()=>{invalidateDisplay(['a','b']);message('계산 중 · 이전 결과를 사용하지 않습니다.');for(const k of ['a','b']){if(!state[k])throw Error('세션 재구성 필요');if(!state[k].view.screening_input)await attach(k);await command(k,'calculate');}
 const a=state.a,b=state.b;const reply=await api('/api/x1/compare',{baseline_session_id:a.session_id,alternative_session_id:b.session_id,baseline_event_version:a.event_version,alternative_event_version:b.event_version});
 if(reply.baseline.event_version!==a.event_version||reply.alternative.event_version!==b.event_version)throw Error('비교 응답 버전 불일치');state.comparison=reply.comparison;save();render();message('현재 Run 재계산 완료 · 가정 기반 결과입니다.');});
$('refresh').onclick=()=>task(async()=>{state.comparison=null;for(const k of ['a','b']){if(!state[k])throw Error('세션 재구성 필요');const r=await api('/api/x1/sessions/'+state[k].session_id);if(r.event_version<state[k].event_version)throw Error('과거 응답');state[k]=r;}fill();render();message('현재 서버 상태 조회 완료. 비교는 재계산 후 갱신됩니다.');});
function reviewChanged(){reviewHistory.push({decision:state.decision,note:state.note});if(reviewHistory.length>30)reviewHistory.shift();state.decision=$('decision').value;state.note=$('note').value;save();}
$('decision').onchange=reviewChanged;
let noteEditing=false;
$('note').onfocus=()=>{noteEditing=false;};
$('note').oninput=()=>{
 const value=$('note').value;
 if(value!==state.note&&!noteEditing){
  reviewHistory.push({decision:state.decision,note:state.note});
  if(reviewHistory.length>30)reviewHistory.shift();
  noteEditing=true;
 }
 state.note=value;save();
};
// Browser change can fire after input and again before Undo receives focus.
// Commit persistence here, without adding a duplicate history snapshot.
$('note').onchange=()=>{state.note=$('note').value;save();noteEditing=false;};
$('note').onblur=()=>{noteEditing=false;};
$('reviewUndo').onclick=()=>{const prev=reviewHistory.pop();if(prev){Object.assign(state,prev);save();render();message('직전 검토 판단·메모 복원');}};
try{const restored=H.restore(sessionStorage.getItem(KEY));if(restored){Object.assign(state,restored);$('case').value=state.case;fill();message('동일 탭 입력·판단·메모 복원. 과거 Run은 복원하지 않았습니다. 세션 재구성 후 재계산하세요.');}}catch{message('탭 저장소 사용 불가. 새 검토를 시작하세요.');}
render();
// Source inspection deliberately does not mutate the selected financial scenario.
let inspected=null, inspectedFallback=false,sourceSequence=0;
function showSource(selectFallback=false){
 const holder=$('sourcePreview');holder.replaceChildren();if(!inspected)return;
 const original=inspected.response,r=selectFallback?original.fallback:original;inspectedFallback=selectFallback;
 if(!r){holder.append(node('p','기록 후보 없음 · 미확인을 0건으로 처리하지 않습니다.','bad'));return;}
 holder.append(node('p',`${inspected.simulated?'상태 시험 / 외부 조회 없음':'저장·합성 자료'} · 원 조회 ${original.mode}/${original.state}`));
 if(selectFallback)holder.append(node('p',`명시적으로 선택한 기록 후보: ${r.mode}/${r.state}. 원 조회의 ${original.state}는 해소된 것으로 표시하지 않습니다.`,'bad'));
 holder.append(node('p',`상태 ${r.state} · 조회 freshness ${r.freshness.retrieval} · 기준일 freshness ${r.freshness.reference}`));
 if(r.records===null)holder.append(node('p','조회 실패/미확인 · 건수 미산정','bad'));
 else if(r.records.length===0)holder.append(node('p','정상 조회 0건 · 금액/면적이 0이라는 뜻은 아닙니다.'));
 else for(const record of r.records){holder.append(node('h3',record.fields?.site_name?.value||record.site_id));for(const [key,field] of Object.entries(record.fields||{})){const e=field.evidence;holder.append(node('p',`${key}: ${field.value===null?'Unknown':JSON.stringify(field.value)} · ${e.status} · 기준 ${e.reference_date??'미확인'} · 조회 ${e.retrieved_at??'미확인'} · 범위 ${e.spatial_scope??'미확인'}`,'muted'));}}
 const details=document.createElement('details');details.append(node('summary','원천 버전·snapshot·제약'),node('pre',JSON.stringify({contract:r.contract_version,source_version:r.source_version,snapshot:r.snapshot_id,limitations:r.limitations},null,2)));holder.append(details);
 $('fallbackSource').hidden=!original.fallback||selectFallback;
 const selectable=!!r.records?.length&&['ready','partial','missing_fields'].includes(r.state);
 $('selectSourcePlan').hidden=!selectable;$('ackAssumed').checked=false;
 $('sourceSite').replaceChildren();
 if(selectable){for(const site of r.records){const option=node('option',site.fields?.site_name?.value||site.site_id);option.value=site.site_id;$('sourceSite').append(option);}$('sourceSite').value=r.records[0].site_id;}
}
$('inspectSource').onclick=()=>task(async()=>{const seq=++sourceSequence;inspected=null;$('sourcePreview').replaceChildren(node('p','조회 중 · 이전 후보 숨김'));$('fallbackSource').hidden=true;$('selectSourcePlan').hidden=true;const reply=await api('/api/review/source?case='+encodeURIComponent($('sourceCase').value));if(seq!==sourceSequence)return;inspected=reply;showSource();message('원천 상태 확인 완료. 금융 시나리오에는 자동 대입하지 않았습니다.');});
$('fallbackSource').onclick=()=>{showSource(true);message('기록 후보를 명시적으로 열었습니다. 원 조회 오류·원래 날짜를 유지합니다.');};
$('useSource').onclick=()=>{
 if(!inspected||!$('ackAssumed').checked){message('미검증 가정 연결을 먼저 확인하세요. 기존 검토는 유지합니다.');return;}
 return task(async()=>{
 const r=inspectedFallback?inspected.response.fallback:inspected.response;
 state.sourceSelection={source_case:inspected.fixture_case,source_snapshot:r.snapshot_id,site_id:$('sourceSite').value,
  use_fallback:inspectedFallback,confirm_assumptions:true};
 state.case=r.mode==='recorded'?'gocheok_hold':'synthetic';$('case').value=state.case;
 state.sourceSnapshot=undefined;state.restoreA=state.restoreB=null;state.note='';state.decision='';reviewHistory=[];
 await create(false);message('선택한 사업지의 원천·버전을 Plan/Finance에 연결했습니다. 금액·면적 가정은 실측값이 아닙니다.');
});};
