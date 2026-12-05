import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import {act,create,type ReactTestRenderer} from 'react-test-renderer';
import {PfEvidenceSearch} from '../src/features/finance/PfEvidenceSearch';
import type {Session} from '../src/contracts';
const row={observation_id:'a'.repeat(64),receipt_no:'20260101000000',facility_id:null,metadata:{source_url:'https://example.test/report',publication_date:'2026-01-02'},observation:{field:'interest_rate',value:'5.5',unit:'percent',as_of_date:'2026-01-01',borrower:'차주',filer:'제출사'},site_links:[{status:'candidate'}],project_relationship:{status:'candidate'}};
const result={status:'evidence_available',items:[row],next_offset:null};
test('candidate is inspectable and applied as a user reference',async t=>{
 const previousWindow = Object.getOwnPropertyDescriptor(globalThis, 'window');
 Object.defineProperty(globalThis, 'window', { configurable: true, value: { confirm: () => true } });
 t.after(() => {
   if (previousWindow) Object.defineProperty(globalThis, 'window', previousWindow);
   else Reflect.deleteProperty(globalThis, 'window');
 });
 Object.assign(globalThis,{IS_REACT_ACT_ENVIRONMENT:true});
 const session={session_id:'1',event_version:2,view:{revision:3,request:{finance:{loan:{}}}}} as unknown as Session;
 const calls:any[]=[];let applied=false;let renderer:ReactTestRenderer;
 const api={pfSite:async (_id:string,candidate:boolean)=>candidate?result:{...result,items:[]},pfSearch:async(q:URLSearchParams)=>{calls.push(q.toString());return result;},pfEvents:async()=>({...result,items:[]}),pfDisclosure:async()=>result,pfFacility:async()=>result,pfPreview:async(_s:Session,selection:any)=>{calls.push(selection);return {state:'eligible',reasons:[],confirmation_token:'token'};},pfApply:async(_s:Session,selection:any,token:string)=>{assert.equal(token,'token');calls.push(selection);return session;}} as any;
 await act(async()=>{renderer=create(<PfEvidenceSearch api={api} session={session} siteId="catalog:1" disabled={false} onApply={()=>{applied=true;}}/>);});
 const button=(text:string)=>renderer!.root.findAllByType('button').find(x=>x.children.includes(text))!;
 await act(async()=>{await button('연결 근거 조회').props.onClick();});
 assert.match(JSON.stringify(renderer!.toJSON()),/후보/);assert.match(JSON.stringify(renderer!.toJSON()),/공시 제출자/);
 await act(async()=>button('이 조건 선택').props.onClick());
 await act(async()=>{await button('참조 가정에 적용').props.onClick();});
 assert.equal(applied,true);assert.equal(calls[0].mode,'user_confirmed_reference');assert.equal(calls[0].target,'interest_rate');
 await act(async()=>{renderer!.root.findAllByType('input').find(x=>x.props.value==='')!.props.onChange({target:{value:'차주'}});});
 await act(async()=>{await renderer!.root.findByType('form').props.onSubmit({preventDefault(){}});});
 assert.ok(calls.some(x=>typeof x==='string'&&x.includes('project=')));
 await act(async()=>renderer!.unmount());
});

test('PF API client sends search and preview through the shared session endpoint',async()=>{
 const {createApiClient}=await import('../src/api');
 const requests:Array<{path:string;body:any}>=[];
 const send:typeof fetch=async (input,init)=>{const path=String(input);requests.push({path,body:init?.body?JSON.parse(String(init.body)):null});
  return new Response(JSON.stringify(path.endsWith('/preview')?{state:'eligible',reasons:[],confirmation_token:'token'}:result),{status:200});};
 const api=createApiClient({fetch:send});
 assert.equal((await api.pfSearch(new URLSearchParams({borrower:'차주'}))).items[0].observation.value,'5.5');
 const session={session_id:'b'.repeat(32)} as Session;
 await api.pfPreview(session,{observation_id:row.observation_id,target:'interest_rate',revision:1,event_version:2,mode:'user_confirmed_reference',carry_forward_confirmed:false,information_cutoff:'2026-01-02'});
 assert.match(requests[0].path,/\/api\/pf\/search\?/);
 assert.match(requests[1].path,/\/pf-evidence\/preview$/);
 assert.equal(requests[1].body.selection.mode,'user_confirmed_reference');
});

