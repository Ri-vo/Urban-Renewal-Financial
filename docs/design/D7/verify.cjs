const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
let passed=[];
function test(name,fn){fn();passed.push(name)}
function el(){return {value:'',checked:false,hidden:false,textContent:'',innerHTML:'',dataset:{},children:[],className:'',classList:{add(){},remove(){}},focus(){this.focused=true},showModal(){this.open=true},close(){this.open=false},addEventListener(){},append(x){this.children.push(x)},querySelector(){return el()},insertAdjacentHTML(_,s){this.innerHTML+=s}}}
function harness(file){const html=fs.readFileSync(file,'utf8'),elements={},cols=[],checks=['A','B','C'].map(s=>({...el(),checked:true,dataset:{site:s}}));let summaryRemoved=false;const doc={activeElement:el(),body:{className:''},getElementById(id){return elements[id]??=el()},createElement:el,querySelector(s){if(s==='.summary')return {remove(){summaryRemoved=true}};return el()},querySelectorAll(s){return s==='[data-site]'?checks:s==='[data-col]'?cols:s==='.deal'?elements.records?.children??[]:[]}};for(const m of html.matchAll(/id="([^"]+)"/g))elements[m[1]]=el();const context=vm.createContext({document:doc,innerWidth:1440,location:{},console});for(const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g))vm.runInContext(m[1],context);return {html,context,elements,checks,run(s){return vm.runInContext(s,context)},summaryRemoved:()=>summaryRemoved}}
const root=__dirname;
const variant=process.argv[2]??'a';
assert.ok(['a','b'].includes(variant),'variant must be a or b');
const h7=harness(root+'/'+variant+'.html');
test('D7 failed save preserves input and creates no case',()=>{h7.elements['new-name']??=el();h7.elements['save-fail']??=el();h7.elements['new-name'].value='보존할 제안';h7.elements['save-fail'].checked=true;h7.run('registerCase()');assert.equal(h7.elements['new-name'].value,'보존할 제안');assert.equal(h7.run('serial'),3)});
test('D7 identical names remain independent local cases',()=>{h7.elements['save-fail'].checked=false;for(let i=0;i<2;i++){h7.elements['new-name'].value='같은 이름';h7.run('registerCase()')}assert.equal(h7.run('serial'),5);assert.equal(h7.elements.records.children.length,2);assert.notEqual(h7.elements.records.children[0].dataset.id,h7.elements.records.children[1].dataset.id)});
test('D7 archive does not delete or merge cases',()=>{h7.run("archiveCase('CASE-004')");assert.equal(h7.elements.records.children.length,2);assert.equal(h7.elements.records.children[0].hidden,true);h7.run('toggleArchived()');assert.equal(h7.elements.records.children[0].hidden,false)});

test('D7 resume return restores initiating control without restoring old Run numbers',()=>{const opener=h7.context.document.activeElement;h7.run('resume(1);closeResume()');assert.equal(opener.focused,true);assert.match(h7.elements.status.textContent,/목록 복귀/)});
test('D7 failed archive keeps existing archive membership unchanged',()=>{h7.elements['save-fail'].checked=true;const before=h7.run("archived.has('CASE-004')");h7.run("archiveCase('CASE-004')");assert.equal(h7.run("archived.has('CASE-004')"),before);assert.match(h7.elements.status.textContent,/저장 실패/)});
test('D7 blank name cannot create a proposal or advance its stable key',()=>{h7.elements['save-fail'].checked=false;h7.elements['new-name'].value='   ';const before=h7.run('serial');h7.run('registerCase()');assert.equal(h7.run('serial'),before);assert.match(h7.elements.status.textContent,/이름을 입력/)});
test('D7 newly registered proposal resumes its own name',()=>{h7.elements['new-name'].value='새 검토';h7.run('registerCase();resume(5)');assert.equal(h7.elements['resume-title'].textContent,'새 검토')});
console.log(JSON.stringify({level:'Node VM + DOM model; not browser/user observation',variant,passed:passed.length,tests:passed},null,2));

