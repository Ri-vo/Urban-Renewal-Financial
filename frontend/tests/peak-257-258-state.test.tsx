import { GroupedNumberInput } from '../src/features/finance/GroupedNumberInput';
import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create } from 'react-test-renderer';
import { webcrypto } from 'node:crypto';
import { CorporatePolicy } from '../src/features/corporate-policy/CorporatePolicy';
import { newProfile } from '../src/features/corporate-policy/policy-contract';
import { ReverseUnderwriting, automaticReverseGrid } from '../src/features/risk/ReverseUnderwriting';
import { reviewState } from '../src/state';
Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true }); if (!globalThis.crypto) Object.defineProperty(globalThis, 'crypto', { value: webcrypto });
const data = new Map<string, string>(); const listeners = new Set<() => void>();
Object.assign(globalThis, { sessionStorage: { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => data.set(k, v), removeItem: (k: string) => data.delete(k) }, location: { hash: '' }, addEventListener: (_: string, cb: () => void) => listeners.add(cb), removeEventListener: (_: string, cb: () => void) => listeners.delete(cb) });
const session = (event_version: number) => ({ session_id: 'session-a', event_version }) as any;
test('policy evaluation survives page navigation and invalidates on profile version and run change', async () => {
 data.clear(); listeners.clear(); const profile = newProfile(); profile.versions.push({ ...structuredClone(profile.versions[0]), version: 2 }); data.set('p35:one', JSON.stringify([profile])); data.set('p35:one:version:' + profile.id, '1'); location.hash = '#/decision/policy/' + profile.id;
 const c = profile.versions[0].conditions[0]; const reply = { baseline: {session_id:'session-a',event_version:1}, profile_id:profile.id, version:1, conditions:[{...c, upper:null, applicable:true, actual:'1', status:'met', reason:'condition_met', gaps:null}] };
 const api = {riskBaseline:async()=>({}), evaluatePolicy:async(_s:any,_b:any,_id:string,version:number)=>({...reply,version})} as any; let disclosure: unknown;
 const render = (event:number, hidden:boolean) => <div hidden={hidden}><CorporatePolicy api={api} session={session(event)} storageKey="one" onReverse={()=>{}} onDisclosure={v=>{disclosure=v}} /></div>;
 let r:any; await act(async()=>{r=create(render(1,false))}); await act(async()=>{r.root.findAllByType('button').find((b:any)=>b.children.includes('현재 Run 평가')).props.onClick(); await Promise.resolve(); await Promise.resolve()});
 assert.ok(disclosure); assert.equal(r.root.findAllByProps({className:'cv-policy-result'}).length,1);
 await act(async()=>{location.hash='#/finance'; for(const cb of listeners) cb(); r.update(render(1,true))}); await act(async()=>{location.hash='#/decision'; for(const cb of listeners) cb(); r.update(render(1,false))});
 assert.ok(disclosure); assert.equal(r.root.findAllByProps({className:'cv-policy-result'}).length,1);
 await act(async()=>{r.root.findAllByType('select').find((s:any)=>s.props.value===1).props.onChange({target:{value:'2'}})}); assert.equal(disclosure,null); assert.equal(r.root.findAllByProps({className:'cv-policy-result'}).length,0);
 await act(async()=>{r.root.findAllByType('button').find((b:any)=>b.children.includes('현재 Run 평가')).props.onClick(); await Promise.resolve(); await Promise.resolve()}); assert.equal(r.root.findAllByProps({className:'cv-policy-result'}).length,1);
 await act(async()=>{r.update(render(2,false))}); assert.equal(disclosure,null); assert.equal(r.root.findAllByProps({className:'cv-policy-result'}).length,0); await act(async()=>r.unmount());
});
test('reverse range survives page navigation and resets with a new run', async()=>{
 data.clear(); const original=reviewState.currentResult; (reviewState as any).currentResult=()=>({});
 const api={reverseBaseline:async()=>({baseline:{run_id:'run-a'},rows:[{id:'a',units:1,value:'100'}],variables:{},current:{metrics:{closing_cash:'0'}},coverage:'complete',provenance:{}})} as any;
 const render=(event:number,hidden:boolean)=><div hidden={hidden}><ReverseUnderwriting key={'session-a:'+event} api={api} session={session(event)} onAlternative={async()=>{}} /></div>; let r:any;
 try { await act(async()=>{r=create(render(1,false)); await Promise.resolve()}); const inputs=()=>r.root.findAllByType(GroupedNumberInput).filter((i:any)=>i.props.name?.startsWith('reverse-'));
 await act(async()=>{inputs()[0].props.onRawChange('0.0000005')}); await act(async()=>{r.update(render(1,true))}); await act(async()=>{r.update(render(1,false))}); assert.equal(inputs()[0].props.value,'0.0000005');
 await act(async()=>{r.update(render(2,false)); await Promise.resolve()}); assert.equal(inputs()[0].props.value,'0.0000008'); await act(async()=>r.unmount()); } finally {(reviewState as any).currentResult=original}
});


