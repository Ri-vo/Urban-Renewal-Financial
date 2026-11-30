import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MarketSummary } from '../src/features/market/MarketSummary';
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
