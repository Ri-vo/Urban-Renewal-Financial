import assert from 'node:assert/strict';
import {test} from 'node:test';
import {claimExamples, describeClaim, formatQuantity, mayShowNumber, type Claim} from '../src/previews/evidence-and-claims/model';

const finance = claimExamples.find(claim => claim.axis === 'finance_input')!;
const legal = claimExamples.find(claim => claim.axis === 'legal')!;

test('유효 0과 미입력 null은 다른 출력과 후속 행동을 가진다', () => {
  assert.equal(formatQuantity(finance.quantity), '0 원');
  assert.equal(mayShowNumber(finance), true);
  const missing: Claim = {...finance, quantity: {kind: 'unknown', reason: '필수 비용 누락'}, availability: 'not_calculable'};
  assert.equal(formatQuantity(missing.quantity), '값 미확인');
  assert.equal(mayShowNumber(missing), false);
  assert.ok(describeClaim(missing).includes('미산정'));
});

test('이전 판본의 숫자와 Delta는 표시 가능 값이 아니다', () => {
  assert.equal(mayShowNumber({...finance, freshness: 'stale'}), false);
  assert.ok(describeClaim({...finance, freshness: 'stale'}).includes('이전 판본'));
});

test('정상 0건과 원천 장애는 독립적인 상태다', () => {
  const empty: Claim = {...claimExamples[0], availability: 'successful_empty'};
  const error: Claim = {...claimExamples[0], availability: 'source_error'};
  assert.deepEqual(describeClaim(empty), ['정상 조회 · 결과 0건']);
  assert.equal(mayShowNumber({...empty, quantity:{kind:'known',value:0,unit:'건'}}), true);
  assert.equal(mayShowNumber({...error, quantity:{kind:'known',value:0,unit:'건'}}), false);
  assert.equal(mayShowNumber({...empty, quantity:{kind:'known',value:1,unit:'건'}}), false);
  assert.deepEqual(describeClaim(error), ['원천 장애']);
});

test('법적 Rule OFF와 공간 권리 미확인은 다른 축을 차단한다', () => {
  assert.ok(describeClaim(legal).includes('법적 Rule OFF'));
  assert.ok(describeClaim(claimExamples.find(claim => claim.axis === 'spatial')!).includes('이용권 미확인'));
  assert.equal(claimExamples.find(claim => claim.axis === 'catalog')!.rule, 'not_applicable');
});
