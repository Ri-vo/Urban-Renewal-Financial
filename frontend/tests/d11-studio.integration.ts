import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createApiClient } from '../src/api';
import { studioD11 } from '../src/features/redevelopment/studio-model';
import { Redevelopment } from '../src/features/redevelopment/RedevelopmentReview';
import type { Session } from '../src/contracts';

const origin = process.argv[2];
const send: typeof fetch = (path, options) => fetch(new URL(String(path), origin), options);
const api = createApiClient({ fetch: send });
const original = await api.create('synthetic');
const current = await api.command(original, { operation: 'calculate' });

function projectRow(session: Session, id: string, pending = false) {
  const row = studioD11(session, pending, 'project').rows.find(row => row.id === id);
  assert.ok(row);
  return row;
}

function markup(session: Session, pendingInput = false) {
  return renderToStaticMarkup(createElement(Redevelopment, { session, pendingInput }));
}

test('initial D11 task binds active HTTP context and reads individual DEV1 accounts', () => {
  const model = studioD11(current, false, 'project');
  assert.ok(model.context?.site.includes(current.view.mapping.site_id));
  assert.ok(model.context?.source.includes(current.view.snapshot_id));
  assert.ok(model.context?.plan.includes(current.view.request.plan.plan_id));
  assert.ok(model.context?.scenario.includes(current.view.request.scenario.scenario_id));
  assert.ok(model.context?.run.includes(model.result!.binding.model_version));
  assert.equal(projectRow(current, 'F03').state.text, '29000 ㎡');
  assert.equal(projectRow(current, 'F04').state.text, '1,000 원');
  assert.equal(projectRow(current, 'F05').state.text, '580 원');
  assert.equal(projectRow(current, 'F06').state.text, '0 원');
  assert.equal(model.rulePrimary, false);
  assert.equal(studioD11(current, false, 'stage').rulePrimary, true);
  assert.equal(projectRow(current, 'F03').primary, false);
  const html = markup(current);
  assert.match(html, /Deal Studio \/ Redevelopment/);
  assert.match(html, /aria-current="page">프로젝트 수지/);
  assert.match(html, /580 원/);
  assert.match(html, /도급 계약금액 \/ 공사비 · 미확인/);
  assert.doesNotMatch(html, /관점 비교|Fixture|\bhref=/);
});

test('null, zero, and source failure remain distinct', async () => {
  const withoutAccount = structuredClone(current);
  Object.assign(withoutAccount.view.result!, { lines: [] });
  assert.equal(projectRow(withoutAccount, 'F05').state.status, '미확인');
  assert.equal(projectRow(withoutAccount, 'F06').state.text, '0 원');
  const zeroAccount = structuredClone(current);
  Object.assign(zeroAccount.view.result!, { lines: [{ id: 'general_sale', side: 'revenue', economic_total: 0 }] });
  assert.equal(projectRow(zeroAccount, 'F04').state.text, '0 원');
  const missingArea = await api.create('missing_area');
  assert.equal(projectRow(missingArea, 'F05').state.status, '미확인');
  const failed = structuredClone(current);
  failed.view.source_state = 'source_failure';
  assert.equal(projectRow(failed, 'F05').state.status, '원천 장애');
  assert.doesNotMatch(markup(failed), /580 원|1,000 원/);
});

test('pending and obsolete bindings suppress current amounts and promote the connection warning', async () => {
  const edited = await api.command(current, { operation: 'edit', request: current.view.request });
  const mismatched = structuredClone(current);
  mismatched.view.result!.binding.scenario_version++;
  for (const [session, pending] of [[edited, false], [mismatched, false], [current, true]] as const) {
    assert.equal(projectRow(session, 'F05', pending).state.status, '이전 판본');
    assert.equal(projectRow(session, 'F01', pending).primary, true);
    assert.doesNotMatch(markup(session, pending), /580 원|1,000 원|>0 원|Δ/);
  }
});

test('recorded Site retains its selected snapshot without promoting unverified contract evidence', async () => {
  const { response } = await api.source('recorded');
  const site = response.records![0];
  const selected = await api.select({
    source_case: 'recorded', source_snapshot: response.snapshot_id, site_id: site.site_id,
    use_fallback: false, confirm_assumptions: true,
  });
  const model = studioD11(selected, false, 'project');
  assert.equal(model.context?.site, `${site.site_id} · ${site.version}`);
  assert.equal(model.context?.source, `${response.source_version} · ${response.snapshot_id}`);
  assert.equal(model.relatedContract.status, '미확인');
  assert.doesNotMatch(markup(selected), /\bhref=/);
});

test('rights and contractor output fail closed without a verified endpoint contract', () => {
  const untrusted = structuredClone(current);
  const secret = 'https://restricted.example/contract';
  Object.assign(untrusted.view, { redevelopment: { contract: { value: 98263, url: secret } } });
  Object.assign(untrusted.view.result!, { contract_scope: 'construction', contract_url: secret });
  const association = studioD11(untrusted, false, 'association');
  assert.ok(association.rows.some(row => row.id === 'F10' && row.primary && row.state.status === '이용 제한'));
  assert.ok(association.rows.some(row => row.id === 'F14' && row.state.status === '미지원'));
  const contractor = studioD11(untrusted, false, 'contractor');
  assert.ok(contractor.rows.some(row => row.id === 'F12' && row.primary && row.state.status === '미확인'));
  assert.ok(contractor.rows.some(row => row.id === 'F13' && row.state.status === '미지원'));
  for (const surface of [association.rows, contractor.rows, studioD11(untrusted, false, 'project').relatedContract]) {
    assert.doesNotMatch(JSON.stringify(surface), /restricted\.example|98263|580 원/);
  }
  assert.doesNotMatch(markup(untrusted), /restricted\.example|98263/);
});
