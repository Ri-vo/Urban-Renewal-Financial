// Run against the built Review UI: start python -m services.review_ui.server,
// then run node tests/atlas_search.browser.mjs from frontend with Playwright installed.
import assert from 'node:assert/strict';

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ?? 'playwright');
const origin = process.env.REVIEW_ORIGIN ?? 'http://127.0.0.1:8767';

async function verifyAtlas(page) {
  await page.goto(origin);
  await page.getByRole('button', { name: '후보를 새로 찾기', exact: true }).click();
  const mode = page.getByLabel('원천 조회 모드');
  const requery = page.getByRole('button', { name: '자료 조회 / 다시 조회', exact: true });
  const allEvidence = page.locator('summary').filter({ hasText: '조회된 원천 행·근거 전체' });
  const zero = page.getByText(/^housing_total:\s*0\s*·/);
  const inspector = page.getByRole('complementary', { name: '선택한 사업지 상세' });
  const candidates = page.getByRole('list', { name: '검토할 사업지' });
  const confirmation = page.getByRole('checkbox', { name: '이 자료는 사업지와 근거 확인에 사용' });
  const connect = page.getByRole('button', { name: '이 사업지로 계획·수지 검토 시작', exact: true });
  const search = page.getByRole('searchbox', { name: '후보명 · 지역 · 사업 유형 검색' });
  const submit = page.getByRole('button', { name: '검색', exact: true });
  const reset = page.getByRole('button', { name: '초기화', exact: true });
  const noMatches = page.getByText('검색 조건에 맞는 후보가 없습니다. 검색어를 바꾸거나 초기화하세요.', { exact: true });
  const empty = page.getByText('조회 결과가 없습니다. 금액과 면적은 별도로 확인해야 합니다.', { exact: true });

  async function load(sourceCase) {
    await mode.selectOption(sourceCase);
    const [received] = await Promise.all([
      page.waitForResponse(`**/api/review/source?case=${sourceCase}`),
      requery.click(),
    ]);
    return (await received.json()).response;
  }

  const current = await load('mock');
  assert.equal(current.records[0].fields.housing_total.value, 0);
  await allEvidence.click();
  await zero.first().waitFor({ state: 'visible' });
  await inspector.waitFor({ state: 'visible' });
  console.log('PASS usable wire response renders an observed zero');

  // Requery with evidence open, using the server's stale fixture as the next response.
  const stale = await page.evaluate(async () => (await fetch('/api/review/source?case=stale')).json());
  assert.equal(stale.response.state, 'stale');
  assert.equal(stale.response.records[0].fields.housing_total.value, 0);
  stale.fixture_case = 'mock';
  await page.route('**/api/review/source?case=mock', route => route.fulfill({ json: stale }), { times: 1 });
  await requery.click();
  await page.getByText('자료 기준일을 확인해야 합니다. 이전 후보와 수치는 숨겼습니다.').waitFor({ state: 'visible' });
  for (const locator of [allEvidence, zero, inspector, candidates, empty]) assert.equal(await locator.count(), 0);
  assert.equal(await requery.isEnabled(), true);
  console.log('PASS stale wire rows stay hidden after requery with evidence open');

  await load('empty');
  await empty.waitFor({ state: 'visible' });
  assert.equal(await noMatches.count(), 0);

  for (const [state, message] of [
    ['auth_error', '자료 조회 인증에 문제가 있습니다.'],
    ['timeout', '자료 조회 시간이 초과되었습니다.'],
    ['version_changed', '자료 버전이 변경되었습니다.'],
  ]) {
    await load(state);
    await page.getByText(message).waitFor({ state: 'visible' });
    for (const locator of [empty, candidates, noMatches]) assert.equal(await locator.count(), 0);
  }

  const failed = await load('source_failure');
  await page.getByText('자료를 불러오지 못했습니다. 다시 조회하세요. 후보 건수는 확인할 수 없습니다.', { exact: true }).waitFor({ state: 'visible' });
  for (const locator of [empty, candidates, noMatches]) assert.equal(await locator.count(), 0);
  await page.getByRole('button', { name: '기록자료를 명시적으로 열기', exact: true }).click();
  const recorded = failed.fallback;
  const [row] = recorded.records;
  const name = row.fields.site_name.value;
  const candidate = candidates.getByRole('button', { name });
  await candidate.waitFor({ state: 'visible' });
  await page.getByText('명시적으로 선택한 기록 후보').waitFor({ state: 'visible' });
  const date = row.fields.site_name.evidence.reference_date;
  await page.getByText(`자료 출처 기록 자료 · 자료 기준일 ${date} · 전체 제공 범위 미검증`).waitFor({ state: 'visible' });
  assert.match(await candidate.innerText(), new RegExp(row.fields.site_name.evidence.source_id));
  console.log('PASS successful empty, source failure and explicit Recorded fallback');

  const sourceReads = [];
  page.on('request', request => {
    if (new URL(request.url()).pathname === '/api/review/source') sourceReads.push(request.url());
  });
  await confirmation.check();
  assert.equal(await connect.isEnabled(), true);
  for (const field of ['site_name', 'district', 'project_type']) {
    await search.fill(` ${row.fields[field].value} `);
    await submit.click();
    assert.equal(await candidate.count(), 1);
    await page.getByText('불러온 후보 1건 · 검색 일치 후보 1건', { exact: true }).waitFor({ state: 'visible' });
    assert.equal(await confirmation.isChecked(), true);
  }
  await search.fill('없는 후보 검색어');
  await search.press('Enter');
  await noMatches.waitFor({ state: 'visible' });
  await page.getByText('불러온 후보 1건 · 검색 일치 후보 0건', { exact: true }).waitFor({ state: 'visible' });
  for (const locator of [empty, candidates, inspector]) assert.equal(await locator.count(), 0);
  assert.equal(await confirmation.isChecked(), false);
  assert.equal(await connect.isEnabled(), false);

  await reset.click();
  assert.equal(await search.inputValue(), '');
  await candidate.waitFor({ state: 'visible' });
  assert.equal(await inspector.count(), 0);
  assert.equal(await connect.isEnabled(), false);
  await search.fill(row.fields.district.value);
  await submit.click();
  await candidate.click();
  assert.equal(await confirmation.isChecked(), false);
  assert.deepEqual(sourceReads, []);
  await confirmation.check();
  const [response] = await Promise.all([
    page.waitForResponse('**/api/review/sessions'),
    connect.click(),
  ]);
  assert.equal(response.ok(), true, await response.text());
  assert.deepEqual(response.request().postDataJSON(), {
    source_case: 'source_failure',
    source_snapshot: recorded.snapshot_id,
    site_id: row.site_id,
    use_fallback: true,
    confirm_assumptions: true,
  });
  const { view } = await response.json();
  assert.equal(view.mapping.site_id, row.site_id);
  assert.equal(view.mapping.site_version, row.version);
  assert.equal(view.source.snapshot_id, recorded.snapshot_id);
  await page.getByText('Plan·Finance 연결 완료 · 명시 선택').waitFor({ state: 'visible' });
  console.log('PASS local search, exclusion/reset and original Recorded Plan/Finance binding');
  const screening = page.locator('.d4-screening-layout');
  assert.equal(await screening.locator('.claim-overview dt').count(), 7);
  assert.equal(await screening.locator('.claim-overview details[open]').count(), 0);
  await screening.locator('.claim-warning').getByText(/^Rule OFF ·/).waitFor({ state: 'visible' });
  await screening.getByText('적용할 인가판본이 확인되지 않았습니다.', { exact: false }).waitFor({ state: 'visible' });
  await screening.getByRole('heading', { name: '다음에 확인할 자료' }).waitFor({ state: 'visible' });
  console.log('PASS seven Screening axes, legal boundary and visible next actions');
}

const browser = await chromium.launch({ executablePath: process.env.D4_CHROMIUM_EXECUTABLE });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  assert.equal(await page.evaluate(() => innerWidth), 1440);
  page.setDefaultTimeout(8000);
  await verifyAtlas(page);
} finally {
  await browser.close();
}