test('proposal persistence transfers an unverified live review only after storage succeeds', async()=>{
 const {WorkspaceShell}=await import('../src/shared/design/WorkspaceShell');
 const {PipelineWorkspace}=await import('../src/features/deal-pipeline/PipelineWorkspace');
 const {PIPELINE_KEY}=await import('../src/features/deal-pipeline/pipeline');
 data.clear(); listeners.clear(); location.hash='#/decision';
 Object.assign(globalThis,{window:{scrollTo:()=>{}},document:{title:'',querySelector:()=>null},fetch:async()=>new Response('{}',{status:503})});
 const request={contract_version:'test',model_version:'test',plan:{site_id:'s',plan_id:'p',version:1,source_version:'v'},scenario:{site_id:'s',plan_id:'p',scenario_id:'x',version:1,plan_version:1},budget:{},finance:{}};
 const raw=reviewState.saveInputs({case:'synthetic',restoreA:request,restoreB:request,decision:'hold',note:'memo',decisionBasis:request});
 const live:any={session:{session_id:'s1',event_version:1,view:{mode:'mock',source_state:'ready',mapping:{site_id:'s'},snapshot_id:'snapshot',source:{source_version:'v',records:[]}}},pair:null,lastRun:null,baseline:request,screeningTemplate:null,needsRefresh:false,decisionInherited:false};
 let props:any; function Review(p:any){props=p; return <div />}; let r:any;
 await act(async()=>{r=create(<WorkspaceShell><PipelineWorkspace Review={Review}/></WorkspaceShell>)});
 const originalSet=sessionStorage.setItem; (sessionStorage as any).setItem=(key:string,value:string)=>{if(key===PIPELINE_KEY) throw Error('quota'); originalSet(key,value)};
 let saved:boolean=false; await act(async()=>{saved=props.onCapture(live,raw,'candidate')}); assert.equal(saved,false); assert.equal(props.proposalId,undefined);
 (sessionStorage as any).setItem=originalSet;
 await act(async()=>{saved=props.onCapture(live,raw,'candidate')}); assert.equal(saved,true); assert.ok(props.proposalId); assert.equal(props.liveReview,live);
 const registry=JSON.parse(data.get(PIPELINE_KEY)!); assert.equal(registry.activeId,props.proposalId); assert.equal(registry.cases[0].identity,null);
 assert.equal(typeof props.retainLiveReview,'function'); const retained={...live,needsRefresh:true}; props.retainLiveReview(retained);
 await act(async()=>{r.unmount()});
});


test('reverse navigation and unmount cancel the server operation as well as its transport', async () => {
 const original = reviewState.currentResult;
 (reviewState as any).currentResult = () => ({});
 const cancellations: string[] = []; let signal: AbortSignal | undefined;
 const baseline = {run_id:'run-cancel'};
 const api = {
  reverseBaseline: async () => ({baseline, rows:[{id:'a',units:1,value:'100'}],variables:{},
    current:{metrics:{closing_cash:'0'}},coverage:'complete',provenance:{}}),
  reverse: async (_s:any, _b:any, id:string, action:string, _q:any, supplied?:AbortSignal) => {
    if(action==='cancel') {cancellations.push(id); return {status:'cancelled'}}
    assert.equal(_q.lower,'100'); assert.equal(_q.upper,'101'); assert.equal(_q.step,'1');
    signal=supplied;
    return new Promise((_resolve,reject) => supplied?.addEventListener('abort',()=>reject(new Error('aborted'))));
  }
 } as any;
 try {
  for(const exit of ['navigation','unmount']) {
   data.clear(); listeners.clear(); location.hash='#/reverse'; let renderer:any;
   await act(async()=>{renderer=create(<ReverseUnderwriting api={api} session={session(1)} onAlternative={async()=>{}}/>); await Promise.resolve()});
   const numeric=renderer.root.findAllByType(GroupedNumberInput).filter((i:any)=>i.props.name?.startsWith('reverse-'));
   await act(async()=>{numeric[0].props.onRawChange('0.000001')});
   await act(async()=>{renderer.root.findAllByType(GroupedNumberInput).filter((i:any)=>i.props.name?.startsWith('reverse-'))[1].props.onRawChange('0.00000101')});
   await act(async()=>{renderer.root.findAllByType('button').find((b:any)=>b.children.includes('투자조건 계산')).props.onClick(); await Promise.resolve()});
   assert.equal(signal?.aborted,false);
   if(exit==='navigation') {
    await act(async()=>{location.hash='#/finance'; for(const cb of [...listeners]) cb(); await Promise.resolve()});
    assert.equal(renderer.root.findAllByType('button').some((b:any)=>b.children.includes('역산 취소')),false);
    await act(async()=>renderer.unmount());
   } else await act(async()=>renderer.unmount());
   assert.equal(signal?.aborted,true);
  }
  assert.equal(cancellations.length,2);
 } finally {(reviewState as any).currentResult=original}
});

 test('automatic reverse grid stays within requested bounds and existing uniform-grid contract',()=>{
 assert.deepEqual(automaticReverseGrid({lower:'100',upper:'101'}),{lower:'100',upper:'101',step:'1'});
 assert.deepEqual(automaticReverseGrid({lower:'0',upper:'0'}),{lower:'0',upper:'0',step:'1'});
 assert.deepEqual(automaticReverseGrid({lower:'2133920',upper:'3200881'}),{lower:'2133920',upper:'3200820',step:'10669'});
 assert.equal(automaticReverseGrid({lower:'200',upper:'100'}),null);
 assert.equal(automaticReverseGrid({lower:'',upper:'100'}),null);
 });
