import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import {act,create,type ReactTestRenderer} from 'react-test-renderer';
import {PfEvidenceSearch} from '../src/features/finance/PfEvidenceSearch';
import type {Session} from '../src/contracts';
const row={observation_id:'a'.repeat(64),receipt_no:'20260101000000',facility_id:null,metadata:{source_url:'https://example.test/report',publication_date:'2026-01-02'},observation:{field:'interest_rate',value:'5.5',unit:'percent',as_of_date:'2026-01-01',borrower:'차주',filer:'제출사'},site_links:[{status:'candidate'}],project_relationship:{status:'candidate'}};
const result={status:'evidence_available',items:[row],next_offset:null};
test('candidate is inspectable while unused interest-rate adoption is disabled',async () => {
 Object.assign(globalThis,{IS_REACT_ACT_ENVIRONMENT:true});
 const session={session_id:'1',event_version:2,view:{revision:3,request:{finance:{loan:{interest_mode:'explicit_schedule'}}}}} as unknown as Session;
 const calls:any[]=[];let renderer:ReactTestRenderer;
 const api={pfSite:async (_id:string,candidate:boolean)=>candidate?result:{...result,items:[]},pfSearch:async(q:URLSearchParams)=>{calls.push(q.toString());return result;},pfEvents:async()=>({...result,items:[]}),pfDisclosure:async()=>result,pfFacility:async()=>result} as any;
 await act(async()=>{renderer=create(<PfEvidenceSearch api={api} session={session} siteId="catalog:1"/>);});
 const button=(text:string)=>renderer!.root.findAllByType('button').find(x=>x.children.includes(text));
 await act(async()=>{await button('연결 근거 조회')!.props.onClick();});
 const html = JSON.stringify(renderer!.toJSON());
 assert.match(html,/후보/);assert.match(html,/공시 제출자/);
 assert.match(html,/공시 금리가 계산에 반영되지 않으므로/);
 assert.equal(button('이 조건 선택'), undefined);
 assert.equal(button('참조 가정에 적용'), undefined);
 assert.equal(button('사업별 조건 적용'), undefined);
 await act(async()=>{renderer!.root.findAllByType('input').find(x=>x.props.value==='')!.props.onChange({target:{value:'차주'}});});
 await act(async()=>{await renderer!.root.findByType('form').props.onSubmit({preventDefault(){}});});
 assert.ok(calls.some(x=>typeof x==='string'&&x.includes('project=')));
 await act(async()=>renderer!.unmount());
});

test('PF API client sends search and site queries without obsolete preview or apply endpoints',async()=>{
 const {createApiClient}=await import('../src/api');
 const requests:string[]=[];
 const send:typeof fetch=async input=>{requests.push(String(input));return new Response(JSON.stringify(result),{status:200});};
 const api=createApiClient({fetch:send});
 assert.equal((await api.pfSearch(new URLSearchParams({borrower:'차주'}))).items[0].observation.value,'5.5');
 assert.equal((await api.pfSite('site:1',true)).items[0].observation.field,'interest_rate');
 assert.match(requests[0],/\/api\/pf\/search\?/);
 assert.match(requests[1],/\/api\/pf\/sites\/site%3A1\/candidates\?/);
 assert.equal('pfPreview' in api,false);
 assert.equal('pfApply' in api,false);
});

test('management evidence is read-only and presents financing events',async()=>{
 Object.assign(globalThis,{IS_REACT_ACT_ENVIRONMENT:true}); let renderer:ReactTestRenderer;
 const event={...row, event_date:'2026-06-01', classification:'observed',relationships:[{kind:'executed_observed',event_date:'2026-06-01'}]};
 const api={pfSite:async()=>({...result,items:[]}),pfEvents:async()=>({...result,items:[event]}),pfSearch:async()=>result,pfDisclosure:async()=>result,pfFacility:async()=>result} as any;
 await act(async()=>{renderer=create(<PfEvidenceSearch api={api} siteId="site" readOnly/>);});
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
 await act(async()=>{renderer=create(<PfEvidenceSearch api={api} siteId="site" readOnly/>);});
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

test('Atlas opens disclosure search with a visible example for each tab', async () => {
  const { AtlasDisclosureSearch } = await import('../src/features/site-selection/AtlasDisclosureSearch');
  const api = { retainedContracts: async () => ({ items: [] }) } as never;
  let renderer!: ReactTestRenderer;
  await act(async () => { renderer = create(<AtlasDisclosureSearch api={api} onClose={() => {}} />); });
  const visible = (example: string) => {
    for (let node = renderer.root.findByProps({ placeholder: example }); node.parent; node = node.parent) {
      if (node.props.hidden) return false;
    }
    return true;
  };
  assert.equal(visible('예: 고척4구역'), true);
  const contract = renderer.root.findAllByType('button').find(button => button.children.includes('시공·도급'))!;
  await act(async () => { contract.props.onClick(); });
  assert.equal(contract.props['aria-pressed'], true);
  assert.equal(visible('예: 신당10구역'), true);
  await act(async () => renderer.unmount());
});