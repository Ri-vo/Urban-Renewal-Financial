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
    let catalogUnavailable = false;
    let delay = false;
    let release;
    await page.route(origin + '/**', async route => {
      const url = new URL(route.request().url());
      if (catalogUnavailable && url.pathname === '/api/atlas/catalog') {
        await route.fulfill({ status: 503, json: { error: 'catalog_unavailable' } });
        return;
      }
      const reply = await bridge(url.pathname + url.search, missingIndex);
      const body = Buffer.from(reply.body, 'base64');
      if (process.env.ATLAS_DEBUG && url.pathname.startsWith('/api')) console.log(url.pathname + url.search, reply.status, body.toString().slice(0, 180));
      if (['/api/atlas/buildings', '/api/atlas/planning'].includes(url.pathname)) {
        const data = JSON.parse(body.toString());
        assert.equal(url.searchParams.get('view'), 'map');
        assert(data.features.every(feature =>
          Object.keys(feature.properties).every(key => key === 'building_id' || key === 'label')));
        requests.push({ path: url.pathname, params: Object.fromEntries(url.searchParams),
          status: reply.status, state: data.state, features: data.features.length });
      }
      if (delay && url.pathname === '/api/atlas/planning' && url.searchParams.get('layer') === planningLayer) {
        await new Promise(resolve => { release = resolve; });
      }
      await route.fulfill({ status: reply.status, headers: reply.headers, body });
    });
    await page.goto(origin + '/#/atlas');
    const catalog = page.locator('section[aria-labelledby="catalog-title"]');
    const [province, city, type, stage] = await Promise.all(
      [0, 1, 2, 3].map(index => catalog.getByRole('combobox').nth(index)));
    try {
      await catalog.locator('tbody tr').first().waitFor({ timeout: 8000 });
    } catch (error) {
      console.error('Catalog startup:', errors, (await page.locator('body').innerText()).slice(-1600));
      throw error;
    }
    const catalogRows = catalog.locator('tbody tr');
    assert.equal(await catalogRows.count(), 5);
    await page.screenshot({ path: resolve(output, 'atlas-compact-1440.png'), fullPage: true });
    const compare = page.locator('.cv-atlas-comparison');
    assert.equal(await compare.getAttribute('open'), null);
    const compareSummary = compare.locator(':scope > summary');
    await compareSummary.click();
    await compare.getByRole('region', { name: '사업지 간 자료 준비도 비교' }).waitFor();
    const compareChoices = compare.getByRole('checkbox');
    if (await compareChoices.count() >= 2) {
      await compareChoices.nth(0).check();
      await compareChoices.nth(1).check();
      await compare.getByRole('table').waitFor();
      assert.equal(await compare.getByText('비교불가', { exact: true }).count(), 2);
    } else {
      await compare.getByText('비교 가능한 후보가 부족합니다.', { exact: false }).waitFor();
    }
    await compare.screenshot({ path: resolve(output, 'atlas-comparison.png') });
    await compareSummary.click();
    for (const width of [1280, 640, 390]) {
      await page.setViewportSize({ width, height: 1000 });
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      assert(overflow <= 0, `Atlas overflows by ${overflow}px at ${width}px`);
      if (width !== 640) await page.screenshot({ path: resolve(output, `atlas-compact-${width}.png`), fullPage: true });
    }
    await page.setViewportSize({ width: 1440, height: 1000 });
    const more = catalog.getByRole('button', { name: '전체 목록 보기' });
    await more.click();
    assert.equal(await catalogRows.count(), 20);
    await catalog.screenshot({ path: resolve(output, 'catalog-expanded.png') });
    const nextPage = catalog.getByRole('button', { name: '다음', exact: true });
    const [next] = await Promise.all([
      page.waitForResponse(response => {
        const url = new URL(response.url());
        return url.pathname === '/api/atlas/catalog' && url.searchParams.get('page') === '2';
      }),
      nextPage.click(),
    ]);
    assert.equal((await next.json()).page, 2);
    await catalog.getByRole('button', { name: '목록 접기' }).click();
    assert.equal(await catalogRows.count(), 5);
    const choices = control => control.locator('option').evaluateAll(options =>
      options.map(option => option.value).filter(Boolean));
    const provinces = await choices(province);
    assert(provinces.length > 1);
    assert((await choices(type)).length > 1);
    assert((await choices(stage)).length > 1);
    const allCities = await choices(city);
    await province.selectOption(provinces[0]);
    const localCities = await choices(city);
    assert(localCities.length > 0 && localCities.length < allCities.length);
    await city.selectOption(localCities[0]);
    await province.selectOption(provinces[1]);
    assert.equal(await city.inputValue(), '');
    await province.selectOption(provinces[0]);
    await city.selectOption(localCities[0]);
    const form = catalog.locator('form');
    const catalogSearch = form.locator('button[type="submit"]');
    const waitCatalog = () => page.waitForResponse(response =>
      new URL(response.url()).pathname === '/api/atlas/catalog');
    const [filtered] = await Promise.all([waitCatalog(), catalogSearch.click()]);
    const filteredData = await filtered.json();
    assert(filteredData.total > 0 && filteredData.total < 1566);
    const params = new URL(filtered.url()).searchParams;
    assert.equal(params.get('province'), provinces[0]);
    assert.equal(params.get('city'), localCities[0]);
    await catalog.locator('tbody tr').first().waitFor();
    await catalog.screenshot({ path: resolve(output, 'catalog-filters.png') });
    await form.getByRole('searchbox').fill('this-catalog-candidate-does-not-exist');
    const [empty] = await Promise.all([waitCatalog(), catalogSearch.click()]);
    assert.equal((await empty.json()).total, 0);
    assert.deepEqual(await choices(city), localCities);
    catalogUnavailable = true;
    await catalogSearch.click();
    await catalog.locator('.cv-catalog-status.is-error').waitFor();
    assert(await province.isDisabled());
    catalogUnavailable = false;
    const [reset] = await Promise.all([waitCatalog(), form.locator('button[type="button"]').click()]);
    assert.equal((await reset.json()).total, 1566);
    assert.equal(await province.inputValue(), '');
    assert.equal(await city.inputValue(), '');
    assert.equal(await form.getByRole('searchbox').inputValue(), '');
    if (process.env.ATLAS_CATALOG_ONLY) {
      const detail = catalog.locator('.cv-atlas-detail');
      const opening = catalog.locator('tbody tr button').first();
      const [unbound] = await Promise.all([
        page.waitForResponse(response => new URL(response.url()).searchParams.has('catalog_id')
          && new URL(response.url()).pathname === '/api/review/project-source'),
        opening.click(),
      ]);
      assert.equal(unbound.status(), 404);
      assert.equal(await detail.locator('.cv-atlas-confirm').count(), 0);
      await detail.locator('.cv-head-row button').click();
      await opening.waitFor();
      await page.waitForFunction(() => document.activeElement?.getAttribute('aria-pressed') === 'true');
      await form.getByRole('searchbox').fill('고척');
      await Promise.all([waitCatalog(), catalogSearch.click()]);
      const registered = catalog.getByRole('button', {name: '고척제4 상세', exact: true});
      const [source] = await Promise.all([
        page.waitForResponse(response => new URL(response.url()).pathname === '/api/review/project-source'),
        registered.click(),
      ]);
      assert.equal(source.status(), 200);
      const connect = detail.locator('.cv-atlas-connection button.primary');
      await connect.waitFor();
      assert(await connect.isDisabled());
      await detail.getByRole('checkbox').check();
      assert(await connect.isEnabled());
      console.log('PASS Chrome 1440 CSS px: catalog filters, detail return and focus, recorded project confirmation, unsupported candidate');
      return;
    }
    const section = page.locator('section[aria-labelledby="parcel-map-title"]');
    const layerTrigger = section.getByRole('button', { name: '레이어 설정' });
    const layerPanel = page.getByRole('region', { name: '레이어', exact: true });
    const building = layerPanel.getByRole('checkbox', { name: '건물 윤곽' });
    const planningNames = {
      LT_C_UQ111: '도시지역', LT_C_UQ121: '경관지구',
      LT_C_UQ123: '고도지구', LT_C_UPISUQ161: '지구단위계획',
    };
    const selectPlanning = async selected => {
      for (const [id, label] of Object.entries(planningNames)) {
        await layerPanel.getByRole('checkbox', { name: label }).setChecked(id === selected);
      }
    };
    const buildingStatus = layerPanel.locator('[data-atlas-layer-status="건물"]');
    const planningStatus = layerPanel.locator('[data-atlas-layer-status]:not([data-atlas-layer-status="건물"])');
    const picker = section.getByRole('combobox', { name: '표시 필지 선택 또는 해제' });
    const option = pnu => picker.locator(`option[value="${pnu}"]`);
    const canvas = section.locator('.maplibregl-canvas');
    const zoomIn = section.getByRole('button', { name: '확대', exact: true });
    const expand = section.getByRole('button', { name: '지도 확대', exact: true });
    const containing = async (locator, substring) => locator.filter({ hasText: substring }).waitFor();
    try {
      await option(candidate).waitFor({ state: 'attached', timeout: 8000 });
      await zoomIn.and(section.locator('button:enabled')).waitFor({ timeout: 20000 });
    } catch (error) {
      console.error('Fixture startup:', errors, (await page.locator('body').innerText()).slice(-4000));
      throw error;
    }
    await layerTrigger.scrollIntoViewIfNeeded();
    const mapGeometry = await canvas.boundingBox();
    await layerTrigger.click();
    assert.deepEqual(await canvas.boundingBox(), mapGeometry);
    await page.screenshot({ path: resolve(output, 'atlas-layer-overlay-1440.png') });
    await page.keyboard.press('Escape');
    assert.equal(await layerTrigger.getAttribute('aria-expanded'), 'false');
    assert(await layerTrigger.evaluate(element => document.activeElement === element));
    const modes = [
      ['도시계획', 'planning', 6], ['필지 분석', 'parcel', 3], ['기본 지도', 'base', 4],
    ];
    for (const [label, filename, count] of modes) {
      const mode = section.getByRole('button', { name: label, exact: true });
      await mode.click();
      assert.equal(await mode.getAttribute('aria-pressed'), 'true');
      await layerTrigger.click();
      assert.equal(await layerPanel.locator('input:checked').count(), count);
      await page.screenshot({ path: resolve(output, `atlas-mode-${filename}.png`) });
      await section.getByRole('heading', { name: '지도에서 필지 찾기' }).click();
      assert.equal(await layerTrigger.getAttribute('aria-expanded'), 'false');
    }
    await zoomIn.click();
    await layerTrigger.click();
    assert.equal(await layerPanel.getByRole('checkbox').count(), 7);
    await building.check();
    await selectPlanning(planningLayer);
    await containing(buildingStatus, '표시 1건');
    await containing(planningStatus, '제공처 도형 누락 1건');
    await containing(planningStatus, '표시 1건');
    await layerTrigger.click();
    await section.getByRole('button', { name: '후보 위치', exact: true }).click();
    const rect = await canvas.boundingBox();
    await canvas.click({ position: { x: rect.width / 2, y: rect.height / 2 } });
    await section.getByText('1필지', { exact: true }).waitFor();
    await section.getByText('98.25 m²', { exact: true }).waitFor();
    const canvasBefore = await canvas.elementHandle();
    await expand.click();
    const dialog = section.getByRole('dialog', { name: '필지 지도 확대' });
    await dialog.getByText('선택 1필지', { exact: false }).waitFor();
    assert.equal(await canvas.evaluate((active, initial) => active === initial, canvasBefore), true);
    await page.keyboard.press('Escape');
    await expand.waitFor();
    await section.getByText('1필지', { exact: true }).waitFor();
    await section.scrollIntoViewIfNeeded();
    await page.screenshot({ path: resolve(output, 'fixture-atlas-layers-1440.png') });
    const lastBuilding = () => requests.findLast(row => row.path.endsWith('/buildings'));
    const firstBbox = lastBuilding().params.bbox;
    const firstZoom = Number(lastBuilding().params.zoom);
    assert.ok(firstZoom >= 16);
    await zoomIn.click();
    await layerTrigger.click();
    await selectPlanning('LT_C_UQ121');
    await containing(planningStatus, '조회 결과 0건');
    await containing(planningStatus, '표시 0건');
    await selectPlanning('LT_C_UQ123');
    await containing(planningStatus, '제공처 응답 실패');
    await section.getByText('1필지', { exact: true }).waitFor();
    await building.click();
    await buildingStatus.waitFor({ state: 'detached' });
    missingIndex = true;
    await building.click();
    await containing(buildingStatus, '미설정 또는 제공처 응답 불가');
    missingIndex = false;

    delay = true;
    await selectPlanning(planningLayer);
    await containing(planningStatus, '조회 중');
    for (let i = 0; i < 40 && !release; i++) await new Promise(resolve => setTimeout(resolve, 50));
    assert.ok(release);
    delay = false;
    await selectPlanning('LT_C_UQ121');
    await containing(planningStatus, '조회 결과 0건');
    release();
    await page.waitForTimeout(150);
    await containing(planningStatus, '표시 0건');

    async function search(value) {
      const address = page.getByRole('region', { name: '필지 주소 검색' });
      await address.getByRole('textbox', { name: '지번 또는 도로명주소' }).fill(value);
      await address.getByRole('button', { name: '주소 검색', exact: true }).click();
      await containing(address.getByRole('status'), '지적 조회 기준');
    }
    await search('경기도 광명시 하안동 123-4');
    await option(gyeonggi).waitFor({ state: 'attached' });
    await zoomIn.click();
    await layerTrigger.click();
    await containing(buildingStatus, '표시 1건');
    assert.notEqual(lastBuilding().params.bbox, firstBbox);
    await page.setViewportSize({ width: 640, height: 1000 });
    await search('4121010200102220001');
    await layerTrigger.click();
    await layerPanel.getByRole('checkbox', { name: '건물 윤곽 · 확대하면 표시' }).waitFor();
    await building.uncheck();
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.locator('.cv-atlas-list button').nth(1).click();
    await option(gyeonggi).waitFor({ state: 'attached' });
    await zoomIn.click();
    await layerTrigger.click();
    assert.equal(await building.isChecked(), false);
    await building.click();
    await containing(buildingStatus, '표시 1건');
    const moved = lastBuilding();
    assert.notEqual(moved.params.bbox, firstBbox);
    const [west, south, east, north] = moved.params.bbox.split(',').map(Number);
    assert.ok(west < 126.8695 && 126.8695 < east && south < 37.4732 && 37.4732 < north,
      `The building request should contain the Gyeonggi fixture parcel: ${moved.params.bbox}`);
    assert.deepEqual(errors, []);
    assert.ok(requests.every(row => row.status === 200));
    await writeFile(resolve(output, 'requests.json'), JSON.stringify(requests, null, 2) + '\n');
    console.log('PASS built React Chrome 1440×1000, layer states, parcel selection, expanded canvas reuse, site and address changes');
  } finally {
    await browser?.close();
    fixture.stdin.end();
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
