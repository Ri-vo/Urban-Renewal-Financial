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
  // F06은 최대 월말 부족액이다. 월별 자금수지 단순화(#378, ebf13fa)로 차입 실행·출자 납입이 원장에서 빠져
  // synthetic의 값은 0이 아니라 183이다(services/x1_consumer/test_comparison.py:60, tests/test_b3_contract.py:110).
  assert.equal(projectRow(current, 'F06').state.text, '183 원');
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
  // 계정 행이 없어도 Run의 최대 월말 부족액(183, #378 뒤 값)은 미확인과 구분되어 남는다. 유효한 0은 아래 F04가 본다.
  assert.equal(projectRow(withoutAccount, 'F06').state.text, '183 원');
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

test('F13, F14, F15, F17 are removed and F10 renders the estimated rights value and contribution simulator', async () => {
  const untrusted = structuredClone(current);
  const secret = 'https://restricted.example/contract';
  Object.assign(untrusted.view, { redevelopment: { contract: { value: 98263, url: secret } } });
  Object.assign(untrusted.view.result!, { contract_scope: 'construction', contract_url: secret });
  const association = studioD11(untrusted, false, 'association');
  assert.ok(association.rows.some(row => row.id === 'F10' && row.primary && row.state.status === '가정 시뮬레이션'));
  assert.equal(association.rows.some(row => row.id === 'F14' || row.id === 'F17'), false);
  const contractor = studioD11(untrusted, false, 'contractor');
  assert.ok(contractor.rows.some(row => row.id === 'F12' && row.primary && row.state.status === '미확인'));
  assert.equal(contractor.rows.some(row => row.id === 'F13'), false);
  const stage = studioD11(untrusted, false, 'stage');
  assert.equal(stage.rows.some(row => row.id === 'F15'), false);
  for (const surface of [association.rows, contractor.rows, studioD11(untrusted, false, 'project').relatedContract]) {
    assert.doesNotMatch(JSON.stringify(surface), /restricted\.example|98263|580 원/);
  }
  const html = markup(untrusted);
  assert.doesNotMatch(html, /restricted\.example|98263|d11-stage-strip/);

  const simOrigin = await api.create('synthetic');
  const simCurrent = await api.command(simOrigin, { operation: 'calculate' });
  const simReply = await api.runRedevelopmentSimulation(simCurrent, {
    member_sale_price_ratio_pct: '80',
    confirmed_member_units: 10,
    representative_general_sale_price_krw: 10,
    individual_prior_asset_valuation_krw: 50,
    aggregate_prior_asset_valuation_krw: 1000,
    other_revenue_krw: 20,
    other_project_costs_krw: 50,
  });
  assert.equal(simReply.status, 'calculated');
  assert.equal(simReply.simulation?.outputs?.association_member_sale_price_krw, 8);
  assert.equal(simReply.simulation?.outputs?.association_member_sale_revenue_krw, 80);
  assert.equal(simReply.simulation?.outputs?.estimated_total_revenue_krw, 1100);
  assert.equal(simReply.simulation?.outputs?.estimated_total_project_cost_krw, 638);
  assert.equal(simReply.simulation?.outputs?.estimated_proportional_rate_pct, '46.20');
  assert.equal(simReply.simulation?.outputs?.estimated_rights_value_krw, 23);
  assert.equal(simReply.simulation?.outputs?.estimated_member_contribution_krw, -15);
  assert.equal(simReply.simulation?.outputs?.contribution_direction, 'refund_direction');

  // Obsolete async response whose binding no longer matches the active session must be rejected
  await assert.rejects(
    createApiClient({
      fetch: async () => Response.json({ ...simReply, binding: { ...simReply.binding, event_version: simReply.binding.event_version + 1 } }),
    }).redevelopmentSimulation(simCurrent),
    { kind: 'binding_mismatch' },
  );
});


test('PostgreSQL project evidence has typed, separate read-only accounting and notice views', {
  skip: !process.env.URF_REDEVELOPMENT_HTTP_INTEGRATION,
}, async () => {
  const edition = 'molit:15160169:0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6';
  async function select(ordinal: number) {
    const id = `${edition}:${ordinal}`;
    const { response } = await api.projectSource(id);
    return api.select({ source_case: 'recorded', catalog_id: id, source_snapshot: response.snapshot_id,
      site_id: response.records![0].site_id, use_fallback: false, confirm_assumptions: true });
  }
  const gocheok = await select(806);
  const association = studioD11(gocheok, false, 'association').rows;
  const evidence = association.find(row => row.id === 'F11')?.state.evidence;
  assert.deepEqual(evidence?.map(row => row.value), ['754,988,581,000 원', '645,414,444,000 원']);
  assert.ok(evidence?.every(row => row.status === '인가 계획 추계'));
  assert.equal(association.find(row => row.id === 'F08')?.state.status, '미확인');
  assert.equal(association.find(row => row.id === 'F09')?.state.status, '미확인');
  assert.equal(association.find(row => row.id === 'F10')?.state.status, '가정 시뮬레이션');
  assert.equal(projectRow(gocheok, 'F05').state.status, '미확인');
  const notices = studioD11(gocheok, false, 'stage').rows.find(row => row.id === 'F16')?.state.evidence;
  assert.match(notices?.find(row => row.label === '도시개발과-8442')?.status ?? '', /본문 미확보/);
  const sindang = await select(1185);
  const contracts = studioD11(sindang, false, 'contractor').rows.find(row => row.id === 'F12')?.state.evidence;
  assert.equal(contracts?.length, 3);
  assert.ok(contracts?.every(row => row.scope?.includes('VAT 제외')));
  assert.ok(contracts?.some(row => row.status === '공시 기반 산출' && row.value === '616,808,000,000 원'));
  assert.deepEqual(sindang.view.request.plan.allocations, { general_sale: null, member_including_reserved: null, rental: 261 });
  const unlinked = await select(1161);
  assert.equal(unlinked.view.source.project_review?.status, 'catalog_only');
  assert.equal(unlinked.view.request.plan.total_units, null);
  assert.equal(projectRow(unlinked, 'F05').state.status, '미확인');
});
