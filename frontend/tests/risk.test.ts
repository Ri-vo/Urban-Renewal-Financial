import assert from 'node:assert/strict';
import test from 'node:test';
import { riskRunRequest } from '../src/risk-contract';
import { riskChange, riskValues } from '../src/risk-input';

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
