import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { Sources } from '../src/features/market/MarketEvidenceSections';
import { appliedConditions } from '../src/features/market/MarketFilters';
import { MarketSummary } from '../src/features/market/MarketSummary';
import { currentAssumptionRow } from '../src/features/market/current-assumption-row';
import { marketEvidenceSchema } from '../src/features/market/market-contract';

function result(summary: unknown) {
  return marketEvidenceSchema.parse({ schema_version: 1, site: { key: 'fixture', names: ['합성'], sources: [] },
    indicators: { resale_market: { state: 'available' } }, finance: { automatic_application: false, status: 'evidence_only' },
    analysis: { state: 'partial_coverage', evidence_version: 'fixture', filters: {}, summary, complexes: [] } });
}

test('market cards preserve observed zero and use the complex-weighted distribution', () => {
  const html = renderToStaticMarkup(<MarketSummary result={result({ complex_count: 0, transaction_count: 0,
    complex_weighted_krw_per_exclusive_m2: { q1: 10, median: 20, q3: 30 },
    transaction_weighted_krw_per_exclusive_m2: { median: 999 } })} currentPerM2={0} />);
  assert.match(html, /0곳 · 0건/);
  assert.match(html, /20원/);
  assert.match(html, /10원–30원/);
  assert.match(html, /0원/);
  assert.doesNotMatch(html, /999원/);
});

test('missing distributions and an unmatched current assumption are not fabricated as zero', () => {
  const html = renderToStaticMarkup(<MarketSummary result={result(null)} currentPerM2={null} />);
  assert.match(html, /미확인/);
  assert.doesNotMatch(html, /0원|0건/);
});


test('market sources retain site links and omit detailed provenance metadata', () => {
  const evidence = result(null);
  Object.assign(evidence.indicators.resale_market, {
    source: { source_name: '국토교통부', reference_date: '2026-01-01', notice_number: '제2026-1호',
      source_url: 'https://example.org/notice', internal_id: 'private-marker', diagnostic: 'diagnostic-marker' },
    district_scope_provenance: { project_number: '공식-123', backend_extra: 'unexpected-marker' },
  });
  evidence.site.sources.push('https://example.org/site');
  const html = renderToStaticMarkup(<Sources evidence={evidence} />);
  assert.ok(html.includes('https://example.org/site'));
  assert.ok(html.includes('신축 프리미엄과 공고 분양가는 실거래 관측 가격에 포함되지 않습니다.'));
  for (const text of ['국토교통부', '2026-01-01', '제2026-1호', '공식-123', 'https://example.org/notice', 'p32-evidence-detail']) assert.ok(!html.includes(text));
  for (const text of ['private-marker', 'diagnostic-marker', 'unexpected-marker', 'internal_id']) assert.ok(!html.includes(text));
  const summary = renderToStaticMarkup(<MarketSummary result={evidence} currentPerM2={null} />);
  assert.ok(!summary.includes('fixture'));
});

test('empty and unavailable analyses retain distinct guidance', () => {
  const empty = result(null);
  if (!empty.analysis) throw new Error('missing fixture analysis');
  empty.analysis.state = 'empty';
  assert.match(renderToStaticMarkup(<MarketSummary result={empty} currentPerM2={null} />), /현재 조건에 맞는 거래가 없습니다/);
  const unavailable = result(null);
  if (!unavailable.analysis) throw new Error('missing fixture analysis');
  unavailable.analysis.state = 'unavailable';
  assert.match(renderToStaticMarkup(<MarketSummary result={unavailable} currentPerM2={null} />), /비교 거래 자료가 제공되지 않습니다/);
});


test('current price identification is independent of eligibility but rejects ambiguous or mismatched rows', () => {
  const product = { type_id: 'S60', private_m2: '60.00', allocation: 'general_sale', units: 5 };
  const row = { row_id: 's60', type_id: 'S60', units: 5, price_krw: 750000000 };
  assert.deepEqual(currentAssumptionRow([product], [row], '60', 'S60'), row);
  assert.equal(currentAssumptionRow([product], [row], '60.00000000000000001', 'S60'), null);
  assert.equal(currentAssumptionRow([product], [row], '60', 'different-type'), null);
  assert.equal(currentAssumptionRow([product, {...product}], [row], '60', 'S60'), null);
  assert.equal(currentAssumptionRow([product], [row, {...row, row_id: 'other'}], '60', 'S60'), null);
  assert.equal(currentAssumptionRow([product], [{...row, units: 4}], '60', 'S60'), null);
  assert.equal(currentAssumptionRow([product], [row], undefined, 'S60'), null);
  assert.equal(currentAssumptionRow([{...product, allocation: 'member'}], [row], '60', 'S60'), null);
});

test('current-project range plots the weighted median at its actual position and shows applied filters', () => {
  const evidence = result({ complex_weighted_krw_per_exclusive_m2: { q1: 8_800_000, median: 9_713_000, q3: 11_300_000 } });
  Object.assign(evidence.analysis!.filters, { months: 24, radius_m: 1000, area_min: '59', area_max: '85', age_max: 25 });
  const html = renderToStaticMarkup(<MarketSummary result={evidence} showCurrentRange />);
  assert.match(html, /left:36\.52(?:\d*)?%/);
  assert.match(appliedConditions(evidence.analysis!.filters), /반경 1,000m · 최근 24개월 · 전용 59~85㎡ · 건축연령 25년 이하/);
  assert.doesNotMatch(renderToStaticMarkup(<MarketSummary result={evidence} />), /p32-price-track/);
});

test('missing, flat and inconsistent price distributions do not create range markers', () => {
  for (const distribution of [{ q1: 10, q3: 30 }, { q1: 20, median: 20, q3: 20 }, { q1: 10, median: 40, q3: 30 }]) {
    const evidence = result({ complex_weighted_krw_per_exclusive_m2: distribution });
    const html = renderToStaticMarkup(<MarketSummary result={evidence} showCurrentRange />);
    assert.doesNotMatch(html, /p32-price-track/);
  }
});
