import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { createApiClient } from '../src/api';
import { sourceSchema } from '../src/contracts';
import {
  briefEvidenceState, candidateEvidenceContext, evidenceContext, judgmentEvidence,
  projectCandidateEvidence, projectEvidence,
} from '../src/features/evidence/evidence-reader';
import { hideResult, reviewState } from '../src/state';

const siteId = 'seoul:OA-22856:1081';
const origin = process.argv[2];
const direct = origin ? null : JSON.parse(readFileSync(0, 'utf8'));
const api = createApiClient({
  fetch: (input, init) => {
    const path = String(input);
    if (origin) {
      return fetch(origin + path, init).catch(error => {
        console.error(init?.method ?? 'GET', origin + path, error.cause ?? error);
        throw error;
      });
    }
    const route = path.endsWith('/commands') ? 'calculated' : {
      '/api/review/source?case=recorded': 'recorded',
      '/api/review/source?case=stale': 'stale',
      '/api/review/sessions': 'selected',
      '/api/x1/sessions': 'assumed',
    }[path];
    assert.ok(route, `Unexpected test request: ${path}`);
    const [status, body] = direct[route];
    return Promise.resolve(Response.json(body, { status }));
  },
});

async function fixture() {
  const recorded = await api.source('recorded');
  const { response: source } = recorded;
  const candidate = source.records!.find(row => row.site_id === siteId)!;
  const session = await api.select({
    source_case: 'recorded', source_snapshot: source.snapshot_id, site_id: siteId,
    use_fallback: false, confirm_assumptions: true,
  });
  return { recorded, source, candidate, session };
}

function projectAll({ source, candidate, session }: Awaited<ReturnType<typeof fixture>>) {
  const context = candidateEvidenceContext(source, candidate);
  return [
    projectCandidateEvidence(source, context, context, 'site_name'),
    projectEvidence(session, evidenceContext(session, 'screening'), 'site_name'),
    projectEvidence(session, evidenceContext(session, 'brief'), 'site_name'),
  ];
}

const gazette = 'https://www.guro.go.kr/www/selectBbsNttView.do?bbsNo=667&key=1795&nttNo=';

test('Screening client consumes a Site-bound diagnostic over Review HTTP', { skip: !origin }, async () => {
  const { session } = await fixture();
  const observed = session.view.source.legal_notice_evidence!.history!.ratios[0];
  const evidence = { site_id: observed.site_id, scope: observed.scope, definition: observed.definition,
    edition: observed.edition, reference_date: observed.reference_date, source: observed.source,
    metric: observed.metric, approved_value: observed.approved_value,
    legal_site_area: observed.legal_site_area, building_footprint: observed.building_footprint,
    gross_floor_area: observed.gross_floor_area, far_floor_area: observed.far_floor_area };
  const result = await api.diagnoseRatio(session, evidence);
  assert.equal(result.comparison.state, 'non_comparable');
  assert.equal(result.comparison.reason, 'applicable_limit_unverified');
  assert.equal(result.comparison.delta, null);
  assert.equal(result.legal_status, 'needs_expert');
  assert.equal(result.legal_threshold, null);
  assert.equal(result.active_real_rules, 0);
  await assert.rejects(api.diagnoseRatio(session, { ...evidence, site_id: 'different-site' }),
    { kind: 'binding_mismatch' });
  await assert.rejects(api.diagnoseRatio(session, { ...evidence, approved_value: '404' }),
    { kind: 'binding_mismatch' });
  await assert.rejects(api.diagnoseRatio(session, { ...evidence, source_verified: true }),
    { kind: 'binding_mismatch' });
  const stale = structuredClone(session);
  stale.view.source.freshness.reference = 'stale';
  await assert.rejects(api.diagnoseRatio(stale, evidence), { kind: 'binding_mismatch' });
  const restricted = structuredClone(session);
  restricted.view.claim_boundary.usage_rights = 'restricted';
  await assert.rejects(api.diagnoseRatio(restricted, evidence), { kind: 'binding_mismatch' });
  const restrictedNotice = structuredClone(session);
  restrictedNotice.view.source.legal_notice_evidence!.history!.notices[0].usage_rights = 'restricted';
  await assert.rejects(api.diagnoseRatio(restrictedNotice, evidence), { kind: 'binding_mismatch' });
  const forged = createApiClient({ fetch: async () => Response.json({ ...result,
    binding: { ...result.binding, source_snapshot: 'different-snapshot' } }) });
  await assert.rejects(forged.diagnoseRatio(session, evidence), { kind: 'binding_mismatch' });
  const promoted = createApiClient({ fetch: async () => Response.json({ ...result, legal_status: 'approved' }) });
  await assert.rejects(promoted.diagnoseRatio(session, evidence), { kind: 'invalid_response' });
});

