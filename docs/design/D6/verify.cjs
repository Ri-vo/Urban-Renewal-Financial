const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
let passed=[];
function test(name,fn){fn();passed.push(name)}
function el(){return {value:'',checked:false,hidden:false,textContent:'',innerHTML:'',dataset:{},children:[],className:'',classList:{add(){},remove(){}},focus(){this.focused=true},showModal(){this.open=true},close(){this.open=false},addEventListener(){},append(x){this.children.push(x)},querySelector(){return el()},insertAdjacentHTML(_,s){this.innerHTML+=s}}}
function harness(file){const html=fs.readFileSync(file,'utf8'),elements={},cols=[],checks=['A','B','C'].map(s=>({...el(),checked:true,dataset:{site:s}}));let summaryRemoved=false;const doc={activeElement:el(),body:{className:''},getElementById(id){return elements[id]??=el()},createElement:el,querySelector(s){if(s==='.summary')return {remove(){summaryRemoved=true}};return el()},querySelectorAll(s){return s==='[data-site]'?checks:s==='[data-col]'?cols:s==='.deal'?elements.records?.children??[]:[]}};for(const m of html.matchAll(/id="([^"]+)"/g))elements[m[1]]=el();const context=vm.createContext({document:doc,innerWidth:1440,location:{},console});for(const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g))vm.runInContext(m[1],context);return {html,context,elements,checks,run(s){return vm.runInContext(s,context)},summaryRemoved:()=>summaryRemoved}}
const root=__dirname;
const variant=process.argv[2]??'a';
assert.ok(['a','b'].includes(variant),'variant must be a or b');
const h6=harness(root+'/'+variant+'.html');h6.elements.condition.value='normal';
test('D6 separates original failures and legal absence',()=>{for(const s of ['404','denied','unknown']){h6.elements.condition.value=s;h6.run('showState()');assert.ok(h6.elements['state-reason'].textContent.length>15)}assert.match(h6.html,/법적 적용값/)});
test('D6 stale and retired hide past numeric observation',()=>{for(const s of ['stale','retired']){h6.elements.condition.value=s;h6.run('showState()');assert.match(h6.elements['doc-value'].textContent,/수치 숨김/);assert.doesNotMatch(h6.elements['doc-value'].textContent,/50/)} });
test('D6 explicit zero is distinct from legal null',()=>{h6.elements.condition.value='zero';h6.run('showState()');assert.match(h6.elements['doc-value'].textContent,/0%/);assert.match(h6.html,/null \/ 0% 아님/)});
test('D6 return preserves named entry context',()=>{h6.elements.context.value='Decision Brief';h6.run('returnContext()');assert.match(h6.elements['return-status'].textContent,/Decision Brief 복귀 경계/)});

console.log(JSON.stringify({level:'Node VM + DOM model; not browser/user observation',variant,passed:passed.length,tests:passed},null,2));