test('management evidence is read-only and presents financing events',async()=>{
 Object.assign(globalThis,{IS_REACT_ACT_ENVIRONMENT:true}); let renderer:ReactTestRenderer;
 const event={...row, event_date:'2026-06-01', classification:'observed',relationships:[{kind:'executed_observed',event_date:'2026-06-01'}]};
 const api={pfSite:async()=>({...result,items:[]}),pfEvents:async()=>({...result,items:[event]}),pfSearch:async()=>result,pfDisclosure:async()=>result,pfFacility:async()=>result} as any;
 await act(async()=>{renderer=create(<PfEvidenceSearch api={api} siteId="site" readOnly disabled={false}/>);});
 const events=renderer!.root.findAllByType('button').find(item=>item.children.includes('연결된 금융 사건 조회'))!;
 await act(async()=>{await events.props.onClick();});
 const html=JSON.stringify(renderer!.toJSON());assert.match(html,/금융 사건/);assert.match(html,/실행 공시/);assert.doesNotMatch(html,/이 조건 선택/);
 await act(async()=>renderer!.unmount());
});

test('PF schedule indicator sends explicit dates to the shared MB1-backed endpoint',async()=>{
 const {createApiClient}=await import('../src/api');let called='';
 const api=createApiClient({fetch:async input=>{called=String(input);return new Response(JSON.stringify({status:'review_required',reason:'expected_draw_after_bridge_maturity',bridge_maturity:'2026-06-30',first_pf_expected_draw:'2026-07-01'}));}});
 assert.equal((await api.pfScheduleRisk('2026-06-30','2026-07-01')).status,'review_required');
 assert.match(called,/schedule-risk\?/);assert.match(called,/bridge_maturity=2026-06-30/);
});

test('#305 empty PF pages explain no evidence, no match and page exhaustion without clearing received rows',async()=>{
 Object.assign(globalThis,{IS_REACT_ACT_ENVIRONMENT:true}); let renderer:ReactTestRenderer;
 const second={...row,observation_id:'b'.repeat(64)};
 const pages:any[]=[{...result,items:[]},{...result,status:'no_disclosure_evidence',items:[],empty_reason:'no_evidence'},
  {...result,status:'no_disclosure_evidence',items:[],empty_reason:'no_match'},{...result,items:[row,second],next_offset:30},
  {...result,status:'no_disclosure_evidence',items:[],next_offset:null,empty_reason:'page_exhausted'}];
 const api={pfSite:async()=>pages.shift(),pfEvents:async()=>pages.shift(),pfSearch:async()=>pages.shift(),pfDisclosure:async()=>result,pfFacility:async()=>result} as any;
 await act(async()=>{renderer=create(<PfEvidenceSearch api={api} siteId="site" readOnly disabled={false}/>);});
 const click=async(text:string)=>act(async()=>{await renderer!.root.findAllByType('button').find(x=>x.children.includes(text))!.props.onClick();});
 const status=()=>renderer!.root.findAll(x=>x.type==='p'&&x.props.role==='status')[0].children.join('');
 await click('연결 근거 조회'); assert.equal(status(),'해당 범위에서 공시 관측을 찾지 못했습니다.');
 await click('연결 근거 조회'); assert.match(status(),/적재된 PF 공시 관측이 없습니다/);
 await click('연결 근거 조회'); assert.match(status(),/조건에 맞는 공시 관측을 찾지 못했습니다/);
 const rows=()=>renderer!.root.findAllByType('button').filter(x=>x.children.includes('공시의 다른 조건')).length;
 await click('연결 근거 조회'); assert.equal(rows(),2);
 await click('더 보기');
 assert.match(status(),/더 불러올 공시 관측이 없습니다/);
 assert.equal(rows(),2);
 assert.equal(renderer!.root.findAllByType('button').some(x=>x.children.includes('더 보기')),false);
 await act(async()=>renderer!.unmount());
});
