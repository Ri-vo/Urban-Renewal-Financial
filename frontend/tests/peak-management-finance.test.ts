import assert from 'node:assert/strict';
import test from 'node:test';
import { MANAGEMENT_MODEL, boundForecastInput, currentCalculationMatches, baselineCalculationMatches, amountDelta, sameJson } from '../src/features/project-management/finance-boundary';
import { isLegacyPreSimplificationResult } from '../src/state';

const input = { model_version: MANAGEMENT_MODEL, plan: { site_id: 's', plan_id: 'p', source_version: 'v', version: 2 }, scenario: { site_id: 's', plan_id: 'p', scenario_id: 'q', plan_version: 2, version: 3 }, budget: { cost: 0 }, finance: { debt: 0 } };
const project = { id: 'project', baseline_version: 1, forecast_version: 4, registration: { site: { id: 's' }, plan_ref: 'p', scenario_ref: 'q', source_snapshot: { source_version: 'v' } }, forecast: { finance_input: input } };
const token = { site_id: 's', plan_id: 'p', plan_version: 2, source_version: 'v', scenario_id: 'q', scenario_version: 3, model_version: MANAGEMENT_MODEL };
const result = { status: 'calculated', binding: token, actual_project_verified: false, product_contract_approved: false, currency: 'KRW', period_unit: 'month' };
const calc = { id: 'calc', input, binding: { project_id: 'project', baseline_version: 1, forecast_version: 4, model_version: MANAGEMENT_MODEL, x1_binding: token }, result, scope: 'scenario_only', actual_pf_eligibility: 'not_assessed', distribution_eligibility: 'not_assessed' };

test('JSON comparison ignores key order but preserves array order and zero', () => {
  assert.equal(sameJson({ a: 0, b: [1, 2] }, { b: [1, 2], a: 0 }), true);
  assert.equal(sameJson({ a: 0 }, { a: null }), false);
  assert.equal(sameJson([1, 2], [2, 1]), false);
  assert.equal(sameJson({ a: 1 }, { a: 1, b: 2 }), false);
});
test('only an explicit, identity-bound forecast is a calculation input', () => {
  assert.deepEqual(boundForecastInput(project), input);
  assert.equal(boundForecastInput({ ...project, forecast: {} }), null);
  assert.equal(boundForecastInput({ ...project, forecast_version: 0 }), null);
  assert.equal(boundForecastInput({ ...project, registration: { ...project.registration, site: { id: 'other' } } }), null);
  assert.equal(boundForecastInput({ ...project, forecast: { finance_input: { ...input, model_version: 'other' } } }), null);
  assert.equal(boundForecastInput({ ...project, forecast: { finance_input: { ...input, scenario: { ...input.scenario, plan_version: 1 } } } }), null);
});
test('current result requires matching project, versions and input', () => {
  assert.equal(currentCalculationMatches(project, calc, 'calc'), true);
  assert.equal(currentCalculationMatches(project, calc, 'wrong'), false);
  assert.equal(currentCalculationMatches({ ...project, id: 'other' }, calc), false);
  assert.equal(currentCalculationMatches({ ...project, baseline_version: 2 }, calc), false);
  assert.equal(currentCalculationMatches({ ...project, forecast_version: 5 }, calc), false);
  assert.equal(currentCalculationMatches(project, { ...calc, input: { ...input, finance: { debt: 1 } } }), false);
});
test('result must be bound to its own token and cannot claim real PF eligibility', () => {
  assert.equal(currentCalculationMatches(project, { ...calc, result: { ...result, binding: { ...token, plan_version: 1 } } }), false);
  assert.equal(currentCalculationMatches(project, { ...calc, result: { ...result, actual_project_verified: true } }), false);
  assert.equal(currentCalculationMatches(project, { ...calc, actual_pf_eligibility: 'approved' }), false);
  assert.equal(currentCalculationMatches(project, { ...calc, scope: 'underwriting' }), false);
  assert.equal(currentCalculationMatches(project, { ...calc, result: { ...result, currency: 'USD' } }), false);
});
test('blocked result is recognized but cannot carry financial outputs', () => {
  const blocked = { status: 'blocked_missing_inputs', binding: token, economics: null, periods: null };
  assert.equal(currentCalculationMatches(project, { ...calc, result: blocked }), true);
  assert.equal(currentCalculationMatches(project, { ...calc, result: { ...blocked, economics: { profit: 1 } } }), false);
  assert.equal(currentCalculationMatches(project, { ...calc, result: { ...result, status: 'stale' } }), false);
  assert.equal(currentCalculationMatches(project, { ...calc, result: { ...result, closing_debt: 0 } }), false);
  assert.equal(currentCalculationMatches(project, { ...calc, result: { ...result, financing_sufficient: true } }), false);
  assert.equal(currentCalculationMatches(project, { ...calc, result: { ...result, closing_cash: 100 } }), false);
  assert.equal(isLegacyPreSimplificationResult({ ...result, closing_cash: 100 }), true);
  assert.equal(isLegacyPreSimplificationResult({ ...result, closing_cash: 100, no_modeled_cash_shortfall: true }), false);
});

test('baseline comparison accepts only a historical result bound to the exact current baseline input', () => {
  const baseline = {version:1,snapshot:{finance_input:input}};
  const changedForecast = {...project,forecast_version:5,forecast:{finance_input:{...input,finance:{debt:10}}}};
  assert.equal(baselineCalculationMatches(changedForecast,baseline,calc,'calc'),true);
  assert.equal(currentCalculationMatches(changedForecast,calc,'calc'),false);
  assert.equal(baselineCalculationMatches(changedForecast,{...baseline,version:2},calc),false);
  assert.equal(baselineCalculationMatches(changedForecast,{version:1,snapshot:{finance_input:{...input,finance:{debt:10}}}},calc),false);
  assert.equal(baselineCalculationMatches(changedForecast,{version:1,snapshot:{}},calc),false);
  assert.equal(baselineCalculationMatches({...changedForecast,forecast_version:3},baseline,calc),false);
  assert.equal(baselineCalculationMatches({...changedForecast,id:'other'},baseline,calc),false);
  assert.equal(baselineCalculationMatches(changedForecast,baseline,calc,'other'),false);
});
test('financial difference is current minus baseline; missing and unsafe integers stay uncalculated',()=>{
  assert.equal(amountDelta(10,15),5);
  assert.equal(amountDelta(10,0),-10);
  assert.equal(amountDelta(0,0),0);
  for(const value of [null,undefined,NaN,Infinity,0.5,'0']) assert.equal(amountDelta(value,0),null);
  assert.equal(amountDelta(-Number.MAX_SAFE_INTEGER,Number.MAX_SAFE_INTEGER),null);
});
