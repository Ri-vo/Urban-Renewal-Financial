import test from 'node:test';
import assert from 'node:assert/strict';
import { proposalOverview } from '../src/features/deal-pipeline/proposal-overview';
import { draftKey } from '../src/features/deal-pipeline/pipeline';
import { reviewState } from '../src/state';
const a='00000000-0000-4000-8000-000000000001', b='00000000-0000-4000-8000-000000000002';
function draft(decision:'hold'|'continue') {
  const request={contract_version:'test',model_version:'test',plan:{site_id:'s',plan_id:'p',version:1,source_version:'v'},scenario:{site_id:'s',plan_id:'p',scenario_id:'x',version:1,plan_version:1},budget:{},finance:{}};
  return reviewState.saveInputs({case:'synthetic',restoreA:request,restoreB:request,decision,note:'PRIVATE_MEMO',decisionBasis:request});
}
test('same Site independently keyed proposals show their own saved decision, never notes or current Run claims',()=>{
  const values=new Map([[draftKey(a),draft('hold')],[draftKey(b),draft('continue')]]);
  const storage={getItem:(key:string)=>values.get(key)??null};
  assert.equal(proposalOverview(storage,a).decision,'보류');
  assert.equal(proposalOverview(storage,b).decision,'검토 계속');
  assert.equal(proposalOverview(storage,a).decisionCode,'hold'); assert.equal(proposalOverview(storage,b).decisionCode,'continue');
  for(const id of [a,b]) { const result=proposalOverview(storage,id); assert.equal(result.state,'saved'); assert.match(result.detail,/저장된 수동 판단/); assert.doesNotMatch(JSON.stringify(result),/PRIVATE_MEMO|result|closing_cash|current/); }
});
test('missing/corrupt/denied storage are separate, with no fallback to another proposal or legacy draft',()=>{
  const missing=proposalOverview({getItem:key=>key==='urban-review-react-context'?draft('hold'):null},a);
  assert.equal(missing.state,'empty');
  assert.equal(missing.decision,'미선택');
  for(const raw of ['{bad','{}']) { const result=proposalOverview({getItem:()=>raw},a); assert.equal(result.state,'unavailable'); assert.equal(result.decision,'확인 불가'); }
  assert.equal(proposalOverview({getItem:()=>{throw Error('blocked');}},a).state,'unavailable');
});
