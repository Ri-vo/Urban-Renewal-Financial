import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';
const { chromium } = await import(pathToFileURL(process.env.ATLAS_PLAYWRIGHT).href);
const bridge = spawn('python', ['-u', '-m', 'tests.atlas_parcel_fixture', 'stdio', '18767'], { stdio: ['pipe', 'pipe', 'inherit'] });
const lines = createInterface({ input: bridge.stdout })[Symbol.asyncIterator]();
let queue = Promise.resolve();
function exchange(path) {
  const pending = queue.then(async () => { bridge.stdin.write(JSON.stringify(path) + '\n'); const line = await lines.next(); return JSON.parse(line.value); });
  queue = pending.then(() => {}, () => {}); return pending;
}
const browser = await chromium.launch({ executablePath: process.env.ATLAS_CHROMIUM, args: ['--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--disable-gpu-sandbox'] });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.route('http://127.0.0.1:18767/**', async route => {
    const url = new URL(route.request().url()); const reply = await exchange(url.pathname + url.search);
    await route.fulfill({ status: reply.status, headers: reply.headers, body: Buffer.from(reply.body, 'base64') });
  });
  await page.goto('http://127.0.0.1:18767/#/atlas');
  const entry = page.getByRole('button', { name: '후보를 새로 찾기' }); if (await entry.isVisible()) await entry.click();
  await page.getByText('전국 정비사업 카탈로그 검색 · 읽기 전용').click();
  await page.getByLabel('사업명 또는 지역').fill('서울특별시');
  await page.getByRole('button', { name: '전국 검색' }).click();
  const panel = page.locator('details').filter({ has: page.getByText('전국 정비사업 카탈로그 검색 · 읽기 전용') }).first();
  await panel.getByText(/총 644건/).waitFor();
  await panel.locator('ul button').first().click();
  const detail = page.getByRole('region', { name: '전국 카탈로그 후보 상세' });
  assert.match(await detail.innerText(), /위치·필지·법정 면적 미확인/);
  assert.equal(await detail.getByRole('button').count(), 0);
  await panel.getByRole('button', { name: '다음' }).click();
  await panel.getByText('2 페이지').waitFor();
  assert.equal(await detail.count(), 0);
  await page.getByLabel('사업명 또는 지역').fill('no-such-catalog-zzzzz');
  await page.getByRole('button', { name: '전국 검색' }).click();
  await panel.getByText('검색 결과 없음').waitFor();
  const invalid = await exchange('/api/atlas/catalog?page=0'); assert.equal(invalid.status, 400);
  console.log('Catalog browser: search, inspect null geometry, pagination and empty state passed; malformed HTTP query 400');
} finally { await browser.close(); bridge.kill(); }
