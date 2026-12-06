import assert from 'node:assert/strict';
import test from 'node:test';
import { baselineRiskValue, riskRunRequest, riskUnit, salePriceScope } from '../src/features/risk/risk-contract';
import type { Session } from '../src/contracts';
import { percentageFraction, percentageText, isValidReverseRule, ratioMetric, serializeReverseTargets } from '../src/features/risk/ReverseUnderwriting';
import { isRiskGoalSupported } from '../src/features/risk/RiskWorkspace';
import { riskChange, riskValues } from '../src/features/risk/risk-input';

test('percent and bp inputs produce exact ordered absolute values, including zero', () => {
  assert.deepEqual(riskValues('10, -100, 0', 'sale_price', 'percent', 10), [11, 0, 10]);
  assert.deepEqual(riskValues('50\n-1200, 0, 50', 'interest_rate', 'basis_points', 1200), [1250, 0, 1200, 1250]);
  assert.deepEqual(riskValues('50, -50, 0', 'construction_cost', 'percent', '2.0e-2'), ['0.03', '0.01', '0.02']);
  assert.equal(riskChange('0.020', '0.030'), '0.01');
  assert.equal(riskChange(1200, 0), '-1200');
  assert.equal(riskChange('0.020', '0.02'), '0');
});

test('invalid units, ranges and precision never silently round or turn blanks into zero', () => {
  assert.equal(riskValues('5', 'sale_price', 'percent', 10), null);
  assert.equal(riskValues('1.1', 'interest_rate', 'basis_points', 0), null);
  assert.equal(riskValues('1', 'interest_rate', 'percent', 1200), null);
  assert.equal(riskValues('0.000000001', 'construction_cost', 'absolute', '0.02'), null);
  assert.equal(riskValues('0, ', 'sale_price', 'absolute', 10), null);
  assert.equal(riskValues('-1', 'sale_price', 'absolute', 10), null);
  assert.equal(riskValues('9007199254740992', 'sale_price', 'absolute', 10), null);
  assert.equal(riskValues(Array(65).fill('0').join(','), 'sale_price', 'absolute', 10), null);
  const body = { operation_id: 'one', variable: 'interest_rate', values: [0], goal: null };
  assert.ok(riskRunRequest.safeParse(body).success);
  assert.ok(!riskRunRequest.safeParse({ ...body, values: [null] }).success);
  assert.ok(!riskRunRequest.safeParse({ ...body, second_axis: 'sale_price' }).success);
});

test('sale-price disclosure names the single affected row and excludes all other rows', () => {
  const sample = {
    view: {
      request: {
        scenario: {
          price_rows: [
            { row_id: 'S01-1', units: 1, price_krw: 957700000 },
            { row_id: 'S01-2', units: 18, price_krw: 987900000 },
          ],
        },
      },
    },
  } as unknown as Session;
  const label = salePriceScope(sample);
  assert.match(label, /첫 번째 가격 행/);
  assert.match(label, /S01-1/);
  assert.match(label, /1세대만 변경/);
  assert.match(label, /나머지 1개 가격 행은 유지/);
  assert.match(label, /전체 가격표 일괄 변경은 미지원/);
});

