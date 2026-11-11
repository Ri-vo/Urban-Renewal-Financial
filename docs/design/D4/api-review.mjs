import { axes, createReviewController, fieldText, selectable } from './review-api.mjs';
export function mountReviewUI({ document, createController = createReviewController }) {
const $ = id => document.getElementById(id);
const axisNames = ['후보 목록', '공식 식별', '공간', '행정 판본', '법적 적용', '금융 입력', '가정 시나리오'];
const node = (name, text, className) => { const element = document.createElement(name); if (text != null) element.textContent = text; if (className) element.className = className; return element; };
const valueOf = (site, name) => site?.fields[name]?.value;
const siteName = site => typeof valueOf(site, 'site_name') === 'string' ? valueOf(site, 'site_name') : site.site_id;
const addFact = (dl, label, text) => { const row = node('div'); row.append(node('dt', label), node('dd', text)); dl.append(row); };
let query = '', context = '', lastFocus = null;
const controller = createController({ onChange: render });

function render(state) {
  const key = [state.source?.snapshot_id ?? '', state.selected ?? '', state.fallback].join(':');
  if (key !== context) {
    context = key; $('confirm').checked = false;
    if ($('evidence').open) $('evidence').close();
    $('evidence-content').replaceChildren();
  }
  const source = state.source;
  const all = selectable(source) ? source.records : [];
  const visible = all.filter(site => (siteName(site) + String(valueOf(site, 'district') ?? '')).includes(query));
  const site = visible.find(item => item.site_id === state.selected);
  $('list').replaceChildren(); $('detail').replaceChildren(); $('claims').replaceChildren();
  $('fallback').hidden = state.loading || state.fallback || !selectable(state.inspection?.response.fallback);
  $('source-context').textContent = source ? `${source.mode} / ${source.state} · snapshot ${source.snapshot_id} · 원천 ${source.source_version} · 조회상태 ${source.freshness.retrieval} / 기준일상태 ${source.freshness.reference}` : '';
  $('count').textContent = state.loading || !source || source.records === null ? '건수 미산정' : `현재 응답 ${source.records.length}건 / 검색 ${visible.length}건`;
  $('status').textContent = state.loading ? '서버 응답 확인 중 · 이전 Claim/수치 숨김' : state.error ? `연결/검증 실패 · ${state.error}${state.uncertainCreation ? ' · 생성 응답이 확정되지 않았습니다. 자동 재시도하지 않습니다.' : ''}` : !source ? '조회 전 · 이전 선택/결과 없음' : source.state === 'empty' ? '조회 정상 완료 · 결과 0건 · 검색 조건/지원 자료를 확인하세요.' : !selectable(source) ? `${source.state} · 이번 원천에서 선택할 수 없습니다. 0건 또는 제공 범위 밖으로 단정하지 않습니다.` : state.fallback ? `원 조회 ${state.inspection.response.state} · 명시 선택한 Recorded 자료 / 현재 Live 아님` : `${source.mode} · ${state.inspection.simulated ? '서버 합성 상태 시험' : source.mode === 'recorded' ? '저장된 관찰 자료 · 원래 기준일/수집일 확인' : '합성 자료'} · 법적 적용 미판정`;
  if (!state.loading) for (const row of visible) {
    const button = node('button', null, 'candidate' + (row.site_id === state.selected ? ' selected' : ''));
    button.type = 'button'; button.setAttribute('aria-pressed', String(row.site_id === state.selected));
    button.append(node('strong', siteName(row)), node('div', row.site_id, 'sub'), node('div', '공식 식별·공간·판본은 독립 미확인', 'sub'));
    button.addEventListener('click', async () => {
      await controller.select(row.site_id);
      const current = controller.state;
      if (current.selected === row.site_id && current.source?.snapshot_id === source.snapshot_id && !current.loading) $('detail').focus();
    });
    $('list').append(button);
  }
  if (!visible.length || state.loading) $('list').append(node('p', state.loading ? '불러오는 중' : source && source.records !== null ? '현재 표시할 후보 없음' : '이번 조회 결과 없음', 'empty'));
  if (site && !state.loading) {
    $('detail').append(node('div', site.site_id, 'selected-title'), node('h2', siteName(site)));
    const dl = node('dl', null, 'facts');
    addFact(dl, '원천 ID', site.site_id + ' · 공식 ID 확인 아님');
    addFact(dl, '대상 판본', site.version);
    addFact(dl, '문서 면적', fieldText(site.fields.legal_site_area_m2));
    addFact(dl, '공식 경계', '미확인 · 임의 좌표/Polygon 미표시');
    addFact(dl, '법적 적용', '미판정 · Rule OFF');
    $('detail').append(dl);
    const evidence = node('button', '필드 근거·기준일·수집일 확인'); evidence.addEventListener('click', () => openEvidence(site)); $('detail').append(evidence);
  } else $('detail').append(node('h2', '현재 선택 상세 없음'), node('p', '이전 후보·수치를 이번 결과처럼 표시하지 않습니다.'));
  if (state.session && site && !state.loading) {
    const claim = state.session.view.claim_boundary;
    $('claims').append(node('p', `서버 연결 ${state.session.session_id} · ${claim.mode} · 사용권 ${claim.usage_rights} · Rule OFF`, 'notice'));
    const dl = node('dl', null, 'facts');
    axes.forEach((key, i) => { const axis = claim.axes[key]; addFact(dl, axisNames[i], `${axis.state} / ${axis.reason} · ${axis.next_action}`); });
    $('claims').append(dl);
  } else $('claims').append(node('p', 'Claim 미연결 또는 응답 재검증 중 · 기존 Claim/법적 수치 복원 없음'));
  $('connect').disabled = state.loading || !site || !$('confirm').checked || !!state.session;
}

function openEvidence(site) {
  lastFocus = document.activeElement; $('evidence-content').replaceChildren();
  for (const [name, field] of Object.entries(site.fields)) {
    const dl = node('dl', null, 'facts');
    addFact(dl, name, field.value == null ? '미확인 · 0 아님' : typeof field.value === 'string' ? field.value : JSON.stringify(field.value));
    const ev = field.evidence;
    for (const key of ['status', 'reference_date', 'retrieved_at', 'unit', 'spatial_scope', 'source_version']) addFact(dl, key, ev[key] ?? '미확인');
    try {
      const url = new URL(ev.source_url);
      if (['https:', 'http:'].includes(url.protocol)) { const link = node('a', '원출처 참조 · 개별 인가 원문 확보를 뜻하지 않음'); link.href = url.href; link.target = '_blank'; link.rel = 'noopener noreferrer'; dl.append(link); }
    } catch { dl.append(node('p', '원문/출처 링크 미확보')); }
    $('evidence-content').append(dl);
  }
  $('evidence').showModal();
}
$('close-evidence').addEventListener('click', () => $('evidence').close());
$('evidence').addEventListener('close', () => (lastFocus?.isConnected ? lastFocus : $('detail')).focus());
$('load').addEventListener('click', () => { query = ''; $('search').value = ''; void controller.inspect($('case').value); });
$('case').addEventListener('change', () => { query = ''; $('search').value = ''; void controller.dispose(); });
$('fallback').addEventListener('click', () => { void controller.useFallback(); });
$('design').addEventListener('change', () => { document.body.className = $('design').value; });
$('search-form').addEventListener('submit', async event => {
  event.preventDefault(); query = $('search').value;
  const state = controller.state;
  if (state.selected && !state.source.records.some(site => site.site_id === state.selected && (siteName(site) + String(valueOf(site, 'district') ?? '')).includes(query))) await controller.clearSelection();
  else render(state);
});
$('confirm').addEventListener('change', () => render(controller.state));
$('connect').addEventListener('click', () => { void controller.connect($('confirm').checked); });
render(controller.state);
return controller;
}
if (typeof document !== 'undefined') mountReviewUI({ document });
