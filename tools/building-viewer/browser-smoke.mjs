// Run after `npm run build --prefix frontend`.
// Optional local verification dependency: npm install --no-save --package-lock=false playwright (frontend).
import { spawn } from 'node:child_process';
import { mkdir, writeFile } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
import assert from 'node:assert/strict';

const root = fileURLToPath(new URL('../../', import.meta.url));
process.env.PLAYWRIGHT_BROWSERS_PATH ||= path.join(root, '.test-deps/browsers');
const { chromium } = await import(pathToFileURL(path.join(root, 'frontend/node_modules/playwright/index.mjs')));
const output = path.join(root, '.test-tmp/building-viewer');
await mkdir(output, { recursive: true });
let logs = '';
const api = spawn(process.env.BUILDING_TEST_PYTHON || 'python', ['-m', 'services.review_ui.server', '--port', '8874'], {
  cwd: root, windowsHide: true,
  env: { ...process.env, PYTHONPATH: path.join(root, '.test-deps/python') },
  stdio: ['ignore', 'pipe', 'pipe'],
});
api.stdout.on('data', data => { logs += data; }); api.stderr.on('data', data => { logs += data; });
let browser;
const evidence = { checks: [], errors: [], renderer: 'Chrome headless / SwiftShader software WebGL; not a GPU performance test' };
try {
  browser = await chromium.launch({ channel: 'chrome', headless: true, args: ['--no-proxy-server', '--enable-webgl', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, recordVideo: { dir: path.join(output, 'video'), size: { width: 1440, height: 1000 } } });
  const page = await context.newPage();
  // The existing application has no favicon route; unrelated to the viewer.
  await page.route('**/favicon.ico', route => route.fulfill({ status: 204 }));
  page.on('pageerror', error => evidence.errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') evidence.errors.push(message.text()); });
  let sampleRequests = 0; let apiRequests = 0;
  page.on('request', request => { if (request.url().includes('SampleViewer-')) sampleRequests++; if (request.url().includes('/api/')) apiRequests++; });
  for (let attempt = 0; attempt < 40; attempt++) {
    try { await page.goto('http://127.0.0.1:8874/', { timeout: 1500 }); break; }
    catch { if (attempt === 39) throw Error(logs); await new Promise(resolve => setTimeout(resolve, 200)); }
  }
  await page.getByRole('button', { name: '선택 / 새 검토', exact: true }).click();
  await page.getByRole('button', { name: '3D 샘플 열기', exact: true }).waitFor();
  assert.equal(sampleRequests, 0); evidence.checks.push('3D unopened: sample/Three chunk not requested');
  await page.getByRole('button', { name: '3D 샘플 열기', exact: true }).click();
  const canvas = page.locator('.building-canvas canvas');
  await page.locator('.building-canvas canvas[data-ready="true"]').waitFor({ timeout: 30000 });
  await page.locator('.building-preview').scrollIntoViewIfNeeded();
  await page.locator('.building-preview').screenshot({ path: path.join(output, '01-exterior.png') });
  const before = apiRequests;
  const positions = [];
  for (const label of ['NE 북동', 'SE 남동', 'SW 남서', 'NW 북서']) {
    await page.getByRole('button', { name: label, exact: true }).click();
    await page.waitForFunction(() => document.querySelector('.building-canvas canvas')?.dataset.animating === 'false');
    positions.push(await canvas.getAttribute('data-camera'));
  }
  assert.equal(new Set(positions).size, 4); evidence.checks.push('four distinct fixed camera positions animate and settle');
  await page.getByRole('button', { name: '1층', exact: false }).click();
  await page.waitForFunction(() => document.querySelector('.building-canvas canvas')?.dataset.animating === 'false');
  const firstCut = Number(await canvas.getAttribute('data-cut'));
  assert.ok(Math.abs(firstCut - 2.75) < .001);
  await page.locator('.building-preview').screenshot({ path: path.join(output, '02-floor-one.png') });
  await page.getByRole('button', { name: '2층', exact: false }).click();
  await page.waitForFunction(() => document.querySelector('.building-canvas canvas')?.dataset.animating === 'false');
  assert.ok(Math.abs(Number(await canvas.getAttribute('data-cut')) - 5.85) < .001);
  await page.locator('.building-preview').screenshot({ path: path.join(output, '03-floor-two.png') });
  assert.equal(apiRequests, before); evidence.checks.push('floor/camera changes make zero API calls; source IFC elevations respected');
  await page.getByRole('button', { name: '처음 시점으로' }).click();
  await page.waitForFunction(() => document.querySelector('.building-canvas canvas')?.dataset.animating === 'false');
  assert.ok(Number(await canvas.getAttribute('data-cut')) > 8);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.getByRole('button', { name: 'NE 북동', exact: true }).click();
  await page.waitForFunction(() => document.querySelector('.building-canvas canvas')?.dataset.animating === 'false', undefined, { timeout: 1000 });
  evidence.checks.push('reset restores full building; reduced motion settles in one frame');
  await canvas.evaluate(node => node.getContext('webgl2').getExtension('WEBGL_lose_context').loseContext());
  await page.getByRole('alert').filter({ hasText: '3D 모델을 표시할 수 없습니다' }).waitFor();
  await page.getByRole('button', { name: '다시 시도', exact: true }).click();
  await page.waitForFunction(() => document.querySelector('.building-canvas canvas')?.dataset.ready === 'true');
  evidence.checks.push('WebGL context loss: visible fallback and working retry');
  await page.getByRole('button', { name: '3D 미리보기 닫기' }).click();
  assert.equal(await canvas.count(), 0);
  await page.getByRole('button', { name: '3D 샘플 열기', exact: true }).click();
  await page.waitForFunction(() => document.querySelector('.building-canvas canvas')?.dataset.ready === 'true');
  await page.getByLabel('원천 조회 모드').selectOption('recorded');
  await page.getByRole('button', { name: '원천 조회 / 재조회', exact: true }).click();
  await page.getByRole('checkbox', { name: /원천은 사업지 식별/ }).check();
  await page.getByRole('button', { name: '이 사업지로 Plan·Finance 연결', exact: true }).click();
  await page.getByRole('button', { name: '3D 샘플 열기', exact: true }).waitFor();
  assert.equal(await canvas.count(), 0); evidence.checks.push('close/reopen and Site/source switch dispose old canvas and reset preview');
  assert.deepEqual(evidence.errors, []);
  const video = page.video();
  await context.close();
  await video.saveAs(path.join(output, 'animation-demo.webm'));
  await writeFile(path.join(output, 'browser-results.json'), JSON.stringify(evidence, null, 2));
  console.log(JSON.stringify(evidence, null, 2));
} catch (error) {
  console.error(logs.slice(-4000)); console.error(JSON.stringify(evidence)); throw error;
} finally { await browser?.close(); api.kill(); }
