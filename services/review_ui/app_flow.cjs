/* Executes actual UI event handlers against Python's actual SessionStore over stdio.
 * Tiny DOM double: validates state/render content, NOT browser layout or browser E2E. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const readline=require('node:readline'),crypto=require('node:crypto');
const rl=readline.createInterface({input:process.stdin});
let pending;rl.on('line',line=>{const r=pending;pending=undefined;r(JSON.parse(line));});
function fetchRpc(path,options={}){return new Promise(resolve=>{assert.equal(pending,undefined);pending=resolve;process.stdout.write(JSON.stringify({path,options})+'\n');}).then(x=>({ok:x.status<400,status:x.status,json:async()=>x.body}));}
class Element{
 constructor(){this.children=[];this.value='';this.hidden=false;this.disabled=false;this._text='';}
 append(...children){this.children.push(...children);}
 replaceChildren(...children){this.children=children;this._text='';}
 set textContent(x){this._text=String(x);this.children=[];}
 get textContent(){return this._text+this.children.map(x=>x.textContent??String(x)).join(' ');}
}
const storage=new Map();
function load(){
 const elements=new Map();const get=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
 get('case').value='synthetic';get('sourceCase').value='mock';
 const window={};
 const c=vm.createContext({window,document:{getElementById:get,createElement:()=>new Element(),querySelectorAll:()=>[...elements.values()]},
  sessionStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v)},fetch:fetchRpc,crypto});
 vm.runInContext(fs.readFileSync(__dirname+'/state.js','utf8'),c);
 vm.runInContext(fs.readFileSync(__dirname+'/app.js','utf8'),c);
 return {get,c};
}
async function settle(ui){for(let i=0;i<1000;i++){await new Promise(r=>setTimeout(r,1));if(!vm.runInContext('busy',ui.c))return;}throw Error('UI task never settled');}
async function click(ui,id){await ui.get(id).onclick();await settle(ui);}
async function run(){
 let ui=load();await click(ui,'select');await click(ui,'calculate');
 assert.match(ui.get('finance').textContent,/192/);
 assert.match(ui.get('comparison').textContent,/562/);
 // Explicit versioned compatibility fixtures: not a claim of merged service adoption.
 vm.runInContext(`state.b.view.claim_boundary={version:H.CLAIM_VERSION,source_snapshot:state.b.view.snapshot_id,plan_version:state.b.view.request.plan.version,legal_rule_active:false,legal_threshold:null,mode:'mock',usage_rights:'unverified',axes:Object.fromEntries(H.CLAIM_AXES.map(k=>[k,{state:k==='scenario'?'limited':'unknown',reason:k==='scenario'?'scenario_only':'version_unverified',source:[],as_of:[],scope:'unverified fixture scope',next_action:'inspect source'}]))};state.b.view.finance_safety={version:H.FINANCE_SAFETY_VERSION,support:'limited',reason:'scenario_only_semantics_unverified',semantic_validation:'not_assessed',unsupported:['refundable_liability_schedule'],warnings:['cash_deficit'],distribution_eligibility:'not_assessed',actual_pf_eligibility:'not_assessed',next_action:'reconcile source'};render();`,ui.c);
 assert.match(ui.get('source').textContent,/x1-claim-boundary-1/);
 assert.match(ui.get('brief').textContent,/Model Unsupported/);
 assert.notEqual(vm.runInContext('num(null)',ui.c),vm.runInContext('num(0)',ui.c));
 assert.match(ui.get('source').textContent,/법적 미판정|version_unverified|인가판본/);
 assert.match(ui.get('source').textContent,/scenario_only|명시 가정/);
 vm.runInContext(`state.b.view.claim_boundary.source_snapshot='wrong';render();`,ui.c);
 assert.doesNotMatch(ui.get('finance').textContent,/192/);
 assert.doesNotMatch(ui.get('comparison').textContent,/562/);
 assert.doesNotMatch(ui.get('brief').textContent,/192|562/);
 vm.runInContext(`state.comparison.metrics.closing_cash.delta=987654321;render();`,ui.c);
 assert.doesNotMatch(ui.get('brief').textContent,/987,?654,?321/);
 vm.runInContext(`state.b.view.claim_boundary.source_snapshot=state.b.view.snapshot_id;state.b.view.result.status='blocked_missing_inputs';state.b.view.finance_safety.support='not_calculable';state.b.view.finance_safety.reason='refundable_amount_unsupported';render();`,ui.c);
 assert.match(ui.get('brief').textContent,/환급성 금액 미지원/);
 assert.doesNotMatch(ui.get('finance').textContent,/192/);
 vm.runInContext(`state.b.view.result.status='calculated';`,ui.c);
 vm.runInContext(`delete state.b.view.claim_boundary;delete state.b.view.finance_safety;render();`,ui.c);
 ui.get('price').value='9';ui.get('edit').onsubmit({preventDefault(){}});
 // Pending server commands must hide old finance/Brief immediately, not after response.
 assert.doesNotMatch(ui.get('finance').textContent,/192/);
 assert.doesNotMatch(ui.get('brief').textContent,/최종 현금 변화/);
 await settle(ui);
 assert.doesNotMatch(ui.get('finance').textContent,/192/);assert.match(ui.get('finance').textContent,/미산정/);
 await click(ui,'calculate');assert.match(ui.get('finance').textContent,/92/);assert.match(ui.get('comparison').textContent,/-100/);
 ui.get('decision').value='hold';ui.get('decision').onchange();
 ui.get('note').onfocus();ui.get('note').value='verify VAT';ui.get('note').oninput();ui.get('note').onchange();
 // Browser adapters may deliver a repeated change before the Undo click focuses.
 ui.get('note').onchange();
 await click(ui,'reviewUndo');assert.equal(ui.get('note').value,'');
 ui.get('note').onfocus();ui.get('note').value='terms pending';ui.get('note').oninput();ui.get('note').onchange();
 // Reload JS/document with same tab storage; result and old sessions never reappear.
 ui=load();assert.equal(ui.get('decision').value,'hold');assert.equal(ui.get('note').value,'terms pending');
 assert.doesNotMatch(ui.get('finance').textContent,/192|92/);assert.equal(ui.get('price').value,9);
 await click(ui,'restore');assert.match(ui.get('finance').textContent,/미산정/);await click(ui,'calculate');
 assert.match(ui.get('comparison').textContent,/-100/);await click(ui,'undo');
 assert.match(ui.get('finance').textContent,/미산정/);await click(ui,'calculate');assert.match(ui.get('comparison').textContent,/562/);
 ui.get('sourceCase').value='auth_error';await click(ui,'inspectSource');assert.match(ui.get('sourcePreview').textContent,/auth_error/);
 await click(ui,'fallbackSource');assert.match(ui.get('sourcePreview').textContent,/recorded/);assert.match(ui.get('sourcePreview').textContent,/auth_error/);
 ui.get('sourceCase').value='empty';await click(ui,'inspectSource');assert.match(ui.get('sourcePreview').textContent,/정상 조회 0건/);
 ui.get('sourceCase').value='recorded';await click(ui,'inspectSource');ui.get('ackAssumed').checked=true;
 await click(ui,'useSource');await click(ui,'calculate');
 assert.match(ui.get('source').textContent,/seoul:OA-22856:1081/);
 assert.match(ui.get('source').textContent,/recorded/);
 assert.match(ui.get('finance').textContent,/192/);
 ui.get('price').value='9';ui.get('edit').onsubmit({preventDefault(){}});await settle(ui);await click(ui,'calculate');
 assert.match(ui.get('comparison').textContent,/-100/);
 ui=load();assert.match(ui.get('finance').textContent,/미산정/);
 await click(ui,'restore');await click(ui,'calculate');
 assert.match(ui.get('source').textContent,/seoul:OA-22856:1081/);
 assert.match(ui.get('comparison').textContent,/-100/);
 process.stdout.write(JSON.stringify({done:true,checks:'edit,undo,recalculate,delta,note,refresh,restore,source,fallback'})+'\n');
 rl.close();
}
const watchdog=setTimeout(()=>{process.stderr.write('frontend harness timeout');process.exit(2);},20000);
run().then(()=>clearTimeout(watchdog)).catch(e=>{process.stderr.write(e.stack);process.exit(1);});