import { graphPoints, numericMetric, rangeText, integerGraphPosition, ratioGraphPositions } from '../src/features/risk/reverse-graph';
import type { ReverseResult } from '../src/features/risk/reverse-contract';
test('UI-D3 plots actual numeric points including separated feasible regions, never invents missing or boolean metrics', () => {
  const result: ReverseResult = { status: 'incomplete', best: '30', regions: [['10','10'],['30','30']], evaluations: [
    {value:'10',state:'feasible',metrics:{scoped_margin_after_finance:'50', construction_cost_coverage_ratio:{numerator:'1',denominator:'5'},no_modeled_cash_shortfall:true}},
    {value:'20',state:'unknown',metrics:{scoped_margin_after_finance:null}},
    {value:'30',state:'feasible',metrics:{scoped_margin_after_finance:'-10'}},
    {value:'40',state:'infeasible',metrics:{scoped_margin_after_finance:'0'}},
  ]};
  assert.deepEqual(graphPoints(result,'scoped_margin_after_finance').map(p => [p.value,p.y,p.state]), [['10',50,'feasible'],['30',-10,'feasible'],['40',0,'infeasible']]);
  assert.equal(graphPoints(result,'construction_cost_coverage_ratio')[0].y, 20);
  assert.equal(graphPoints(result,'no_modeled_cash_shortfall').length,0);
  assert.equal(numericMetric('1/5','construction_cost_coverage_ratio'),20);
  assert.equal(numericMetric('true','no_modeled_cash_shortfall'),null);
});


test('reverse profit-margin percentages keep exact API fractions', () => {
  for (const [raw, expected] of [['10', '1/10'], ['12.5', '1/8'], ['-2.75', '-11/400'], ['.01', '1/10000'], ['0', '0/1'], ['-0', '0/1'], ['100', '1/1']]) {
    assert.equal(percentageFraction(raw), expected);
    const shown = percentageText(expected);
    assert.equal(shown.approximate, false);
    assert.equal(percentageFraction(shown.text), expected);
  }
  for (const raw of ['', '1e-2', '1/3', '-']) assert.equal(percentageFraction(raw), '');
  assert.equal(percentageText('1/3').approximate, true);
  assert.equal(percentageText('-1/3').approximate, true);
  assert.doesNotMatch(percentageFraction('0.00000000000001'), /^-?\d{1,16}\/[1-9]\d{0,15}$/);

  assert.equal(ratioMetric('construction_cost_coverage_ratio'), true);
  assert.equal(ratioMetric('construction_and_financing_cost_coverage_ratio'), true);
  assert.equal(ratioMetric('profit_margin'), false);
  const rules = [
    { metric: 'construction_cost_coverage_ratio', op: '>=', value: percentageFraction('12.5'), percentDraft: '12.5' },
    { metric: 'construction_and_financing_cost_coverage_ratio', op: '<=', value: percentageFraction('25'), percentDraft: '25' },
  ];
  assert.equal(rules.every(isValidReverseRule), true);
  assert.deepEqual(serializeReverseTargets(rules), [
    { metric: 'construction_cost_coverage_ratio', op: '>=', value: { numerator: '1', denominator: '8' } },
    { metric: 'construction_and_financing_cost_coverage_ratio', op: '<=', value: { numerator: '1', denominator: '4' } },
  ]);
  assert.equal(isValidReverseRule({ metric: 'construction_cost_coverage_ratio', op: '>=', value: percentageFraction('abc'), percentDraft: 'abc' }), false);

  assert.equal(isRiskGoalSupported({ status: 'blocked_missing_inputs', scoped_metrics: { scoped_margin_after_finance: 100 } } as any, 'scoped_margin_after_finance'), true);
  assert.equal(isRiskGoalSupported({ status: 'blocked_missing_inputs', scoped_metrics: { scoped_margin_after_finance: 100 } } as any, 'maximum_cash_deficit'), false);
  assert.equal(isRiskGoalSupported({ status: 'calculated', economics: { scoped_margin_after_finance: 100 }, maximum_cash_deficit: 0 } as any, 'maximum_cash_deficit'), true);
});

test('reverse regions describe only evaluated points within the search', () => {
  assert.equal(rangeText([['10','30']], '30', {lower:'10',upper:'30'}), '10~30 (검색 범위 10~30)');
  assert.equal(rangeText([['10','10'],['30','30']], '30', {lower:'10',upper:'40'}), '30');
});

test('graph retains neighboring integer values above binary safe precision', () => {
  assert.equal(integerGraphPosition('9007199254740993', '9007199254740992', '9007199254740994'), 0.5);
  assert.equal(integerGraphPosition('9007199254740994', '9007199254740992', '9007199254740994'), 1);
});

