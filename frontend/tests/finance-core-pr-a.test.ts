import assert from 'node:assert/strict';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { sessionSchema, type ReviewRequest, type RedevelopmentObservation } from '../src/contracts';
import {
  applyConstructionRateInput,
  applyConstructionTotalInput,
  pyeongRateToKrwPerM2,
} from '../src/features/finance/construction-input';
import {
  adoptConstructionUnitRate,
  ConstructionPricing,
  eligibleConstructionUnitRate,
} from '../src/features/finance/ConstructionPricing';
import { FinanceSafetyDisclosure, ScopedFinanceResults } from '../src/features/finance/FinanceResults';

const hash = 'a'.repeat(64);
const axis = { state: 'unknown', reason: 'test', source: [], as_of: [], scope: 'recorded', next_action: 'inspect' };

const baseRequest: ReviewRequest = {
  contract_version: 'test',
  model_version: 'test-model',
  plan: {
    site_id: 'gocheok4',
    plan_id: 'p1',
    version: 1,
    source_version: 'src-1',
    construction_basis: 'explicit',
    construction_basis_area_m2: null,
    areas: {
      observed_total_gfa_m2: '147240.4031',
      assumed_total_gfa_m2: null,
    },
  },
  scenario: {
    site_id: 'gocheok4',
    plan_id: 'p1',
    scenario_id: 's1',
    version: 1,
    plan_version: 1,
    construction_rate_krw_m2: null,
    periods: [],
  },
  budget: {
    base_evidence: {
      general_sale: { status: 'observed', vat_basis: 'exempt' },
      construction: { status: 'unknown', vat_basis: 'not_applicable', source_ref: null, as_of: null, note: '' },
    },
  },
  finance: {
    loan: { interest_mode: 'explicit_schedule' },
  },
};

const gocheokUnitObservation: RedevelopmentObservation = {
  field: 'construction_cost_amendment',
  label: '도급공사비(변경)',
  value: 7130000,
  unit: '원/평',
  document_id: 'doc-amend-1',
  edition: '2024-02-23 변경 총회',
  reference_date: '2024-02-23',
  source_url: 'https://example.org/gocheok4/amendment',
  source_sha256: hash,
  verification: 'reviewed',
  kind: 'contract_amendment',
  scope: 'unit_rate_per_pyeong',
  limitation: '계약상 산정 기준면적(총연면적/도급면적) 및 VAT 기준 별도 확인 필요',
  limitation_detail: '3.3㎡당(평당) 단가 관측',
  published_on: '2024-02-23',
  decision_date: '2024-02-23',
  vat_basis: 'unknown',
  source_refs: [],
};

test('PR A: pyeong-to-m2 conversion and unit-rate evidence adoption preserve provenance and semantic scope', () => {
  assert.equal(pyeongRateToKrwPerM2(7130000), '2156825');
  assert.equal(eligibleConstructionUnitRate(gocheokUnitObservation), true);

  const adopted = adoptConstructionUnitRate(baseRequest, gocheokUnitObservation);
  assert.equal((adopted.scenario as Record<string, unknown>).construction_rate_krw_m2, '2156825');
  assert.equal((adopted as Record<string, unknown>).p33_construction_total, undefined);

  const evidence = (adopted.budget.base_evidence as Record<string, Record<string, unknown>>).construction;
  assert.equal(evidence.status, 'assumed');
  assert.equal(evidence.source_ref, 'https://example.org/gocheok4/amendment');
  assert.equal(evidence.as_of, '2024-02-23');
  assert.match(String(evidence.note), /source_backed_unit_rate/);
  assert.match(String(evidence.note), /7130000/);

  const semantic = (adopted.semantic_scope as Record<string, any>).cost_finance.construction;
  assert.equal(semantic.includes_finance, false);
  assert.deepEqual(semantic.periods, []);
});

test('PR A: manual rate and total inputs unify evidence, basis, and mutually exclusive clearing', () => {
  const withRate = applyConstructionRateInput(baseRequest, {
    rate: '2156825',
    vatBasis: 'excluded',
    basis: 'total_gfa_m2',
    basisAreaM2: null,
  });
  assert.equal((withRate.plan as Record<string, unknown>).construction_basis, 'total_gfa_m2');
  assert.equal(((withRate.plan as Record<string, any>).areas).observed_total_gfa_m2, '147240.4031');
  assert.equal((withRate.budget.base_evidence as any).construction.status, 'assumed');
  assert.equal((withRate.semantic_scope as any).cost_finance.construction.includes_finance, false);

  const switchedToTotal = applyConstructionTotalInput(withRate, {
    totalKrw: 317571808415,
    vatBasis: 'excluded',
    includesFinance: false,
    note: '직접 총액 입력',
  });
  assert.equal((switchedToTotal.scenario as Record<string, unknown>).construction_rate_krw_m2, null);
  assert.equal((switchedToTotal as any).p33_construction_total.value, 317571808415);

  const backToRate = applyConstructionRateInput(switchedToTotal, {
    rate: '2156825',
    vatBasis: 'excluded',
  });
  assert.equal((backToRate as Record<string, unknown>).p33_construction_total, undefined);
});