test('published comparison retains independent golden citations in Atlas, Screening and Brief', async () => {
  const data = await fixture();
  assert.equal(data.source.snapshot_id, data.session.view.snapshot_id);
  for (const projection of projectAll(data)) {
    assert.equal(projection.state, 'available');
    if (projection.state !== 'available') throw Error('missing Reader state');
    assert.ok(projection.notices);
    assert.equal(projection.notices.comparison, 'available');
    assert.deepEqual(projection.notices.notices.map(n => [
      n.number.match(/\d{4}-\d+/)?.[0], n.publication_date, n.official_url, n.pdf_page,
      n.section, n.observations.building_coverage_ratio_pct,
    ]), [
      ['2022-121', '2022-07-21', gazette + '139576', 33, '6', '20.07'],
      ['2025-134', '2025-08-14', gazette + '222799', 4, '6', '20.25'],
    ]);
  }
});

test('extended history remains bound and keeps approval attribution separate from arithmetic', async () => {
  const data = await fixture();
  for (const projection of projectAll(data)) {
    assert.equal(projection.state, 'available');
    if (projection.state !== 'available') throw Error('missing Reader state');
    const history = projection.notices?.history;
    assert.ok(history);
    assert.deepEqual(history.notices.map(notice => notice.edition), ['2018-257', '2022-121', '2025-134']);
    assert.equal(history.events.at(-1)?.document_status, 'official_nonpublic');
    assert.equal(history.events.at(-1)?.effective_date, null);
    assert.equal(history.edition_comparisons[0].attributed_approval, '2022-121');
    assert.equal(history.edition_comparisons[1].attributed_approval, null);
    assert.deepEqual(history.buildinghub.comparisons[2].counts, [7, 8]);
    assert.equal(history.buildinghub.reconciliation.candidate_gross_delta_m2, '16.3370');
    assert.ok(history.ratios.filter(row => row.metric === 'FAR').every(row =>
      row.calculated_percent === null && row.plan_limit === null));
  }
  const incorrect = structuredClone(data.session);
  incorrect.view.source.legal_notice_evidence!.history!.ratios[0].site_id = 'another-site';
  const projection = projectEvidence(incorrect, evidenceContext(incorrect, 'screening'), 'site_name');
  assert.equal(projection.state, 'available');
  if (projection.state !== 'available') throw Error('missing Reader state');
  assert.equal(projection.notices?.history, undefined);
  assert.equal(projection.notices?.notices.length, 2);
});

test('2026 change metadata leaves body, disclosure, scope and effective date independent', async () => {
  for (const projection of projectAll(await fixture())) {
    assert.equal(projection.state, 'available');
    if (projection.state !== 'available') throw Error('missing Reader state');
    const change = projection.notices?.change_record;
    assert.equal(change?.number, '도시개발과-8442');
    assert.equal(change?.document_access, 'contents_unavailable');
    assert.equal(change?.current_disclosure_status, null);
    assert.equal(change?.change_details, null);
    assert.equal(change?.effective_date, null);
  }
});

test('unresolved applicability holds legal determination and keeps Finance eligibility independent', async () => {
  for (const projection of projectAll(await fixture())) {
    assert.equal(projection.state, 'available');
    if (projection.state !== 'available') throw Error('missing Reader state');
    assert.equal(projection.notices?.currentApplicability, 'unresolved');
    assert.deepEqual(projection.notices?.workflowImpact,
      { legalDetermination: 'hold', assumedFinance: 'existing_eligibility' });
    assert.equal(projection.applicability?.threshold, null);
    assert.equal(projection.applicability?.ruleActive, false);
    assert.equal(projection.applicability?.status, 'needs_expert');
  }
  const assumed = await api.create('synthetic');
  assert.equal(assumed.view.legal_status, 'needs_expert');
  assert.equal(reviewState.canCalculate(assumed, { busy: false, needsRefresh: false, footprintValid: true }), true);
  assert.equal(reviewState.canCalculate(assumed, { busy: false, needsRefresh: false, footprintValid: false }), false);
  const calculated = await api.command(assumed, { operation: 'calculate' }, undefined, '00000000-0000-4000-8000-000000000010');
  assert.ok(reviewState.currentResult(calculated));
  const { session } = await fixture();
  assert.deepEqual(session.view.request.plan.areas, assumed.view.request.plan.areas);
  assert.deepEqual(session.view.request.scenario.price_rows, assumed.view.request.scenario.price_rows);
});

