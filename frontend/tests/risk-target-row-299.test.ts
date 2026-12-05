import assert from 'node:assert/strict';
import test from 'node:test';
import {
  baselineRiskValue, priceRowOptions, riskRunRequest, riskTargetMatches, salePriceScope,
} from '../src/features/risk/risk-contract';
import type { RiskGroup, RiskRequest } from '../src/features/risk/risk-contract';
import type { Session } from '../src/contracts';

// 같은 유형의 두 층: 1층 10세대 × 1,000원, 2층 30세대 × 1,100원 (일반분양 43,000원).
const session = (rows: unknown[]) => ({ view: { request: { scenario: { price_rows: rows } } } }) as unknown as Session;
const rows = [
  { row_id: 'A-1F', type_id: 'A', floor: '1층', units: 10, price_krw: 1000 },
  { row_id: 'A-2F', type_id: 'A', floor: '2층', units: 30, price_krw: 1100 },
];

test('#299 a sale-price run may name its target row; other axes may not', () => {
  const body = { operation_id: 'one', variable: 'sale_price', values: [990], goal: null };
  assert.ok(riskRunRequest.safeParse(body).success);
  assert.ok(riskRunRequest.safeParse({ ...body, row_id: 'A-2F' }).success);
  assert.ok(!riskRunRequest.safeParse({ ...body, row_id: '' }).success);
  assert.ok(!riskRunRequest.safeParse({ ...body, variable: 'interest_rate', row_id: 'A-2F' }).success);
});

test('#299 the selected row supplies the baseline value; without a choice the first row does', () => {
  const two = session(rows);
  assert.equal(baselineRiskValue(two, 'sale_price'), 1000);
  assert.equal(baselineRiskValue(two, 'sale_price', 'A-2F'), 1100);
  assert.equal(baselineRiskValue(two, 'sale_price', 'missing'), null);
  // 손계산: 2층만 −10% → 990. 10×1,000 + 30×990 = 39,700 (기준 43,000).
  assert.equal(10 * 1000 + 30 * Math.round(1100 * 0.9), 39_700);
});

test('#299 options and disclosure name the type, floor and units of the actual target', () => {
  const two = session(rows);
  assert.deepEqual(priceRowOptions(two).map(row => row.label), ['A · 1층 · 10세대', 'A · 2층 · 30세대']);
  const label = salePriceScope(two, 'A-2F');
  assert.match(label, /선택한 가격 행 \(A-2F · A · 2층\) · 30세대만 변경/);
  assert.match(label, /나머지 1개 가격 행은 유지/);
  assert.doesNotMatch(label, /첫 번째/);
  assert.match(salePriceScope(two, 'A-1F'), /첫 번째 가격 행 \(A-1F · A · 1층\) · 10세대만 변경/);
  const single = session([{ row_id: 'S01-1', type_id: 'S01', units: 1, price_krw: 9 }]);
  assert.equal(priceRowOptions(single).length, 1);
  assert.match(salePriceScope(single), /첫 번째 가격 행 \(S01-1 · S01\) · 1세대만 변경/);
});

test('#299 a group is accepted only for the row that was requested', () => {
  const two = session(rows);
  const request = { operation_id: 'o', variable: 'sale_price', values: [990], goal: null, row_id: 'A-2F' } as RiskRequest;
  const group = (row_id: string | null, target: string | null) => ({
    row_id, target_row: target && { row_id: target, type_id: 'A', floor: target === 'A-2F' ? '2층' : '1층', units: 30 },
  }) as unknown as RiskGroup;
  assert.ok(riskTargetMatches(group('A-2F', 'A-2F'), two, request));
  assert.ok(!riskTargetMatches(group('A-2F', 'A-1F'), two, request));
  assert.ok(!riskTargetMatches(group(null, 'A-1F'), two, request));
  const legacy = { ...request, row_id: undefined };
  assert.ok(riskTargetMatches(group(null, 'A-1F'), two, legacy));
  assert.ok(!riskTargetMatches(group(null, 'A-2F'), two, legacy));
  // An unresolved target carries no row and no numbers.
  assert.ok(riskTargetMatches(group('missing', null), two, { ...request, row_id: 'missing' }));
});

test('#299 a first row without a unit count still supplies its price as before', () => {
  assert.equal(baselineRiskValue(session([{ row_id: 'S01-1', price_krw: 9 }]), 'sale_price'), 9);
});