test('PR A: contracts and UI distinguish partial support, calculation_status, and unavailable_metrics', () => {
  const parsed = sessionSchema.parse({
    session_id: 's-partial',
    event_version: 1,
    view: {
      contract_version: 'x1-session-candidate-1',
      revision: 1,
      request_sequence: 1,
      snapshot_id: hash,
      mode: 'recorded',
      source_state: 'ready',
      freshness: { retrieval: 'fixture', reference: 'fixture' },
      mapping: { site_id: 'gocheok4', site_version: '1', snapshot_id: hash, plan_site_id: 'gocheok4' },
      source: {
        contract_version: 'b1-data-v1',
        source: 'sites',
        source_version: 'src-1',
        snapshot_id: hash,
        mode: 'recorded',
        state: 'ready',
        freshness: { retrieval: 'fixture', reference: 'fixture' },
        records: [],
      },
      request: baseRequest,
      calculation_state: 'current',
      calculation_status: 'partially_calculated',
      calculation_error: null,
      screening_state: 'needs_data',
      screening: null,
      screening_mapping: null,
      screening_input: null,
      rule_id: null,
      legal_status: 'needs_expert',
      mapping_verified: false,
      finance_is_legal_approval: false,
      actual_project_verified: false,
      claim_boundary: {
        version: 'x1-claim-boundary-1',
        source_snapshot: hash,
        plan_version: 1,
        legal_rule_active: false,
        legal_threshold: null,
        source_state: 'ready',
        mode: 'recorded',
        usage_rights: 'fixture',
        axes: Object.fromEntries(
          ['catalog', 'official_identity', 'spatial', 'administrative_edition', 'legal_applicability', 'finance_input', 'scenario']
            .map(key => [key, axis]),
        ),
      },
      finance_safety: {
        version: 'x1-finance-safety-1',
        support: 'partial',
        reason: 'partial_inputs_available',
        calculation_status: 'partially_calculated',
        semantic_validation: 'not_assessed',
        unsupported: [],
        warnings: [],
        distribution_eligibility: 'not_assessed',
        actual_pf_eligibility: 'not_assessed',
        next_action: '직접공사비 단가 또는 총액을 입력하면 공사비 및 금융 전 수지를 산출합니다.',
      },
      result: {
        status: 'blocked_missing_inputs',
        binding: {
          contract_version: 'test',
          quantity_model_version: 'test',
          site_id: 'gocheok4',
          plan_id: 'p1',
          plan_version: 1,
          source_version: 'src-1',
          scenario_id: 's1',
          scenario_version: 1,
          model_version: 'test-model',
          quantity_hash: hash,
          scenario_hash: hash,
          input_hash: hash,
        },
        economics: null,
        periods: null,
        reason: 'partial_inputs_available',
        scoped_metrics: { revenue: 584993500000 },
        unavailable_metrics: {
          cost_before_finance: {
            reason: 'missing_construction_cost',
            missing_inputs: ['construction_rate_krw_m2'],
          },
        },
      },
    },
  });

  const disclosureHtml = renderToStaticMarkup(createElement(FinanceSafetyDisclosure, { session: parsed, current: true }));
  assert.match(disclosureHtml, /확인된 항목만 부분 범위로 계산/);

  const scopedHtml = renderToStaticMarkup(createElement(ScopedFinanceResults, { session: parsed }));
  assert.match(scopedHtml, /일반분양 수입\(R\)/);
  assert.match(scopedHtml, /미산정 지표 및 누락 입력/);
  assert.match(scopedHtml, /construction_rate_krw_m2/);

  const pricingHtml = renderToStaticMarkup(
    createElement(ConstructionPricing, {
      request: baseRequest,
      disabled: false,
      onEdit: () => {},
      project: { observations: [gocheokUnitObservation], unit_types: [] } as any,
    }),
  );
  assert.match(pricingHtml, /이 단가를 가정으로 채택/);
  assert.match(pricingHtml, /총연면적 기준/);

  const financeRowPricingHtml = renderToStaticMarkup(
    createElement(ConstructionPricing, {
      request: baseRequest,
      disabled: false,
      onEdit: () => {},
      project: {
        observations: [],
        finance: [{
          label: '변경 공사비',
          value: '7130000',
          unit: '원/평',
          version: '32086338/F0000107999160',
          date: '2024-10-30',
          url: 'https://opengov.seoul.go.kr/og/com/download.php?nid=32086338&rid=F0000107999160',
          sha256: hash,
          applied: false,
          status: 'observed',
        }],
        unit_types: [],
      } as any,
    }),
  );
  assert.match(financeRowPricingHtml, /이 단가를 가정으로 채택/);
});