test('graph distinguishes closely spaced exact ratios', () => {
  assert.deepEqual(ratioGraphPositions(['9007199254740992/10000000000000000', '9007199254740993/10000000000000000', '9007199254740994/10000000000000000']), [0, 0.5, 1]);
});


test('reverse application remains owned through comparison failure and transfers on retry', async () => {
  const { retainAlternative, takeAlternatives, transferAlternative } = await import('../src/features/risk/reverse-session');
  const origin = { session_id: 'origin' } as Session;
  const alternative = { session_id: 'alternative' } as Session;
  const pending = new Map<string, Session[]>();
  retainAlternative(pending, origin, alternative); // compare failed; backend will replay this session
  retainAlternative(pending, origin, alternative); // idempotent retry
  assert.deepEqual(pending.get('origin'), [alternative]);
  transferAlternative(pending, origin, alternative); // compare succeeded; caller owns it
  assert.deepEqual(takeAlternatives(pending, origin), []);
  retainAlternative(pending, origin, alternative);
  assert.deepEqual(takeAlternatives(pending, origin), [alternative]); // origin closed or changed
  assert.deepEqual(takeAlternatives(pending, origin), []);
});


test('footprint assumptions stay separate from the comparison baseline and undo source', async () => {
  const { capturePlan, planFootprint, withFootprintAssumption } = await import('../src/features/spatial-studio/studio-model');
  const original = { plan: { site_id: 's', evidence_status: 'observed', areas: { building_footprint_m2: '100', other: 'kept' } } } as unknown as Session['view']['request'];
  const a0 = { view: { request: original, snapshot_id: 'snap', mapping: { site_id: 's', site_version: 'v1' } } } as unknown as Session;
  const b1 = withFootprintAssumption(original, '120');
  const b1session = { ...a0, view: { ...a0.view, request: b1 } };
  const baseline = capturePlan(b1session, b1);
  const b2 = withFootprintAssumption(b1, '100');
  assert.equal(planFootprint(baseline.request), '120');
  assert.equal(planFootprint(b2), '100');
  assert.equal(b2.plan.evidence_status, 'assumed');
  assert.equal(original.plan.evidence_status, 'observed');
  assert.equal((b2.plan.areas as {other: string}).other, 'kept');
  assert.equal(planFootprint(original), '100'); // an undo restores the original snapshot, not the comparison baseline
});

test('#302 an explicit construction total varies the whole-KRW total, never the absent rate', () => {
  const view = (request: Record<string, unknown>) => ({ view: { request: { scenario: {}, finance: {}, ...request } } }) as unknown as Session;
  const total = view({ scenario: { construction_rate_krw_m2: null },
    p33_construction_total: { value: 580, unit: 'KRW', status: 'assumed', as_of: '2026-11-05', note: 'n' } });
  const rate = view({ scenario: { construction_rate_krw_m2: '0.02' } });
  assert.equal(riskUnit(total, 'construction_cost'), 'KRW');
  assert.equal(baselineRiskValue(total, 'construction_cost'), 580);
  assert.equal(riskUnit(rate, 'construction_cost'), 'KRW/m2');
  assert.equal(baselineRiskValue(rate, 'construction_cost'), '0.02');
  // +10% of 580 KRW = 638 KRW; 0% keeps 580. Rate basis: 0.02 x 1.1 = 0.022 KRW/m2.
  assert.deepEqual(riskValues('10, 0', 'construction_cost', 'percent', 580, 'KRW'), [638, 580]);
  assert.deepEqual(riskValues('10', 'construction_cost', 'percent', '0.02', 'KRW/m2'), ['0.022']);
  // 591 x 1.05 = 620.55 is not a whole won: refused instead of rounded.
  assert.equal(riskValues('5', 'construction_cost', 'percent', 591, 'KRW'), null);
});