test('revision-only recheck preserves saved judgment and strips previous results', async () => {
  const { session } = await fixture();
  const savedEvidence = judgmentEvidence(session);
  assert.ok(savedEvidence?.noticeVersion);
  const encoded = reviewState.saveInputs({
    case: 'gocheok_hold', restoreA: session.view.request, restoreB: session.view.request,
    decision: 'hold', note: 'manual judgment', judgmentEvidence: savedEvidence, sourceSnapshot: session.view.snapshot_id,
  });
  const restored = reviewState.restoreInputs(encoded)!;
  assert.equal(restored.decision, 'hold');
  assert.equal(restored.sourceSnapshot, session.view.snapshot_id);
  assert.deepEqual(restored.judgmentEvidence, savedEvidence);
  assert.equal(briefEvidenceState(restored.judgmentEvidence, session).recheck, null);

  const missing = structuredClone(session);
  delete missing.view.source.legal_notice_evidence;
  assert.equal(briefEvidenceState(restored.judgmentEvidence, missing).recheck, 'evidence_changed');

  const changed = structuredClone(session);
  changed.view.source.legal_notice_evidence!.version = 'b'.repeat(64);
  const brief = briefEvidenceState(restored.judgmentEvidence, changed);
  assert.equal(brief.recheck, 'evidence_changed');
  assert.equal(brief.current?.snapshot, savedEvidence.snapshot);
  assert.equal(brief.current?.noticeVersion, 'b'.repeat(64));
  assert.deepEqual(brief.historical, savedEvidence);
  assert.deepEqual(projectEvidence(changed, evidenceContext(session, 'brief'), 'site_name'),
    { state: 'stale', reason: 'context_changed' });

  const legacy = JSON.parse(encoded);
  delete legacy.judgmentEvidence;
  const assumed = await api.create('synthetic');
  const previous = await api.command(assumed, { operation: 'calculate' }, undefined, '00000000-0000-4000-8000-000000000010');
  assert.ok(reviewState.currentResult(previous));
  Object.assign(legacy, { result: previous.view.result, delta: 42, legalConclusion: 'pass' });
  const old = reviewState.restoreInputs(JSON.stringify(legacy))!;
  assert.equal(old.decision, 'hold');
  assert.equal(briefEvidenceState(old.judgmentEvidence, changed).historical, null);
  for (const key of ['result', 'delta', 'legalConclusion']) assert.equal(Object.hasOwn(old, key), false);
  const hidden = hideResult(previous);
  assert.equal(reviewState.currentResult(hidden), null);
  assert.equal(hidden.view.legal_status, 'needs_expert');
  assert.equal(hidden.view.claim_boundary.legal_threshold, null);
});

test('stale, rebound and restricted evidence cannot expose old values or URLs', async () => {
  const { recorded, source, candidate, session } = await fixture();
  const opened = candidateEvidenceContext(source, candidate);
  const newer = { ...source, snapshot_id: 'c'.repeat(64) };
  assert.equal(projectCandidateEvidence(newer, opened, opened, 'site_name').state, 'stale');
  assert.equal(projectCandidateEvidence({ ...source, freshness: { ...source.freshness, reference: 'stale' } },
    opened, opened, 'site_name').state, 'unavailable');
  const siteChanged = { ...candidate, version: 'd'.repeat(64) };
  const current = candidateEvidenceContext({ ...source, records: [siteChanged] }, siteChanged);
  assert.equal(projectCandidateEvidence({ ...source, records: [siteChanged] }, current, opened, 'site_name').state, 'stale');
  const stale = (await api.source('stale')).response;
  assert.equal(stale.legal_notice_evidence, undefined);

  const changed = structuredClone(session);
  const context = evidenceContext(session, 'screening');
  changed.view.claim_boundary.usage_rights = 'restricted';
  assert.deepEqual(projectEvidence(changed, context, 'site_name'), { state: 'unavailable', reason: 'rights_restricted' });
  assert.equal(judgmentEvidence(changed), null);

  const raw = structuredClone(recorded);
  Object.assign(raw.response.legal_notice_evidence!, { usage_rights: 'restricted' });
  const restricted = sourceSchema.parse(raw).response;
  const restrictedContext = candidateEvidenceContext(restricted, candidate);
  const projection = projectCandidateEvidence(restricted, restrictedContext, restrictedContext, 'site_name');
  assert.equal(projection.state, 'available');
  if (projection.state === 'available') assert.equal(projection.notices, null);

  const restrictedNotice = structuredClone(session);
  Object.assign(restrictedNotice.view.source.legal_notice_evidence!.notices[0], { usage_rights: 'revoked' });
  assert.deepEqual(projectEvidence(restrictedNotice, context, 'site_name'),
    { state: 'stale', reason: 'context_changed' });

  const invalidUrl = structuredClone(recorded);
  invalidUrl.response.legal_notice_evidence!.notices[0].official_url = 'not a URL';
  assert.equal(sourceSchema.parse(invalidUrl).response.legal_notice_evidence, undefined);

  const differentSite = structuredClone(session);
  differentSite.view.source.legal_notice_evidence!.site_id = 'different-site';
  const wrongSite = projectEvidence(differentSite, context, 'site_name');
  assert.deepEqual(wrongSite, { state: 'stale', reason: 'context_changed' });

  const zero = structuredClone(session);
  const row = zero.view.source.records![0];
  row.fields.bcr = { value: 0, evidence: { status: 'observed' } };
  const zeroProjection = projectEvidence(zero, context, 'bcr');
  assert.equal(zeroProjection.state, 'available');
  if (zeroProjection.state === 'available') assert.equal(zeroProjection.observation.value, 0);
  row.fields.bcr.value = null;
  const unknownProjection = projectEvidence(zero, context, 'bcr');
  assert.equal(unknownProjection.state, 'available');
  if (unknownProjection.state === 'available') assert.equal(unknownProjection.observation.value, null);
});
