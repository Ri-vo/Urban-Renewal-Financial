import { test } from 'node:test';
import assert from 'node:assert/strict';
import { areaLabel, axes, candidates, sourceProjection, unavailable } from '../src/previews/atlas-screening/model';
test('D4 keeps unknown, explicit zero and stale distinct',()=>{
  assert.equal(areaLabel(null,'normal'),'미확인 — 0 아님');
  assert.equal(areaLabel(0,'normal'),'0 ㎡');
  assert.equal(areaLabel(24800,'stale'),'이전 값 숨김');
});
test('D4 does not promote document observations into legal or finance eligibility',()=>{
  for(const state of ['normal','recorded','rights','unsupported','missing','stale'] as const){
    const rows=axes(candidates[0],state);
    assert.equal(rows.length,7);assert.equal(rows[4][1],'Rule OFF');
    assert.equal(rows[5][1],'가정으로 분리');
    assert.equal(sourceProjection(candidates[0]).site_id,'MOCK-001');
  }
});
test('source failure and successful zero both retire detail without equating their meanings',()=>{
  for(const state of ['loading','empty','error','outside'] as const)assert.equal(unavailable(state),true);
  for(const state of ['rights','stale','recorded'] as const)assert.equal(unavailable(state),false);
});
