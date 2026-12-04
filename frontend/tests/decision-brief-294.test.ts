import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { sessionSchema, type ReviewRequest, type Session } from '../src/contracts';
import { DecisionBrief } from '../src/features/decision-brief/DecisionBrief';
import { priceSummary } from '../src/features/finance/price-rows';

function session() {
  const program = 'import json\nfrom services.x1_consumer.factory import build_pipeline\np=build_pipeline(calculate=False)\n' +
    "print(json.dumps(dict(session_id='test',event_version=0,view=p.view())))";
  return sessionSchema.parse(JSON.parse(execFileSync('python', ['-B', '-c', program], { cwd: '..', encoding: 'utf8' })));
}

const base = session();
const withRows = (rows: unknown): ReviewRequest => {
  const request = structuredClone(base.view.request);
  (request.scenario as unknown as { price_rows: unknown }).price_rows = rows;
  return request;
};
const brief = (props: { session?: Session | null; restoredRequest?: ReviewRequest }) => renderToStaticMarkup(createElement(DecisionBrief, {
  session: props.session ?? null, restoredRequest: props.restoredRequest, baseline: null, comparison: null,
  review: { decision: '', note: '' }, storageUnavailable: false, onRetrySave() {}, busy: false, editable: true, onChange() {},
}));
const row = (row_id: string, units: number | null, price_krw: number | null) => ({ row_id, type_id: row_id, units, price_krw });

test('#294 가격 행이 없거나(null·[]) 형식이 틀려도 화면은 던지지 않고 미입력으로 보인다', () => {
  for (const rows of [null, []]) {
    const html = brief({ restoredRequest: withRows(rows) });
    assert.match(html, /분양가/);
    assert.doesNotMatch(html, /평균 분양가/);
  }
  assert.deepEqual(priceSummary(withRows(null)), { kind: 'none' });
  assert.deepEqual(priceSummary(withRows([])), { kind: 'none' });
  assert.equal(priceSummary(withRows([{ row_id: 1 }])).kind, 'invalid');
});

test('#294 한 행은 그 행 가격, 여러 행은 세대수 가중 평균(원 단위 반올림), 빠지면 평균 미산정', () => {
  assert.deepEqual(priceSummary(withRows([row('A', 10, 500_000_000)])), { kind: 'single', price: 500_000_000 });
  // 손계산: (500,000,000×10 + 700,000,000×30) / (10+30) = 26,000,000,000 / 40 = 650,000,000원
  assert.deepEqual(priceSummary(withRows([row('A', 10, 500_000_000), row('B', 30, 700_000_000)])),
    { kind: 'weighted', price: 650_000_000, rows: 2, units: 40 });
  // 손계산: (100×1 + 101×2) / 3 = 302 / 3 = 100.67 → 101원(0.5원 이상 올림)
  assert.equal((priceSummary(withRows([row('A', 1, 100), row('B', 2, 101)])) as { price: number }).price, 101);
  // 손계산: (100×1 + 101×1) / 2 = 100.5 → 101원
  assert.equal((priceSummary(withRows([row('A', 1, 100), row('B', 1, 101)])) as { price: number }).price, 101);
  assert.deepEqual(priceSummary(withRows([row('A', 10, 500), row('B', null, 700)])),
    { kind: 'multiple', rows: 2, min: 500, max: 700 });
  assert.deepEqual(priceSummary(withRows([row('A', 10, 500), row('B', 5, null)])),
    { kind: 'multiple', rows: 2, min: 500, max: 500 });
  assert.deepEqual(priceSummary(withRows([row('A', 0, 500), row('B', 0, 700)])),
    { kind: 'multiple', rows: 2, min: 500, max: 700 });
});

test('#294 Decision Brief는 첫 행을 평균이라 부르지 않는다', () => {
  const weighted = brief({ restoredRequest: withRows([row('A', 10, 500_000_000), row('B', 30, 700_000_000)]) });
  assert.match(weighted, /세대수 가중 평균 분양가/);
  assert.match(weighted, /650,000,000원\/세대/);
  const missing = brief({ restoredRequest: withRows([row('A', 10, 500_000_000), row('B', null, 700_000_000)]) });
  assert.match(missing, /복수 가격 · 평균 미산정 \(2행, 5억원~7억원\)/);
  assert.doesNotMatch(missing, /평균 분양가/);
  const single = brief({ restoredRequest: withRows([row('A', 10, 500_000_000)]) });
  assert.doesNotMatch(single, /평균 분양가/);
  assert.match(single, /5억원\/세대/);
});

const observation = (label: string, value: string | number, unit: string, extra: Record<string, unknown> = {}) => ({
  label, value, unit, version: 'v', date: '2025-05-08', url: 'https://example.go.kr/notice', sha256: null,
  applied: true, status: 'observed', ...extra });

function project(spatial: unknown[], finance: unknown[]) {
  const current = structuredClone(base);
  (current.view.source as Record<string, unknown>).project_review = {
    catalog_id: 'edition:1', key: 'k', official_project_id: null, identity_url: null, catalog_date: null,
    status: 'partial', spatial, finance };
  return sessionSchema.parse(current);
}

test('#294 업무 항목은 안정 키로 고르고, 키가 없는 기존 기록은 표시 문구로 보조한다', () => {
  const keyed = brief({ session: project(
    [observation('일반분양 세대(공고)', 61, '세대', { field: 'general_sale_units' }),
     observation('획지 면적 합계(변경)', 1000, '㎡', { field: 'lot_area_total' }),
     observation('일반분양', 999, '세대', { field: 'total_units' })],
    [observation('계약상 공사 기간', 48, '개월', { field: 'construction_period_months' })]) });
  assert.match(keyed, /61/);
  assert.doesNotMatch(keyed, /999/);
  assert.match(keyed, /48/);
  assert.match(keyed, /획지 면적 합계\(변경\)/);
  const legacy = brief({ session: project(
    [observation('일반분양', 62, '세대'), observation('획지1', 500, '㎡')],
    [observation('공시상 공사기간 · 실제 착공일 기준', 47, '개월')]) });
  assert.match(legacy, /62/);
  assert.match(legacy, /47/);
  assert.match(legacy, /획지1/);
});
