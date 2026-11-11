// Canonical A design-state regression; VM/DOM model, not browser acceptance.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const test = require('node:test');
const html = fs.readFileSync(__dirname + '/prototype-v0.7.html', 'utf8');
function setup() {
  const elements = {};
  const el = () => ({ value: '', innerHTML: '', className: '', open: false, focus() {},
    addEventListener() {}, showModal() { this.open = true; }, close() { this.open = false; },
    insertAdjacentHTML(_, text) { this.innerHTML += text; } });
  for (const [, id] of html.matchAll(/id="([^"]+)"/g)) elements[id] = el();
  elements.design.value = 'a';
  const document = { body: {}, activeElement: el(), getElementById: id => elements[id] ??= el(),
    querySelector: selector => selector === '.summary' ? { remove() {} } : el() };
  const context = vm.createContext({ document, innerWidth: 390 });
  for (const [, script] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(script, context);
  return { elements, run: source => vm.runInContext(source, context) };
}
test('a matching search cannot retain an excluded candidate Inspector', () => {
  const h = setup(); h.run("query='성수';selected=0;render()");
  assert.match(h.run('inspector()'), /선택 상세 없음/);
  assert.doesNotMatch(h.run('inspector()'), /24,800/);
  h.run('selectSite(2)'); assert.match(h.run('inspector()'), /성수 C/);
});
test('Screening suppresses old candidate values for every unavailable state', () => {
  for (const state of ['loading', 'empty', 'error', 'outside']) {
    const h = setup(); h.run(`page='screen';state='${state}';render()`);
    const out = h.elements.main.innerHTML;
    assert.match(out, /사전 검토 대상 없음/);
    assert.doesNotMatch(out, /24,800|상도 A|예시 문서 A/);
  }
});
test('filtered-out selection cannot expose evidence or a Finance entry', () => {
  const h = setup(); h.run("query='성수';selected=0;page='screen';render();openEvidence('finance')");
  assert.equal(h.elements.evidence.open, false);
  assert.doesNotMatch(h.elements.main.innerHTML, /가정 분석 진입 안내/);
});
test('invalidating source closes and clears old evidence', () => {
  const h = setup(); h.run('openEvidence()'); assert.equal(h.elements.evidence.open, true);
  h.run("state='error';render()");
  assert.equal(h.elements.evidence.open, false); assert.equal(h.elements['dialog-content'].innerHTML, '');
});
test('explicit zero and unknown remain independent in Screening', () => {
  const h = setup(); h.run("page='screen';selected=3;render()");
  assert.match(h.elements.main.innerHTML, /0 ㎡/);
  h.run('selected=2;render()'); assert.match(h.elements.main.innerHTML, /미확인 — 0 아님/);
});
test('stale Screening never reuses the previous area', () => {
  const h = setup(); h.run("page='screen';state='stale';selected=0;render()");
  assert.doesNotMatch(h.elements.main.innerHTML, /24,800/);
  assert.match(h.elements.main.innerHTML, /이전 값 숨김/);
});
