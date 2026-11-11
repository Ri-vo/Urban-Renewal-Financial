const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
let passed=[];
function test(name,fn){fn();passed.push(name)}
function el(){return {value:'',checked:false,hidden:false,textContent:'',innerHTML:'',dataset:{},children:[],className:'',classList:{add(){},remove(){}},focus(){this.focused=true},showModal(){this.open=true},close(){this.open=false},addEventListener(){},append(x){this.children.push(x)},querySelector(){return el()},insertAdjacentHTML(_,s){this.innerHTML+=s}}}
function harness(file){const html=fs.readFileSync(file,'utf8'),elements={},cols=[],checks=['A','B','C'].map(s=>({...el(),checked:true,dataset:{site:s}}));let summaryRemoved=false;const doc={activeElement:el(),body:{className:''},getElementById(id){return elements[id]??=el()},createElement:el,querySelector(s){if(s==='.summary')return {remove(){summaryRemoved=true}};return el()},querySelectorAll(s){return s==='[data-site]'?checks:s==='[data-col]'?cols:s==='.deal'?elements.records?.children??[]:[]}};for(const m of html.matchAll(/id="([^"]+)"/g))elements[m[1]]=el();const context=vm.createContext({document:doc,innerWidth:1440,location:{},console});for(const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g))vm.runInContext(m[1],context);return {html,context,elements,checks,run(s){return vm.runInContext(s,context)},summaryRemoved:()=>summaryRemoved}}
const root=__dirname;
const variant=process.argv[2]??'a';
assert.ok(['a','b'].includes(variant),'variant must be a or b');
const h8=harness(root+'/'+variant+'.html');h8.elements.case??=el();
test('D8 metric mismatch hides only affected numeric cell',()=>{for(const s of ['date','rights','coverage']){h8.elements.case.value=s;h8.run('renderMatrix()');assert.equal(h8.elements['c-value'].textContent,'비교 불가');assert.equal(h8.elements['a-value'].textContent,'12,000 ㎡')} });
test('D8 actual zero and unknown stay distinct',()=>{h8.elements.case.value='zero';h8.run('renderMatrix()');assert.equal(h8.elements['a-value'].textContent,'0 ㎡');assert.match(h8.html,/定義|정의\/범위·비교권리 미확인/)});
test('D8 fewer than two candidates blocks comparison',()=>{h8.checks[1].checked=false;h8.checks[2].checked=false;h8.run('selectionChanged()');assert.equal(h8.elements['matrix-panel'].hidden,true)});
test('D8 detail return keeps candidates and invalidates old numbers',()=>{h8.checks[1].checked=true;h8.checks[2].checked=true;h8.run("openSite('A');markChanged();closeSite()");assert.equal(h8.run('selected().join()'),'A,B,C');assert.equal(h8.elements.case.value,'stale');assert.equal(h8.elements['a-value'].textContent,'이전 수치 숨김')});

test('D8 detail return restores initiating cell control',()=>{const opener=h8.context.document.activeElement;h8.run("openSite('C');closeSite()");assert.equal(opener.focused,true);assert.equal(h8.run('selected().join()'),'A,B,C')});
test('D8 source failure does not collapse Unknown candidate into zero or remove its column',()=>{h8.elements.case.value='source_failure';h8.run('renderMatrix()');assert.match(h8.elements['b-source'].textContent,/원천 조회 실패 · 0건 아님/);assert.equal(h8.run('selected().join()'),'A,B,C');assert.equal(h8.elements['matrix-panel'].hidden,false)});
console.log(JSON.stringify({level:'Node VM + DOM model; not browser/user observation',variant,passed:passed.length,tests:passed},null,2));
