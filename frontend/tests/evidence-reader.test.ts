import assert from 'node:assert/strict';
import test from 'node:test';
import { sessionSchema } from '../src/contracts';
import { evidenceContext, evidenceUrl, projectEvidence } from '../src/features/evidence/evidence-reader';

function fixture() {
  const snapshot = 'a'.repeat(64);
  const axis = { state: 'unknown', reason: 'needs_expert', source: [], as_of: [], scope: 'unknown', next_action: 'obtain_evidence' };
  return sessionSchema.parse({ session_id: 'session-a', event_version: 0, view: {
    contract_version: 'x1-session-candidate-1', revision: 1, request_sequence: 1,
    snapshot_id: snapshot, mode: 'mock', source_state: 'ready', freshness: { retrieval: 'fixture', reference: 'fixture' },
    mapping: { site_id: 'a', site_version: '1', snapshot_id: snapshot, plan_site_id: 'a' },
    source: { contract_version: 'b1-data-v1', source: 'sites', source_version: 'source-1', snapshot_id: snapshot,
      mode: 'mock', state: 'ready', freshness: { retrieval: 'fixture', reference: 'fixture' },
      records: [{ site_id: 'a', version: '1', fields: { bcr: { value: 0, evidence: { status: 'observed',
        source_id: 'document-a', source_url: 'https://example.org/notice', source_version: 'document-1',
        reference_date: '2026-01-01', retrieved_at: null, spatial_scope: 'document only', unit: '%' } } } },
      { site_id: 'b', version: '1', fields: { secret: { value: 99, evidence: { status: 'observed' } } } }] },
    request: { contract_version: 'test', model_version: 'model-1', plan: { site_id: 'a', plan_id: 'p', version: 1, source_version: 'source-1' },
      scenario: { site_id: 'a', plan_id: 'p', scenario_id: 's', version: 1, plan_version: 1 }, budget: {}, finance: {} },
    result: null, calculation_state: 'stale', calculation_error: null, screening_state: 'needs_data',
    screening: null, screening_mapping: null, screening_input: null, rule_id: null,
    legal_status: 'needs_expert', mapping_verified: false, finance_is_legal_approval: false, actual_project_verified: false,
    claim_boundary: { version: 'x1-claim-boundary-1', source_snapshot: snapshot, plan_version: 1,
      legal_rule_active: false, legal_threshold: null, source_state: 'ready', mode: 'mock', usage_rights: 'unverified',
      axes: Object.fromEntries(['catalog','official_identity','spatial','administrative_edition','legal_applicability','finance_input','scenario'].map(key => [key, axis])) },
    finance_safety: { version: 'x1-finance-safety-1', support: 'not_calculable', reason: 'stale', semantic_validation: 'not_assessed',
      unsupported: [], warnings: [], distribution_eligibility: 'not_assessed', actual_pf_eligibility: 'not_assessed', next_action: 'refresh' },
  } });
}

test('selected observation zero remains separate from unknown legal threshold and original access', () => {
  const session = fixture();
  const before = JSON.stringify(session);
  for (const entry of ['inspector', 'screening', 'brief'] as const) {
    const result = projectEvidence(session, evidenceContext(session, entry), 'bcr');
    assert.equal(result.state, 'available');
    if (result.state !== 'available') throw Error('missing evidence');
    assert.equal(result.observation.value, 0);
    assert.equal(result.applicability.threshold, null);
    assert.equal(result.applicability.ruleActive, false);
    assert.equal(result.original.access, 'not_verified');
    assert.equal(result.original.locator, null);
    assert.equal(result.source.version, 'document-1');
    assert.equal(result.rights.documentPermission, 'unknown');
    assert.equal(result.calculation.state, 'stale');
    assert.equal('result' in result, false);
  }
  assert.equal(JSON.stringify(session), before);
});

test('other Site fields, duplicate identity and missing fields cannot become selected evidence', () => {
  const session = fixture();
  const context = evidenceContext(session, 'inspector');
  assert.deepEqual(projectEvidence(session, context, 'secret'), { state: 'unavailable', reason: 'field_unavailable' });
  session.view.source.records!.push(structuredClone(session.view.source.records![0]));
  assert.deepEqual(projectEvidence(session, context, 'bcr'), { state: 'unavailable', reason: 'selected_site_unavailable' });
});

test('event, snapshot, Site, Plan and Scenario changes invalidate historical context without reviving values', () => {
  const session = fixture();
  const context = evidenceContext(session, 'brief');
  for (const change of [{ eventVersion: 1 }, { snapshot: 'b'.repeat(64) }, { siteId: 'b' },
    { siteVersion: '2' }, { planVersion: 2 }, { scenarioVersion: 2 }, { sourceVersion: 'changed' }]) {
    assert.deepEqual(projectEvidence(session, { ...context, ...change }, 'bcr'), { state: 'stale', reason: 'context_changed' });
  }
  session.view.claim_boundary.source_snapshot = 'b'.repeat(64);
  assert.deepEqual(projectEvidence(session, context, 'bcr'), { state: 'unavailable', reason: 'invalid_session' });
});

test('URL availability never fabricates original access and rejects active or credential-bearing links', () => {
  for (const value of [null, '', 'javascript:alert(1)', 'data:text/html,test', '/guessed', 'https://u:p@example.org']) {
    assert.equal(evidenceUrl(value), null);
  }
  assert.equal(evidenceUrl('https://example.org/notice#page=2'), 'https://example.org/notice#page=2');
  const session = fixture();
  session.view.source.records![0].fields.bcr.value = null;
  session.view.source.records![0].fields.bcr.evidence.source_url = null;
  const result = projectEvidence(session, evidenceContext(session, 'screening'), 'bcr');
  assert.equal(result.state, 'available');
  if (result.state === 'available') {
    assert.equal(result.observation.value, null);
    assert.equal(result.source.url, null);
    assert.equal(result.original.access, 'not_verified');
  }
});

test('unavailable sources and explicitly restricted rights expose no observation or URL', () => {
  for (const source_state of ['empty', 'auth_error', 'timeout', 'malformed_response', 'stale',
    'version_changed', 'source_failure', 'disabled', 'unsupported'] as const) {
    const session = fixture();
    session.view.source_state = session.view.source.state = session.view.claim_boundary.source_state = source_state;
    if (source_state === 'empty') session.view.source.records = [];
    if (source_state === 'auth_error') session.view.source.records = null;
    const context = evidenceContext(session, 'brief');
    assert.deepEqual(projectEvidence(session, context, 'bcr'), {
      state: 'unavailable', reason: 'source_unavailable', sourceState: source_state,
    });
    assert.deepEqual(projectEvidence(session, { ...context, eventVersion: context.eventVersion + 1 }, 'bcr'),
      { state: 'stale', reason: 'context_changed' });
  }
  for (const rights of ['denied', 'revoked', 'expired', 'restricted']) {
    const session = fixture();
    session.view.claim_boundary.usage_rights = rights;
    assert.deepEqual(projectEvidence(session, evidenceContext(session, 'brief'), 'bcr'), { state: 'unavailable', reason: 'rights_restricted' });
  }
});

