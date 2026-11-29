/* Run against a production build and the in-process Python Review handler. */
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { mkdir, writeFile } = require('node:fs/promises');
const { resolve } = require('node:path');
const { createInterface } = require('node:readline');
const { chromium } = require(process.env.ATLAS_PLAYWRIGHT_MODULE || 'playwright');

const origin = 'http://127.0.0.1:18767';
const candidate = '1153010600101480001';
const gyeonggi = '4121010300101230004';
const planningLayer = 'LT_C_UQ111';
const output = resolve(process.argv[2] || 'tests/evidence/atlas-layers');

async function run() {
  await mkdir(output, { recursive: true });
  const fixture = spawn(process.env.ATLAS_TEST_PYTHON || 'python',
    ['-u', '-m', 'tests.atlas_layers_fixture'], { stdio: ['pipe', 'pipe', 'inherit'] });
  const pending = [];
  createInterface({ input: fixture.stdout }).on('line', line => pending.shift()?.resolve(JSON.parse(line)));
  fixture.on('exit', code => pending.splice(0).forEach(item => item.reject(Error('Fixture exited: ' + code))));
  const bridge = (path, missingIndex) => new Promise((resolve, reject) => {
    pending.push({ resolve, reject });
    fixture.stdin.write(JSON.stringify({ path, missingIndex }) + '\n');
  });
  let browser;
  try {
    browser = await chromium.launch({ channel: 'chrome' });
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const requests = [];
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    let missingIndex = false;
    let delay = false;
    let release;
    await page.route(origin + '/**', async route => {
      const url = new URL(route.request().url());
      const reply = await bridge(url.pathname + url.search, missingIndex);
      const body = Buffer.from(reply.body, 'base64');
      if (process.env.ATLAS_DEBUG && url.pathname.startsWith('/api')) console.log(url.pathname + url.search, reply.status, body.toString().slice(0, 180));
      if (['/api/atlas/buildings', '/api/atlas/planning'].includes(url.pathname)) {
        const data = JSON.parse(body.toString());
        requests.push({ path: url.pathname, params: Object.fromEntries(url.searchParams),
          status: reply.status, state: data.state, features: data.features.length });
      }
      if (delay && url.pathname === '/api/atlas/planning' && url.searchParams.get('layer') === planningLayer) {
        await new Promise(resolve => { release = resolve; });
      }
      await route.fulfill({ status: reply.status, headers: reply.headers, body });
    });
    await page.goto(origin + '/#/atlas');
    const section = page.locator('section[aria-labelledby="parcel-map-title"]');
    // Atlas B안 · 레이어는 왼쪽 레이어 카드(지도 밖)에서 켜고, 상태도 카드 안에 표시한다
    const layerPanel = page.getByRole('region', { name: '레이어', exact: true });
    const building = layerPanel.getByRole('checkbox', { name: '건물 윤곽' });
    const planning = layerPanel.getByRole('combobox');
    const buildingStatus = layerPanel.locator('[data-atlas-layer-status="건물"]');
    const planningStatus = layerPanel.locator('[data-atlas-layer-status]:not([data-atlas-layer-status="건물"])');
    const parcel = section.locator(`[data-pnu="${candidate}"]`);
    const footprints = section.locator('[data-atlas-layer="buildings"]');
    const plans = section.locator('[data-atlas-layer="planning"]');
    const containing = async (locator, substring) => locator.filter({ hasText: substring }).waitFor();
    try {
      await parcel.waitFor({ timeout: 8000 });
    } catch (error) {
      console.error('Fixture startup:', errors, (await page.locator('body').innerText()).slice(-4000));
      throw error;
    }
    await building.click();
    await planning.selectOption(planningLayer);
    await footprints.waitFor();
    await containing(planningStatus, '제공처 도형 누락 1건');
    assert.equal(await plans.count(), 1);
    assert.equal((await plans.getAttribute('d')).match(/M/g).length, 3);
    assert.equal(await plans.getAttribute('fill-rule'), 'evenodd');
    await parcel.click();
    await section.getByText('1필지', { exact: true }).waitFor();
    await section.getByText('98.25 m²', { exact: true }).waitFor();
    await section.scrollIntoViewIfNeeded();
    await page.screenshot({ path: resolve(output, 'fixture-atlas-layers-1440.png') });
    const lastBuilding = () => requests.findLast(row => row.path.endsWith('/buildings'));
    const firstBbox = lastBuilding().params.bbox;
    const firstZoom = Number(lastBuilding().params.zoom);
    assert.ok(firstZoom >= 16);
    await planning.selectOption('LT_C_UQ121');
    await containing(planningStatus, '조회 결과 0건');
    assert.equal(await plans.count(), 0);
    await planning.selectOption('LT_C_UQ123');
    await containing(planningStatus, '미설정 또는 제공처 응답 불가');
    await section.getByText('1필지', { exact: true }).waitFor();
    await building.click();
    await footprints.waitFor({ state: 'detached' });
    missingIndex = true;
    await building.click();
    await containing(buildingStatus, '미설정 또는 제공처 응답 불가');
    missingIndex = false;

    delay = true;
    await planning.selectOption(planningLayer);
    await containing(planningStatus, '조회 중');
    for (let i = 0; i < 40 && !release; i++) await new Promise(resolve => setTimeout(resolve, 50));
    assert.ok(release);
    delay = false;
    await planning.selectOption('LT_C_UQ121');
    await containing(planningStatus, '조회 결과 0건');
    release();
    await page.waitForTimeout(150);
    assert.equal(await plans.count(), 0);

    async function search(value) {
      await section.getByRole('textbox', { name: '지번 또는 도로명주소' }).fill(value);
      await section.getByRole('button', { name: '주소 검색', exact: true }).click();
    }
    await search('경기도 광명시 하안동 123-4');
    await section.locator(`[data-pnu="${gyeonggi}"]`).waitFor();
    await footprints.waitFor();
    assert.notEqual(lastBuilding().params.bbox, firstBbox);
    await page.setViewportSize({ width: 640, height: 1000 });
    await search('4121010200102220001');
    await containing(buildingStatus, '축척 또는 범위 제한');
    assert.equal(await footprints.count(), 0);
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.locator('.cv-atlas-list button').nth(1).click();
    await section.locator(`[data-pnu="${gyeonggi}"]`).waitFor();
    assert.equal(await building.isChecked(), false);
    await building.click();
    await footprints.waitFor();
    const moved = lastBuilding();
    assert.notEqual(moved.params.bbox, firstBbox);
    assert.ok(Number(moved.params.bbox.split(',')[0]) > 126.868);
    assert.ok(Number(moved.params.bbox.split(',')[0]) < 126.870);
    assert.deepEqual(errors, []);
    assert.ok(requests.every(row => row.status === 200));
    await writeFile(resolve(output, 'requests.json'), JSON.stringify(requests, null, 2) + '\n');
    console.log('PASS built React Chrome 1440×1000, layer states, SVG holes, parcel selection, site and address changes');
  } finally {
    await browser?.close();
    fixture.stdin.end();
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
