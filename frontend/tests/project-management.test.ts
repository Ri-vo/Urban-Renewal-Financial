import assert from 'node:assert/strict';
import test from 'node:test';
import { ganttGeometry, linkedSchedule, monthLabel, monthsAfter, monthsBefore, periodLabel, riskView, risks, schedule } from '../src/features/project-management/model';

test('timeline months map from 2026-11 across the year boundary', () => {
  assert.equal(monthLabel(0), '2026-11');
  assert.equal(monthLabel(2), '2027-01');
  assert.equal(periodLabel([5, 10]), '2027-04 ~ 2027-09');
});

test('changed forecast shows the shift, a dashed gap and a tag after the forecast bar', () => {
  const pf = ganttGeometry(schedule[3]);
  assert.equal(pf.tag?.text, '+3개월');
  assert.ok(pf.gap, 'gap between baseline end and forecast start');
  assert.ok(pf.forecast);
  assert.equal(pf.unconfirmed, null);
});

test('missing forecast is unconfirmed, not zero; milestone keeps its own label', () => {
  const start = ganttGeometry(schedule[5]);
  assert.equal(start.forecast, null);
  assert.ok(start.unconfirmed);
  assert.equal(start.tag?.text, '미확정');
  const bridge = ganttGeometry(schedule[6]);
  assert.equal(bridge.forecast, null);
  assert.ok(bridge.milestone);
  assert.equal(bridge.tag?.text, '만기 5/31');
});

test('selected schedule highlights its linked rows only', () => {
  assert.deepEqual(linkedSchedule(3), [5, 6]);
  assert.deepEqual(linkedSchedule(7), []);
});

test('assigning an owner moves an unassigned risk to in-progress', () => {
  const before = riskView(risks[0]);
  assert.equal(before.status, '담당 미지정');
  assert.equal(before.needsAssignment, true);
  const after = riskView(risks[0], { owner: '금융팀', due: '2026-12-15' });
  assert.equal(after.status, '조치 중');
  assert.equal(after.owner, '금융팀');
  assert.equal(after.needsAssignment, false);
});

test('unentered actuals stay distinct from a confirmed zero', () => {
  for (const rows of [monthsBefore, monthsAfter]) {
    assert.equal(rows[1].payment, '미입력');
    assert.equal(rows[1].balance, '미산정');
    assert.equal(rows[0].receipt, '확인된 0원');
  }
  assert.ok(monthsAfter.some(row => row.state === 'peak'));
  assert.ok(!monthsBefore.some(row => row.state === 'peak'));
});
