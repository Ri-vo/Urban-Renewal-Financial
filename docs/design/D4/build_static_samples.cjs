// Exports VM-produced state HTML for print-renderer review. Never a browser replay.
const fs = require('node:fs'), vm = require('node:vm'), path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, 'prototype-v0.7.html'), 'utf8');
const output = path.join(__dirname, 'samples'); fs.mkdirSync(output, { recursive: true });
const cases = [
  ...[390, 768, 1440].flatMap(width => ['atlas', 'screen'].map(page => ({ name: `${page}-normal-${width}`, page, width, state: 'normal', selected: 0, detail: false }))),
  { name: 'atlas-detail-390', page: 'atlas', width: 390, state: 'normal', selected: 0, detail: true },
  ...['loading', 'error', 'empty', 'stale'].map(state => ({ name: `screen-${state}-390`, page: 'screen', width: 390, state, selected: 0 })),
  { name: 'screen-unknown-390', page: 'screen', width: 390, state: 'normal', selected: 2 },
  { name: 'screen-zero-390', page: 'screen', width: 390, state: 'normal', selected: 3 },
];
function resolveWidth(css, width) {
  // Only this artifact's two explicit max-width rules, applied for print export.
  return css.split(/(?=@media\(max-width:)/).map(part => {
    if (!part.startsWith('@media')) return part;
    const match = /^@media\(max-width:(\d+)px\)\{/.exec(part);
    if (!match) throw Error('unsupported media rule');
    let depth = 1, end = match[0].length;
    for (; end < part.length && depth; end++) { if (part[end] === '{') depth++; if (part[end] === '}') depth--; }
    if (depth) throw Error('unbalanced CSS');
    return (width <= Number(match[1]) ? part.slice(match[0].length, end - 1) : '') + part.slice(end);
  }).join('');
}
for (const item of cases) {
  const elements = {}, el = () => ({ value: '', innerHTML: '', className: '', open: false, focus() {}, addEventListener() {}, close() { this.open = false; }, insertAdjacentHTML(_, s) { this.innerHTML += s; } });
  for (const [, id] of source.matchAll(/id="([^"]+)"/g)) elements[id] = el();
  elements.design.value = 'a';
  const document = { body: {}, getElementById: id => elements[id] ??= el(), querySelector: () => el() };
  const context = vm.createContext({ document, innerWidth: item.width });
  for (const [, script] of source.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(script, context);
  vm.runInContext(`page=${JSON.stringify(item.page)};state=${JSON.stringify(item.state)};selected=${item.selected};detail=${!!item.detail};render()`, context);
  const css = resolveWidth(source.match(/<style>([\s\S]*?)<\/style>/)[1], item.width);
  let body = source.slice(source.indexOf('<a class="skip"'), source.indexOf('<script>'));
  body = body.replace('<main id="main" tabindex="-1"></main>', `<main id="main" tabindex="-1">${elements.main.innerHTML}</main>`);
  const html = `<!doctype html><html lang="ko"><meta charset="utf-8"><title>${item.name} · static state</title><style>${css}\n@page{size:${item.width}px 6000px;margin:0}dialog{display:none} [hidden]{display:none}</style><body class="a">${body}</body></html>`;
  fs.writeFileSync(path.join(output, item.name + '.html'), html);
}
fs.writeFileSync(path.join(output, 'manifest.json'), JSON.stringify({ level: 'VM state HTML + explicitly resolved width CSS; not browser evidence', cases }, null, 2) + '\n');
console.log(`Exported ${cases.length} labelled static states`);
