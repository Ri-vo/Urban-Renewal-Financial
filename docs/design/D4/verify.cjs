const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
let passed=[];
function test(name,fn){fn();passed.push(name)}
function el(){return {value:'',checked:false,hidden:false,textContent:'',innerHTML:'',dataset:{},children:[],className:'',classList:{add(){},remove(){}},focus(){},showModal(){this.open=true},close(){this.open=false},addEventListener(){},append(x){this.children.push(x)},querySelector(){return el()},insertAdjacentHTML(_,s){this.innerHTML+=s}}}
function harness(file){const html=fs.readFileSync(file,'utf8'),elements={},cols=[],checks=['A','B','C'].map(s=>({...el(),checked:true,dataset:{site:s}}));let summaryRemoved=false;const doc={activeElement:el(),body:{className:''},getElementById(id){return elements[id]??=el()},createElement:el,querySelector(s){if(s==='.summary')return {remove(){summaryRemoved=true}};return el()},querySelectorAll(s){return s==='[data-site]'?checks:s==='[data-col]'?cols:s==='.deal'?elements.records?.children??[]:[]}};for(const m of html.matchAll(/id="([^"]+)"/g))elements[m[1]]=el();const context=vm.createContext({document:doc,innerWidth:1440,location:{},console});for(const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g))vm.runInContext(m[1],context);return {html,context,elements,checks,run(s){return vm.runInContext(s,context)},summaryRemoved:()=>summaryRemoved}}
const root=__dirname;
const h4=harness(root+'/prototype-v0.5.html');
test('D4 four synthetic fixtures include valid zero',()=>{assert.equal(h4.run('sites.length'),4);assert.equal(h4.run('sites[3].value'),'0 ㎡')});
test('D4 null is not converted to zero',()=>{assert.match(h4.run("selected=2;state='normal';inspector()"),/미확인 — 0 아님/)});
test('D4 zero survives display',()=>{assert.match(h4.run("selected=3;state='normal';inspector()"),/0 ㎡/)});
test('D4 failure/loading/empty hide previous selected value',()=>{for(const s of ['loading','empty','error','outside']){const out=h4.run(`selected=0;state='${s}';inspector()`);assert.match(out,/선택 상세 없음/);assert.doesNotMatch(out,/24,800/)} });
test('D4 search with no matches hides previous inspector',()=>{assert.match(h4.run("state='normal';query='no-match';inspector()"),/선택 상세 없음/)});
test('D4 failed query hides summary',()=>{h4.run("state='error';render()");assert.equal(h4.summaryRemoved(),true)});
test('D4 stale does not redisplay former area',()=>{const out=h4.run("query='';state='stale';selected=0;inspector()");assert.match(out,/이전 값 숨김/);assert.doesNotMatch(out,/24,800/)});

console.log(JSON.stringify({level:'Node VM + DOM model; not browser/user observation',passed:passed.length,tests:passed},null,2));
