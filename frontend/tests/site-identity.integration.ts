import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { createApiClient } from '../src/api';
import { addDeal, draftKey, emptyPipeline, identityFromSession, identityStatus, siteReferences, withBoundDraft } from '../src/features/deal-pipeline/pipeline';
import { reviewState } from '../src/state';
import type { Session } from '../src/contracts';

const origin = process.argv[2];
const api = createApiClient({ fetch: (path, options) => fetch(new URL(String(path), origin), options) });
const { response } = await api.source('recorded');
const sessions = new Map<string, Session>();
const drafts = new Map<string, string>();
let pipeline = emptyPipeline();

for (const row of response.records!) {
  const selected = await api.select({ source_case: 'recorded', source_snapshot: response.snapshot_id,
    site_id: row.site_id, use_fallback: false, confirm_assumptions: true });
  const name = row.site_id.split(':')[1];
  const session = name === 'first' || name === 'second'
    ? await api.command(selected, { operation: 'calculate' }, undefined, randomUUID()) : selected;
  const { identity, identityReason } = identityFromSession(session);
  assert.equal(session.view.actual_project_verified, false);
  assert.equal(session.view.legal_status, 'needs_expert');
  assert.equal(session.view.source.records![0].fields.source_code.evidence.status, 'assumed');
  const id = randomUUID();
  sessions.set(name, session);
  pipeline = addDeal(pipeline, {
    local_deal_id: id, display_name: String(row.fields.site_name.value), provenance: row.site_id,
    entry_origin: 'atlas', official_id_hint: '', lifecycle: 'active', created_at: '2026-11-15',
    identity, identityReason,
  });
  drafts.set(draftKey(id), reviewState.saveInputs({
    case: 'gocheok_hold', restoreA: selected.view.request, restoreB: session.view.request,
    decision: name === 'first' ? 'continue' : 'hold', note: name,
    sourceSelection: selected.source_selection, sourceSnapshot: selected.view.snapshot_id,
  }));
}

const [first, second, different, amendment, missing, stale, otherSelection] = pipeline.cases;
const references = siteReferences({ ...pipeline,
  cases: pipeline.cases.map(deal => withBoundDraft(deal, drafts.get(draftKey(deal.local_deal_id))!)) });
// aa2821f(12-03) 뒤로 공유 Site 참조 키는 공식 ID·관할·사업범위만 쓰고 인가판본은 제안별 근거로 남긴다.
// 그래서 판본만 다른 amendment는 first·second와 같은 참조로 묶여 참조는 2개(A: 3건, B: 1건)다
// (frontend/src/features/deal-pipeline/pipeline.ts의 siteReference,
//  frontend/tests/pipeline.test.ts 'separate proposal editions share a verified project ...').
assert.equal(references.size, 2);
const shared = [...references.values()].find(group => group.caseIds.length === 3)!;
assert.deepEqual(shared.caseIds, [first.local_deal_id, second.local_deal_id, amendment.local_deal_id]);
assert.equal(withBoundDraft(first, drafts.get(draftKey(second.local_deal_id))!).identity, null);
assert.equal(shared.evidenceRefs.length, 3);
assert.equal(pipeline.cases.length, 7);
assert.equal(new Set(pipeline.cases.map(deal => deal.display_name)).size, 1);
assert.equal(different.identity?.officialId, 'synthetic-official-B');
assert.match(identityStatus(different, pipeline.cases, references), /공식 Site ID가 다름/);
assert.equal(amendment.identity?.edition, 'synthetic-edition-2');
// 판본 값은 제안에 그대로 남고(위 줄), 상태는 '근거 불일치'가 아니라 같은 Site 참조 통합으로 표시된다.
assert.match(identityStatus(amendment, pipeline.cases, references), /동일 Site 참조 통합/);
assert.equal(missing.identity, null);
assert.match(missing.identityReason, /검증 근거 부족/);
for (const deal of [stale, otherSelection]) {
  assert.equal(deal.identity, null);
  assert.match(deal.identityReason, /결속 불일치/);
}

const originals = [sessions.get('first')!, sessions.get('second')!];
const refreshed = await Promise.all(originals.map(session => api.refresh(session)));
assert.notEqual(refreshed[0].session_id, refreshed[1].session_id);
for (const [index, deal] of [first, second].entries()) {
  const name = index === 0 ? 'first' : 'second';
  const stored = reviewState.restoreInputs(drafts.get(draftKey(deal.local_deal_id))!);
  assert.equal(stored?.note, name);
  assert.equal(stored?.decision, index === 0 ? 'continue' : 'hold');
  assert.equal(deal.provenance, 'synthetic-identity:' + name);
  assert.equal(stored?.restoreB.plan.site_id, deal.provenance);
  assert.equal(stored?.restoreB.scenario.site_id, deal.provenance);
  // 분석 초기화 B-1(a145f6c, #285) 뒤로 기록 사업지 선택은 미확인 값으로 시작하므로 계산은 blocked_missing_inputs다
  // (services/review_ui/API_CONTRACT.md '분석 초기화 (B-1)', tests/test_review_ui.py:366). 재조회해도 결과는 그대로다.
  assert.equal(refreshed[index].view.result?.status, 'blocked_missing_inputs');
  assert.deepEqual(refreshed[index].view.result, originals[index].view.result);
}
const conflicting = structuredClone(refreshed[0]);
const evidence = conflicting.view.source.records![0].verified_site_identity as object;
conflicting.view.claim_boundary.verified_site_identity = {
  ...evidence, official_site_id: 'conflicting',
};
assert.equal(identityFromSession(conflicting).identity, null);

console.log('PASS B1 synthetic selection -> Review HTTP -> React identity, 2 references and 7 independent deals');
