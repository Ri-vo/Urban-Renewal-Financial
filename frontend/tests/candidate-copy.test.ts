import assert from 'node:assert/strict';
import test from 'node:test';
import { claimGuidance, sourceProblem } from '../src/features/site-selection/candidate-copy';

test('조회 성공 0건과 원천 오류별 행동을 구별한다', () => {
  assert.match(sourceProblem('empty'), /조회 결과가 없습니다/);
  for (const state of ['auth_error', 'timeout', 'source_failure', 'unexpected']) {
    assert.match(sourceProblem(state), /건수는 확인할 수 없습니다/);
    assert.doesNotMatch(sourceProblem(state), /조회 결과가 없습니다/);
  }
  assert.match(sourceProblem('auth_error'), /인증/);
  assert.match(sourceProblem('timeout'), /시간/);
  assert.match(sourceProblem('stale'), /이전 후보와 수치는 숨겼습니다/);
  assert.match(sourceProblem('version_changed'), /버전이 변경/);
});

test('서로 다른 식별·판본·공간 사유를 합치지 않는다', () => {
  assert.match(claimGuidance('official_identity', 'unknown', 'identity_binding_mismatch')!, /현재 선택과 일치하지/);
  assert.match(claimGuidance('administrative_edition', 'unknown', 'version_unverified')!, /효력일/);
  assert.match(claimGuidance('spatial', 'unknown', 'official_boundary_unverified')!, /경계·필지/);
  assert.match(claimGuidance('legal_applicability', 'blocked', 'needs_expert')!, /전문가 검토/);
});

test('확인된 축은 미확인으로 낮추지 않고 새 사유는 임의 해석하지 않는다', () => {
  assert.equal(claimGuidance('official_identity', 'eligible', 'verified_selected_site'), null);
  assert.match(claimGuidance('scenario', 'limited', 'scenario_only')!, /동일 사업지와 판본/);
  assert.match(claimGuidance('scenario', 'blocked', 'future_reason')!, /상세 근거/);
  assert.doesNotMatch(claimGuidance('scenario', 'blocked', 'future_reason')!, /자료가 없습니다|0원|적합/);
});

test('계산 미실행도 포함하는 stale을 입력 변경으로 단정하지 않는다', () => {
  const text = claimGuidance('scenario', 'blocked', 'stale')!;
  assert.match(text, /유효한 계산 결과가 없습니다/);
  assert.doesNotMatch(text, /바뀌었습니다/);
  assert.match(claimGuidance('scenario', 'blocked', 'not_calculable')!, /누락 항목과 지원 범위/);
});
