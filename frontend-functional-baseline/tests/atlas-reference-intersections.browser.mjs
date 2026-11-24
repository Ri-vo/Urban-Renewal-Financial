
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';
import { join } from 'node:path';

const { chromium } = await import(pathToFileURL(process.env.ATLAS_PLAYWRIGHT).href);
const origin = 'http://127.0.0.1:18767';
const browser = await chromium.launch({ executablePath: process.env.ATLAS_CHROMIUM,
  args: ['--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--disable-gpu-sandbox'] });
try {
  for (const name of ['gocheok-control', 'guwol']) {
    const child = spawn('python', ['-u', '-B', '-m', 'tools.verify_atlas_reference_intersections', '--stdio',
      '--case', name, '--worktrees', process.env.ATLAS_WORKTREES, '--seoul-zip', process.env.ATLAS_SEOUL_ZIP,
      '--output', process.env.ATLAS_REAL_OUTPUT], { stdio: ['pipe', 'pipe', 'inherit'] });
    const page = await browser.newPage({ viewport: { width: 1440, height: 1100 } });
    page.setDefaultTimeout(20_000);
    try {
      const replies = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
      let queue = Promise.resolve();
      await page.route(origin + '/**', async route => {
        const url = new URL(route.request().url());
        const pending = queue.then(async () => {
          child.stdin.write(JSON.stringify(url.pathname + url.search) + '\n');
          const line = await replies.next();
          assert.equal(line.done, false, 'recorded-response bridge closed');
          return JSON.parse(line.value);
        });
        queue = pending.then(() => {}, () => {});
        const { status, headers, body } = await pending;
        await route.fulfill({ status, headers, body: Buffer.from(body, 'base64') });
      });
      // This check only uses the local recorded API and its built assets.
      await page.route(/^(?!http:\/\/127\.0\.0\.1:18767\/)/, route => route.abort());
      const boundaryResponse = page.waitForResponse(res => res.url().includes('/redevelopment-boundaries?'));
      await page.goto(origin + '/#/atlas');
      const entry = page.getByRole('button', { name: '후보를 새로 찾기' });
      if (await entry.isVisible()) await entry.click();
      const region = page.getByRole('region', { name: 'Atlas 지적 필지 지도' });
      const result = region.getByRole('region', { name: '참고 경계 필지 교차' });
      const canvas = region.locator('canvas.maplibregl-canvas');
      const referenceViewport = await (await boundaryResponse).json();
      assert.equal(referenceViewport.state, 'ok');
      assert.equal(referenceViewport.features.length, name === 'gocheok-control' ? 1 : 0);
      if (name === 'gocheok-control') {
        await region.getByRole('checkbox', { name: '참고 경계 선택' }).check();
        await canvas.scrollIntoViewIfNeeded();
        const bounds = await canvas.boundingBox();
        const clickBoundary = () => page.mouse.click(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
        const manualQuery = url => new URL(url).searchParams.has('boundary_id');
        let releaseStale;
        const hold = new Promise(resolve => { releaseStale = resolve; });
        let completeStale;
        const settled = new Promise(resolve => { completeStale = resolve; });
        const delayManual = async route => {
          if (!manualQuery(route.request().url())) return route.fallback();
          await hold;
          await route.fulfill({ json: {
            type: 'FeatureCollection', state: 'version_conflict', features: [], queried_site_id: null,
            boundary_id: new URL(route.request().url()).searchParams.get('boundary_id'),
            official_membership_verified: false,
          } }).catch(() => {});
          completeStale();
        };
        const manualPattern = '**/api/atlas/reference-intersections?*';
        await page.route(manualPattern, delayManual);
        const pending = page.waitForRequest(request => manualQuery(request.url()));
        const clear = region.getByRole('button', { name: '참고 경계 선택 해제' });
        for (let attempt = 0; attempt < 4; attempt++) {
          await clickBoundary();
          if (await clear.waitFor({ timeout: 1500 }).then(() => true, () => false)) break;
        }
        await pending;
        await clear.click();
        releaseStale();
        await settled;
        await result.waitFor({ state: 'hidden' });
        await page.unroute(manualPattern, delayManual);
        await canvas.scrollIntoViewIfNeeded();
        const currentBounds = await canvas.boundingBox();
        await page.mouse.click(currentBounds.x + currentBounds.width / 2, currentBounds.y + currentBounds.height / 2);
        await result.getByText(/참고 교차 후보 207필지.*저장된 실응답 재생/).waitFor();
        await result.getByText(/사업지 미연결 · 공식 소속 미확정/).waitFor();
      } else {
        const additional = page.getByText(/추가 자료 조회 · 원천 설정/).first();
        if (await additional.isVisible()) await additional.click();
        await page.getByText(/전국 정비사업 카탈로그 검색/).click();
        await page.getByLabel('사업명 또는 지역').fill('구월3동');
        await page.getByRole('button', { name: '전국 검색' }).click();
        await page.getByRole('button', { name: /구월3동주거환경개선사업.*행 1481/ }).click();
        await result.getByText(/참고 교차 후보 37필지.*저장된 실응답 재생/).waitFor();
        await result.getByText(/사업지 연계 잠정 · 공식 소속 미확정/).waitFor();
      }
      await result.getByRole('button', { name: '참고 교차 필지로 이동' }).click();
      await canvas.scrollIntoViewIfNeeded();
      // Wait for the map worker to paint the selected geometry after moving.
      await page.waitForFunction(() => new Promise(resolve => requestAnimationFrame(() =>
        requestAnimationFrame(() => resolve(true)))));
      await page.screenshot({ path: join(process.env.ATLAS_REAL_OUTPUT, name + '-1440.png') });
      await result.getByText('교차 면적·PNU·출처', { exact: true }).click();
      if (name === 'guwol') await result.getByText(/일치 37 · 미조회 0 · 추가 0 · 부분 교차 0/).waitFor();
      else await result.getByText(/1153010600101480001 · 27.6㎡ · 100%/).waitFor();
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      console.log(name + ': 1440x1100 recorded geometry, expected PNU counts, provenance and official-claim boundary passed');
    } catch (error) {
      await page.screenshot({ path: join(process.env.ATLAS_REAL_OUTPUT, name + '-browser-failure.png') });
      throw error;
    } finally {
      await page.close();
      child.stdin.end();
      child.kill();
    }
  }
} finally {
  await browser.close();
}
