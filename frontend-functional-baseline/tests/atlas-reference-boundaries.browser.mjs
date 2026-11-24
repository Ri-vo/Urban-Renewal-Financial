import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';
const { chromium } = await import(pathToFileURL(process.env.ATLAS_PLAYWRIGHT).href);
const bridge = spawn('python', ['-u', '-m', 'tests.atlas_parcel_fixture', 'stdio', '18767'], { stdio: ['pipe', 'pipe', 'inherit'] });
const lines = createInterface({ input: bridge.stdout })[Symbol.asyncIterator](); let queue = Promise.resolve();
function exchange(path) { const p = queue.then(async () => { bridge.stdin.write(JSON.stringify(path) + '\n'); return JSON.parse((await lines.next()).value); }); queue = p.then(() => {}, () => {}); return p; }
const catalog = JSON.parse(Buffer.from((await exchange('/api/atlas/catalog?page_size=20')).body, 'base64'));
const ids = catalog.records.slice(0, 2).map(r => r.catalog_id);
const square = (x, id, linked) => ({ type: 'Feature', properties: { boundary_id: id, linked_site_id: linked }, geometry: { type:'Polygon', coordinates:[[[x,37.50345],[x+0.00018,37.50345],[x+0.00018,37.50363],[x,37.50363],[x,37.50345]]] } });
const fixture = { type:'FeatureCollection', state:'ok', coverage:'fixture', source:'synthetic fixture', reference_date:null, limitations:['not real data'], features:[square(126.8578,'a',ids[0]),square(126.85815,'b',ids[1])] };
let boundaryRequests = 0;
const browser = await chromium.launch({ executablePath: process.env.ATLAS_CHROMIUM, args:['--enable-unsafe-swiftshader','--use-angle=swiftshader','--disable-gpu-sandbox'] });
try {
  const page = await browser.newPage({ viewport:{width:1440,height:1200} });
  await page.route('http://127.0.0.1:18767/**', async route => { const u = new URL(route.request().url());
    if (u.pathname === '/api/atlas/catalog' && u.searchParams.get('q') === 'failure-test') return route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'catalog_unavailable'})});
    if (u.pathname === '/api/atlas/redevelopment-boundaries') { boundaryRequests++; return route.fulfill({status:200, contentType:'application/json',body:JSON.stringify(fixture)}); }
    const r = await exchange(u.pathname + u.search); return route.fulfill({ status:r.status, headers:r.headers, body:Buffer.from(r.body,'base64') }); });
  await page.goto('http://127.0.0.1:18767/#/atlas');
  const entry=page.getByRole('button',{name:'후보를 새로 찾기'}); if(await entry.isVisible()) await entry.click();
  await page.getByText('전국 정비사업 카탈로그 검색 · 읽기 전용').click();
  const panel=page.locator('details').filter({has:page.getByText('전국 정비사업 카탈로그 검색 · 읽기 전용')}).first();
  await panel.getByRole('button',{name:'전국 검색'}).click(); await panel.getByText(/총 1566건/).waitFor();
  const map=page.getByRole('region',{name:'Atlas 지적 필지 지도'}); const canvas=map.locator('canvas.maplibregl-canvas');
  await map.getByText(/정비구역 참고 경계 · 참고 자료 · 2건/).waitFor();
  await panel.locator('ul button').nth(0).click(); await panel.getByText(/화면 내 참고 경계 연결/).waitFor();
  await page.waitForTimeout(500); const first=await canvas.screenshot();
  await panel.locator('ul button').nth(1).click(); await page.waitForTimeout(500); const second=await canvas.screenshot();
  assert.notDeepEqual(first,second,'selection changes reference outline');
  await panel.locator('ul button').nth(2).click(); await panel.getByText(/지도 참고 경계 연결 미확인/).waitFor();
  const requestsBefore=boundaryRequests;
  await panel.getByRole('button',{name:'다음'}).click(); await panel.getByText('2 페이지').waitFor();
  assert.equal(boundaryRequests,requestsBefore,'pagination does not reload reference viewport');
  await page.getByLabel('시도',{exact:true}).fill('경기도'); await panel.getByRole('button',{name:'전국 검색'}).click();
  await panel.getByText(/총 241건/).waitFor(); await panel.locator('ul button').first().click();
  assert.match(await panel.getByRole('region',{name:'전국 카탈로그 후보 상세'}).innerText(),/경기도/);
  assert.equal(boundaryRequests,requestsBefore,'filter does not reload reference viewport');
  await page.getByLabel('사업명 또는 지역').fill('no-such-zzzz'); await panel.getByRole('button',{name:'전국 검색'}).click(); await panel.getByText('검색 결과 없음').waitFor();
  await page.getByLabel('사업명 또는 지역').fill('failure-test'); await panel.getByRole('button',{name:'전국 검색'}).click(); await panel.getByText('전국 자료를 불러올 수 없습니다.').waitFor();
  assert.equal(fixture.features.length,2); assert.equal(boundaryRequests,requestsBefore);
  console.log('PASS two synthetic boundaries, highlight selection, unlinked candidate, pagination/filter independence, non-Seoul search and empty results');
} finally { await browser.close(); bridge.kill(); }
