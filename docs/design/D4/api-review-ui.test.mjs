// Event/DOM model regression tests, not browser, layout or assistive-technology evidence.
import assert from 'node:assert/strict';
import test from 'node:test';
import { mountReviewUI } from './api-review.mjs';

function harness() {
  const elements = new Map();
  const document = { activeElement: null, body: {}, getElementById: id => elements.get(id), createElement: tag => element(tag) };
  function element(tag = 'div') {
    return {
      tag, children: [], listeners: {}, isConnected: true, checked: false, open: false,
      value: '', hidden: false, disabled: false, textContent: '',
      append(...items) { this.children.push(...items); },
      replaceChildren(...items) {
        const detach = child => { child.isConnected = false; child.children?.forEach(detach); };
        this.children.forEach(detach); this.children = items;
      },
      setAttribute(name, value) { this[name] = value; },
      addEventListener(name, callback) { (this.listeners[name] ??= []).push(callback); },
      async emit(name) { for (const callback of this.listeners[name] ?? []) await callback({ preventDefault() {} }); },
      focus() { document.activeElement = this; this.focusCount = (this.focusCount ?? 0) + 1; },
      showModal() { this.open = true; },
      close() { this.open = false; for (const callback of this.listeners.close ?? []) callback(); },
    };
  }
  for (const id of ['confirm', 'fallback', 'source-context', 'count', 'status', 'list', 'detail', 'claims', 'connect', 'evidence', 'evidence-content', 'close-evidence', 'load', 'case', 'design', 'search-form', 'search']) elements.set(id, element());
  let notify;
  const controller = {
    state: { loading: false, error: null, source: null, inspection: null, selected: null, session: null, fallback: false },
    set(patch) { this.state = { ...this.state, ...patch }; notify(this.state); },
    async select(selected) { this.set({ selected }); },
    async clearSelection() { this.set({ selected: null, session: null }); },
    async connect(confirmed) { this.lastConfirmation = confirmed; },
  };
  mountReviewUI({ document, createController: ({ onChange }) => { notify = onChange; return controller; } });
  const field = value => ({ value, evidence: { status: 'unknown', unit: null, source_url: null } });
  const records = ['A', 'B'].map(site_id => ({ site_id, version: 'v1', fields: { site_name: field(site_id), legal_site_area_m2: field(null) } }));
  const source = { mode: 'mock', state: 'ready', snapshot_id: 'snapshot-A', source_version: 'v1', freshness: { retrieval: 'current', reference: 'unknown' }, records };
  const inspection = { simulated: true, response: source };
  const ready = () => controller.set({ source, inspection, loading: false, selected: 'A', session: null });
  const $ = id => elements.get(id);
  const text = node => [node.textContent, ...node.children.map(text)].join(' ');
  return { $, controller, document, source, inspection, ready, text };
}

test('switching source context closes and clears the previous evidence dialog and confirmation', async () => {
  const h = harness(); h.ready();
  const opener = h.$('detail').children.at(-1); opener.focus(); await opener.emit('click');
  assert.equal(h.$('evidence').open, true); assert.ok(h.$('evidence-content').children.length);
  h.$('confirm').checked = true;
  h.controller.set({ source: null, inspection: null, selected: null, loading: true });
  assert.equal(h.$('evidence').open, false); assert.equal(h.$('evidence-content').children.length, 0);
  assert.equal(h.$('confirm').checked, false); assert.equal(h.$('connect').disabled, true);
});

test('search mismatch retires selection and leaves no old details or evidence', async () => {
  const h = harness(); h.ready();
  await h.$('detail').children.at(-1).emit('click');
  h.$('search').value = 'no match'; await h.$('search-form').emit('submit');
  assert.equal(h.controller.state.selected, null); assert.equal(h.$('evidence').open, false);
  assert.match(h.text(h.$('detail')), /현재 선택 상세 없음/);
  assert.equal(h.$('connect').disabled, true);
});

test('closing unchanged evidence returns focus to its connected opener', async () => {
  const h = harness(); h.ready();
  const opener = h.$('detail').children.at(-1); opener.focus(); await opener.emit('click');
  await h.$('close-evidence').emit('click'); assert.equal(h.document.activeElement, opener);
});

test('an obsolete pending selection cannot move focus into a newer source detail', async () => {
  const h = harness(); h.controller.set({ source: h.source, inspection: h.inspection });
  let finish; h.controller.select = async selected => { h.controller.set({ selected }); await new Promise(resolve => { finish = resolve; }); };
  const selecting = h.$('list').children[0].emit('click');
  h.controller.set({ source: { ...h.source, snapshot_id: 'snapshot-B' }, selected: null });
  const before = h.$('detail').focusCount ?? 0; finish(); await selecting;
  assert.equal(h.$('detail').focusCount ?? 0, before);
});

test('successful current selection still moves focus to detail', async () => {
  const h = harness(); h.controller.set({ source: h.source, inspection: h.inspection });
  await h.$('list').children[0].emit('click'); assert.equal(h.document.activeElement, h.$('detail'));
});

test('connection requires fresh confirmation and a visible selected candidate', async () => {
  const h = harness(); h.ready(); assert.equal(h.$('connect').disabled, true);
  h.$('confirm').checked = true; await h.$('confirm').emit('change');
  assert.equal(h.$('connect').disabled, false);
  await h.$('connect').emit('click'); assert.equal(h.controller.lastConfirmation, true);
  h.controller.set({ selected: 'B' }); assert.equal(h.$('confirm').checked, false);
  assert.equal(h.$('connect').disabled, true);
});

test('evidence uses text nodes and rejects executable source links', async () => {
  const h = harness(); h.source.records[0].fields.site_name.value = '<img src=x onerror=alert(1)>';
  h.source.records[0].fields.site_name.evidence.source_url = 'javascript:alert(1)'; h.ready();
  await h.$('detail').children.at(-1).emit('click');
  const nodes = parent => [parent, ...parent.children.flatMap(nodes)];
  assert.equal(nodes(h.$('evidence-content')).filter(node => node.tag === 'a').length, 0);
  assert.match(h.text(h.$('evidence-content')), /<img src=x onerror=alert\(1\)>/);
});
