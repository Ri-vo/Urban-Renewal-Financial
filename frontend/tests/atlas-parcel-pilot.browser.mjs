import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';

const { chromium } = await import(pathToFileURL(process.env.ATLAS_PLAYWRIGHT).href);
const base = 'http://127.0.0.1:18767';
const endpoint = url => url.startsWith(base + '/api/atlas/parcels?');
const browser = await chromium.launch({
  executablePath: process.env.ATLAS_CHROMIUM,
  args: ['--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--disable-gpu-sandbox'],
});
let bridge;
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1400 } });
  page.setDefaultTimeout(10_000);
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Network.enable');
  const transfers = new Map();
  cdp.on('Network.responseReceived', ({ requestId, response }) => {
    if (endpoint(response.url)) transfers.set(requestId, { url: response.url });
  });
  cdp.on('Network.loadingFinished', ({ requestId, encodedDataLength }) => {
    const item = transfers.get(requestId);
    if (item) item.bytes = encodedDataLength;
  });
  const responseForViewport = () => page.waitForResponse(res => endpoint(res.url()) && res.ok());
  const measures = count => page.waitForFunction(n =>
    performance.getEntriesByName('atlas-parcels-interactive').length >= n, count);

  const metrics = new Map();
  const stdio = process.env.ATLAS_STDIO === '1';
  let recorded;
  if (stdio) {
    bridge = spawn('python', ['-u', '-m', 'tests.atlas_parcel_fixture', 'stdio', '18767'],
      { stdio: ['pipe', 'pipe', 'inherit'] });
    const results = createInterface({ input: bridge.stdout })[Symbol.asyncIterator]();
    let queue = Promise.resolve();
    function exchange(path) {
      const pending = queue.then(async () => {
        bridge.stdin.write(JSON.stringify(path) + '\n');
        const line = await results.next();
        assert.equal(line.done, false, 'fixture process closed');
        const result = JSON.parse(line.value);
        return { ...result, body: Buffer.from(result.body, 'base64') };
      });
      queue = pending.then(() => {}, () => {});
      return pending;
    }
    await page.route(base + '/**', async route => {
      const url = new URL(route.request().url());
      const { status, headers, body, handler_ms } = await exchange(url.pathname + url.search);
      metrics.set(url.href, { payloadBytes: body.length, handlerMs: handler_ms });
      await route.fulfill({ status, headers, body });
    });
    recorded = JSON.parse((await exchange('/api/review/source?case=recorded')).body);
  } else {
    recorded = await fetch(base + '/api/review/source?case=recorded').then(res => res.json());
  }
  const snapshot = recorded.response.snapshot_id;
  let initial = responseForViewport();
  await page.goto(base + '/#/atlas');
  const entry = page.getByRole('button', { name: '후보를 새로 찾기' });
  if (await entry.isVisible()) await entry.click();
  initial = await initial;
  const region = page.getByRole('region', { name: 'Atlas 지적 필지 지도' });
  const inspector = page.getByRole('complementary', { name: '선택한 사업지 상세' });
  const canvas = region.locator('canvas.maplibregl-canvas');
  await canvas.scrollIntoViewIfNeeded();
  await measures(1);
  // Peak v0.3 initially presents the recorded candidate; parcel selection is separate.
  const pixel = async (lon, lat) => {
    const bounds = await canvas.boundingBox();
    const scale = 512 * 2 ** 17 / 360;
    return {
      x: bounds.x + bounds.width / 2 + (lon - 126.85816) * scale,
      y: bounds.y + bounds.height / 2 - (lat - 37.503604) * scale / Math.cos(37.503604 * Math.PI / 180),
    };
  };
  async function clickAt(lon, lat) {
    await canvas.scrollIntoViewIfNeeded();
    const point = await pixel(lon, lat);
    await page.mouse.click(point.x, point.y);
  }
  // This point is in both layers. Only the recorded Inspector should open.
  await clickAt(126.85789, 37.50361);
  await inspector.waitFor();
  assert.match(await inspector.innerText(), /고척4/);
  await inspector.getByText('자료 식별자·원천 판본 상세').click();
  assert.match(await inspector.innerText(), new RegExp('seoul:OA-22856:1081.*' + snapshot));

  await clickAt(126.85864, 37.50362);
  const parcel = page.getByRole('complementary', { name: '선택한 지적 필지' });
  await parcel.waitFor();
  assert.match(await parcel.innerText(), /1153010600109110000/);
  assert.match(await parcel.innerText(), /Synthetic edge parcel/);
  assert.match(await parcel.innerText(), /2026-11-18/);
  await parcel.getByText(/선택 2개 · 면적 합계 196\.5㎡/).waitFor();
  await parcel.getByRole('button', { name: 'Synthetic edge parcel 선택 해제' }).click();
  await parcel.getByText(/선택 1개 · 면적 합계 98\.25㎡/).waitFor();
  await clickAt(126.85864, 37.50362);
  await parcel.getByText(/선택 2개 · 면적 합계 196\.5㎡/).waitFor();

  let firstMove = true;
  let releaseOld;
  const oldReply = new Promise(resolve => { releaseOld = resolve; });
  await page.route('**/api/atlas/parcels?*', async route => {
    if (!firstMove) return route.fallback();
    firstMove = false;
    await oldReply;
    await route.fulfill({ json: {
      type: 'FeatureCollection', state: 'ok', coverage: 'outside',
      source_edition: 'superseded', reference_date: '2026-11-18', features: [],
    } }).catch(() => {});
  });
  await canvas.focus();
  const firstRequest = page.waitForRequest(req => endpoint(req.url()));
  const move = async distance => {
    const bounds = await canvas.boundingBox();
    const x = bounds.x + bounds.width / 2;
    const y = bounds.y + bounds.height / 2;
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x - distance, y, { steps: 12 });
    await page.mouse.up();
  };
  await move(38);
  const first = await firstRequest;
  const latestResponse = responseForViewport();
  await move(-68);
  const latest = await latestResponse;
  assert.notEqual(first.url(), latest.url());
  await measures(2);
  releaseOld();
  // Give the delayed network completion a turn after releasing it.
  await page.waitForFunction(() => new Promise(resolve => requestAnimationFrame(() =>
    requestAnimationFrame(() => resolve(true)))));
  assert.match(await region.locator(':scope > p[role=status]').innerText(), /atlas-pilot-fixture-v1/);

  for (const [label, response, index] of [['initial', initial, 0], ['moved', latest, 1]]) {
    const reply = await response.json();
    const timing = response.request().timing();
    const payloadBytes = (await response.body()).length;
    if (stdio) assert.equal(payloadBytes, metrics.get(response.url()).payloadBytes);
    const layer = await page.evaluate(i =>
      performance.getEntriesByName('atlas-parcels-interactive')[i].duration, index);
    const transferred = [...transfers.values()].find(item => item.url === response.url())?.bytes;
    if (!stdio) assert.ok(transferred > 0, 'CDP transferred byte count unavailable');
    console.log(JSON.stringify({ label, count: reply.features.length, ...(stdio
      ? metrics.get(response.url())
      : { transferred, apiMs: timing.responseEnd - timing.requestStart }), interactiveMs: layer }));
  }

  const mixed = await latest.json();
  mixed.sources = [
    { region: '11', source_edition: 'seoul-test', reference_date: '2026-11-18' },
    { region: '41', source_edition: 'gyeonggi-test', reference_date: '2026-11-17' },
  ];
  mixed.source_edition = null;
  mixed.reference_date = null;
  mixed.coverage = 'unknown';
  mixed.features.forEach((feature, index) => {
    const source = mixed.sources[index % 2];
    Object.assign(feature.properties, source, { pnu: source.region + feature.properties.pnu.slice(2) });
  });
  await page.route('**/api/atlas/parcels?*', route => route.fulfill({ json: mixed }));
  await move(40);
  await region.getByText('지적 필지 · seoul-test · gyeonggi-test').waitFor();

  await page.route('**/api/atlas/parcels?*', route => route.fulfill({
    status: 503, json: { state: 'query_failed' },
  }));
  await move(40);
  await region.getByText('지적 필지를 불러오지 못했습니다.').waitFor();
  await page.getByRole('list', { name: '검토할 사업지' }).getByRole('button').first().click();
  assert.match(await inspector.innerText(), /고척4/);
  console.log('Atlas flow: candidate priority and snapshot, parcel details, latest viewport, mixed editions, list fallback passed');

  await page.unroute('**/api/atlas/parcels?*');
  const searchBox = region.getByLabel('지번 또는 도로명주소');
  const results = region.getByRole('list', { name: '주소와 일치하는 필지' });
  const confirm = pnu => results.getByRole('button', { name: new RegExp(pnu) }).click();
  async function search(address) {
    await searchBox.fill(address);
    await region.getByRole('button', { name: '주소로 필지 찾기' }).click();
  }

  await search('서울 구로구 고척동 911');
  await results.getByRole('button').first().waitFor();
  assert.equal(await results.getByRole('button').count(), 1);
  await confirm('1153010600109110000');

  const addresses = region.getByRole('list', { name: '검색 주소 후보' });
  await search('경기 광명시 시청로 22');
  await region.getByText('입력한 도로명과 다른 결과입니다', { exact: true }).waitFor();
  await addresses.getByRole('button', { name: /시청로28번길 22/ }).waitFor();
  assert.match(await parcel.innerText(), /1153010600109110000/);
  await addresses.getByRole('button').click();
  await region.getByText('주소는 찾았지만 연결된 필지가 없습니다', { exact: true }).waitFor();
  assert.equal(await addresses.getByRole('button').count(), 1);
  assert.match(await parcel.innerText(), /1153010600109110000/);

  await search('경기 광명시 시청로20');
  const exact = addresses.getByRole('button', { name: /시청로 20/ });
  const alternative = addresses.getByRole('button', { name: /시청로28번길 20/ });
  await exact.waitFor();
  assert.match(await addresses.getByRole('button').first().innerText(), /시청로 20/);
  assert.equal(await addresses.getByRole('button').count(), 2);
  let releaseSelection;
  const delayedSelection = new Promise(resolve => { releaseSelection = resolve; });
  let selectionReleased;
  const selectionFinished = new Promise(resolve => { selectionReleased = resolve; });
  const alternativeRoute = page.waitForRequest(url => url.url().includes('pnu=4121010200102290002'));
  await page.route('**/api/atlas/address-search?*', async route => {
    if (!route.request().url().includes('pnu=4121010200102290002')) return route.fallback();
    await delayedSelection;
    await route.fulfill({ json: { type: 'FeatureCollection', state: 'unmatched', features: [] } }).catch(() => {});
    selectionReleased();
  });
  await alternative.click();
  await alternativeRoute;
  await exact.click();
  await parcel.getByText('4121010200102220001', { exact: true }).waitFor();
  releaseSelection();
  await selectionFinished;
  assert.equal(await region.getByText('주소는 찾았지만 연결된 필지가 없습니다', { exact: true }).count(), 0);
  assert.match(await parcel.innerText(), /4121010200102220001/);
  if (process.env.ATLAS_CAPTURE) {
    await region.evaluate(element => element.scrollIntoView({ block: 'start' }));
    await page.screenshot({ path: process.env.ATLAS_CAPTURE });
  }

  await search('경기도 광명시 예시로 25');
  await region.getByText('검색 결과가 없습니다', { exact: true }).waitFor();
  assert.equal(await searchBox.inputValue(), '경기도 광명시 예시로 25');
  await search('경기도 광명시 예시로 99');
  const retry = region.getByRole('button', { name: '다시 시도' });
  await retry.waitFor();
  assert.equal(await searchBox.inputValue(), '경기도 광명시 예시로 99');
  const retried = page.waitForRequest(request => new URL(request.url()).searchParams.get('q') === '경기도 광명시 예시로 99');
  await retry.click();
  await retried;
  await retry.waitFor();

  let releaseSearch;
  const delayedSearch = new Promise(resolve => { releaseSearch = resolve; });
  let searchReleased;
  const searchFinished = new Promise(resolve => { searchReleased = resolve; });
  await page.route('**/api/atlas/address-search?*', async route => {
    if (new URL(route.request().url()).searchParams.get('q') !== '경기 광명시 시청로 22') return route.fallback();
    await delayedSearch;
    await route.fulfill({ json: { type: 'FeatureCollection', state: 'unmatched', features: [] } }).catch(() => {});
    searchReleased();
  });
  const waiting = page.waitForRequest(request => new URL(request.url()).searchParams.get('q') === '경기 광명시 시청로 22');
  await search('경기 광명시 시청로 22');
  await waiting;
  await search('경기 광명시 시청로 20');
  await exact.waitFor();
  releaseSearch();
  await searchFinished;
  assert.equal(await addresses.getByRole('button').count(), 2);
  assert.match(await parcel.innerText(), /4121010200102220001/);

  await search('서울 구로구 고척동 148-1');
  await confirm('1153010600101480001');
  await inspector.getByRole('heading', { name: '고척4' }).waitFor();
  await parcel.getByText('자료 미확인').first().waitFor();
  await parcel.getByRole('button', { name: '선택 초기화' }).click();
  await parcel.getByText(/선택 0개 · 면적 합계 산출 불가/).waitFor();
  console.log('Atlas address flow: ordered candidates, different road, exact PNU, no parcel, retry, stale requests and Gocheok 4 passed');
} finally {
  bridge?.kill();
  await browser.close();
}
