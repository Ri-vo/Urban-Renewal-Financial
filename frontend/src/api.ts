import { geographicMarketSchema, geographicPricePreviewSchema, type GeographicPriceIntent } from './features/market/geographic-contract';
import { workspaceHeaders } from './shared/alpha-workspace';
import { replySchema, type StressTerms } from './features/fixed-stress/contract';
import { disclosureReplySchema, type DisclosureRequest } from './disclosure-contract';
import { z } from 'zod';
import { axAppliedSchema, axExecutionSchema, axGlobalExecutionSchema, type AxGlobalQuery, type AxQuery,
  type DevelopmentApproval } from './features/ax-review/live-contract';
import { pfResultsSchema, pfScheduleRiskSchema } from './features/finance/pf-contract';
import { marketEvidenceSchema, pricePreviewSchema, type PriceIntent } from './features/market/market-contract';
import { catalogSchema, type CatalogQuery } from './features/site-selection/catalog-contract';
import {
  comparisonSchema, deletionSchema, healthSchema, quantityResultSchema, ratioDiagnosticSchema, ratioEvidenceInput, retainedContractSchema, sessionSchema, sourceSchema, viewSchema,
} from './contracts';
import type { Command, ExampleCase, RatioEvidenceInput, ReviewRequest, Session, SourceCase, SourceSelection } from './contracts';
import { matchesComparison, matchesRegulatorySourceBinding, reviewState } from './state';
import { exportCancelSchema, exportManifestSchema, exportRequestSchema, matchesExport, xlsxMime } from './features/investment-export/export-contract';
import type { ExportManifest, ExportRequest } from './features/investment-export/export-contract';
import { matchesRebind, rebindReplySchema, type RebindIntent } from './features/recorded-rebind/rebind-contract';
import {
  matchesRiskBaseline, matchesRiskGrid, matchesRiskGroup,
  riskBaselineSchema, riskGridRunRequest, riskGridSchema, riskGroupSchema, riskRunRequest,
} from './features/risk/risk-contract';
import type { RiskBaseline, RiskGridRequest, RiskRequest } from './features/risk/risk-contract';
import { benchmarkRecommendationSchema } from './features/finance/construction-benchmark-contract';
import { reverseBaselineSchema, reverseResultSchema } from './features/risk/reverse-contract';
import type { ReverseQuery } from './features/risk/reverse-contract';
import { managementFetch, projectSchema, read as readManagement, type Project } from './features/project-management/live';
import { sameJson } from './features/project-management/finance-boundary';
import { parseProjects } from './shared/design/management-model';
import { evaluationSchema, type PolicyCondition } from './features/corporate-policy/policy-contract';
import {
  contributionSimulationReplySchema,
  type ContributionAssumptions,
  type ContributionSimulationReply,
} from './features/redevelopment/simulation-contract';

type Failure = 'http' | 'network' | 'timeout' | 'cancelled' | 'invalid_response' | 'binding_mismatch';

export class ApiError extends Error {
  constructor(readonly kind: Failure, readonly status?: number, readonly code?: string) {
    super(code ?? kind);
    this.name = 'ApiError';
  }
}

interface ClientOptions {
  fetch?: typeof fetch;
  timeoutMs?: number;
}

function sessionPath(session: Session) {
  return '/api/x1/sessions/' + encodeURIComponent(session.session_id);
}

function checkBinding(condition: unknown): asserts condition {
  if (!condition) throw new ApiError('binding_mismatch');
}

function sameSession(a: Session, b: Session) {
  const previous = a.view.request;
  const current = b.view.request;
  return a.session_id === b.session_id && a.view.snapshot_id === b.view.snapshot_id &&
    a.view.mapping.site_id === b.view.mapping.site_id &&
    a.view.mapping.site_version === b.view.mapping.site_version &&
    a.view.mapping.plan_site_id === b.view.mapping.plan_site_id &&
    a.view.source.source_version === b.view.source.source_version &&
    a.view.source_state === b.view.source_state && a.view.mode === b.view.mode &&
    previous.contract_version === current.contract_version && previous.model_version === current.model_version &&
    previous.plan.plan_id === current.plan.plan_id && previous.plan.source_version === current.plan.source_version &&
    previous.scenario.scenario_id === current.scenario.scenario_id &&
    matchesRegulatorySourceBinding(b.view.source);
}

function checkSimulationBinding(reply: ContributionSimulationReply, session: Session) {
  const b = reply.binding;
  checkBinding(
    b.session_id === session.session_id &&
      b.event_version === session.event_version &&
      b.site_id === session.view.mapping.site_id &&
      b.site_version === session.view.mapping.site_version &&
      b.source_snapshot === session.view.snapshot_id &&
      b.plan_id === session.view.request.plan.plan_id &&
      b.plan_version === session.view.request.plan.version &&
      b.scenario_id === session.view.request.scenario.scenario_id &&
      b.scenario_version === session.view.request.scenario.version,
  );
}

export function createApiClient({ fetch: send = globalThis.fetch, timeoutMs: configuredTimeout }: ClientOptions = {}) {
  const timeoutMs = configuredTimeout ?? 10_000;
  async function request<T>(
    schema: z.ZodType<T>, path: string, signal?: AbortSignal,
    method = 'GET', body?: object, requestTimeoutMs = timeoutMs,
  ): Promise<T> {
    const deadline = new AbortController();
    const timer = setTimeout(() => deadline.abort(), requestTimeoutMs);
    const combined = signal ? AbortSignal.any([deadline.signal, signal]) : deadline.signal;
    function checkCancellation() {
      if (signal?.aborted) throw new ApiError('cancelled');
      if (deadline.signal.aborted) throw new ApiError('timeout');
    }
    try {
      checkCancellation();
      const response = await send(path, {
        method, signal: combined, cache: 'no-store',
        headers: workspaceHeaders(body ? { 'Content-Type': 'application/json' } : undefined),
        body: body ? JSON.stringify(body) : undefined,
      });
      const raw = await response.text();
      checkCancellation();
      let payload: unknown;
      try {
        payload = JSON.parse(raw);
      } catch {
        if (response.ok) throw new ApiError('invalid_response');
      }
      if (!response.ok) {
        const code = payload && typeof payload === 'object' && 'error' in payload ? payload.error : null;
        throw new ApiError('http', response.status, typeof code === 'string' ? code : undefined);
      }
      const parsed = schema.safeParse(payload);
      if (!parsed.success) throw new ApiError('invalid_response');
      return parsed.data;
    } catch (error) {
      checkCancellation();
      if (error instanceof ApiError) throw error;
      throw new ApiError('network');
    } finally {
      clearTimeout(timer);
    }
  }

  async function riskOperation(session: Session, baseline: RiskBaseline, input: RiskRequest,
    action: 'run' | 'result', signal?: AbortSignal) {
    checkBinding(matchesRiskBaseline(baseline, session));
    const parsed = riskRunRequest.safeParse(input);
    if (!parsed.success) throw new ApiError('binding_mismatch', undefined, 'invalid_risk_request');
    const body = action === 'run' ? { baseline, ...parsed.data } : { baseline, operation_id: input.operation_id };
    const group = await request(riskGroupSchema, sessionPath(session) + '/risk/' + action, signal, 'POST', body);
    checkBinding(matchesRiskGroup(group, baseline, session, input));
    return group;
  }

  async function riskGridOperation(session: Session, baseline: RiskBaseline, input: RiskGridRequest,
    action: 'run' | 'result', signal?: AbortSignal) {
    checkBinding(matchesRiskBaseline(baseline, session));
    const parsed = riskGridRunRequest.safeParse(input);
    if (!parsed.success) throw new ApiError('binding_mismatch', undefined, 'invalid_risk_request');
    const body = action === 'run' ? { baseline, ...parsed.data } : { baseline, operation_id: input.operation_id };
    const grid = await request(
      riskGridSchema,
      sessionPath(session) + '/risk/grid/' + action,
      signal,
      'POST',
      body,
      configuredTimeout ?? 30_000,
    );
    checkBinding(matchesRiskGrid(grid, baseline, session, input));
    return grid;
  }

  const projectTimeoutMs = configuredTimeout ?? 25_000;
  return {
    retainedContracts(filter: string, value: string) {
      return request(z.object({scope: z.literal('reference'), items: z.array(retainedContractSchema), truncated: z.boolean()}),
        '/api/review/contract-disclosures?' + new URLSearchParams({mode: 'retained', [filter]: value}));
    },
    pfScheduleRisk(maturity: string, draw: string) { return request(pfScheduleRiskSchema, '/api/pf/schedule-risk?' + new URLSearchParams({bridge_maturity:maturity,first_pf_expected_draw:draw})); },
    pfSearch(query: URLSearchParams) { return request(pfResultsSchema, '/api/pf/search?' + query.toString()); },
    pfSite(id: string, candidates = false, offset = 0) { return request(pfResultsSchema, '/api/pf/sites/' + encodeURIComponent(id) + (candidates ? '/candidates' : '') + '?limit=30&offset=' + offset); },
    pfEvents(id: string, offset = 0) { return request(pfResultsSchema, '/api/pf/sites/' + encodeURIComponent(id) + '/events?limit=30&offset=' + offset); },
    pfFacility(id: string, offset = 0) { return request(pfResultsSchema, '/api/pf/facilities/' + encodeURIComponent(id) + '?limit=30&offset=' + offset); },
    pfDisclosure(id: string, offset = 0) { return request(pfResultsSchema, '/api/pf/disclosures/' + encodeURIComponent(id) + '?limit=30&offset=' + offset); },
    calculateQuantity(plan: ReviewRequest['plan']) {
      return request(quantityResultSchema, '/api/x1/quantity', undefined, 'POST', { plan });
    },
    recommendConstructionBenchmarks(session: Session, contractRegime: 'new_2024_2026' | 'amended_legacy_2024_2026' = 'new_2024_2026', signal?: AbortSignal) {
      return request(benchmarkRecommendationSchema, sessionPath(session) + '/construction-benchmarks/recommend', signal, 'POST', { contract_regime: contractRegime });
    },
    async applyConstructionCostBenchmark(session: Session, percentile: 'p50' | 'p75', contractRegime: 'new_2024_2026' | 'amended_legacy_2024_2026' = 'new_2024_2026') {
      const reply = await request(sessionSchema, sessionPath(session) + '/construction-benchmarks/apply-cost', undefined, 'POST', {
        operation_id: crypto.randomUUID(), revision: session.view.revision, confirmed: true, percentile, contract_regime: contractRegime,
      });
      checkBinding(sameSession(session, reply)); return reply;
    },
    async applyConstructionDurationBenchmark(session: Session, params: {
      construction_start: string; duration_source: 'p50' | 'p75' | 'recent_p50' | 'recent_p75';
    }) {
      const reply = await request(sessionSchema, sessionPath(session) + '/construction-benchmarks/apply-duration', undefined, 'POST', {
        operation_id: crypto.randomUUID(), revision: session.view.revision, confirmed: true, ...params,
      });
      checkBinding(sameSession(session, reply)); return reply;
    },
    async refreshSalePriceBenchmarks(session: Session) {
      const reply = await request(sessionSchema, sessionPath(session) + '/sale-price-benchmarks/refresh', undefined, 'POST', {
        operation_id: crypto.randomUUID(), revision: session.view.revision,
      });
      checkBinding(sameSession(session, reply)); return reply;
    },
    async adoptSalePriceBenchmark(
      session: Session,
      rowId: string,
      expected: { resolved_price_krw: number; benchmark_level?: string | null; source_edition?: string | null },
    ) {
      const reply = await request(sessionSchema, sessionPath(session) + '/sale-price-benchmarks/adopt', undefined, 'POST', {
        operation_id: crypto.randomUUID(),
        revision: session.view.revision,
        row_id: rowId,
        expected_price_krw: expected.resolved_price_krw,
        expected_benchmark_level: expected.benchmark_level ?? null,
        expected_source_edition: expected.source_edition ?? null,
      });
      checkBinding(sameSession(session, reply)); return reply;
    },
    async evaluatePolicy(session: Session, baseline: RiskBaseline, profileId: string, version: number,
      conditions: PolicyCondition[], signal?: AbortSignal) {
      checkBinding(matchesRiskBaseline(baseline, session));
      const reply = await request(evaluationSchema, sessionPath(session) + '/policy/evaluate', signal, 'POST',
        { baseline, profile_id: profileId, version, conditions });
      checkBinding(matchesRiskBaseline(reply.baseline, session) && reply.baseline.run_id === baseline.run_id &&
        reply.profile_id === profileId && reply.version === version && reply.conditions.length === conditions.length &&
        reply.conditions.every((item, i) => { const c = conditions[i]; return item.id === c.id && item.metric === c.metric &&
          item.required === c.required && item.scope === c.scope && item.unit === c.unit && item.applicable === (c.applicable ?? true) &&
          sameJson(item.lower, c.lower ?? null) && sameJson(item.upper, c.upper ?? null); }));
      return reply;
    },
    async redevelopmentSimulation(session: Session, signal?: AbortSignal) {
      const reply = await request(
        contributionSimulationReplySchema,
        sessionPath(session) + '/redevelopment/contribution-simulation',
        signal,
      );
      checkSimulationBinding(reply, session);
      return reply;
    },
    async runRedevelopmentSimulation(session: Session, assumptions: ContributionAssumptions, signal?: AbortSignal) {
      const reply = await request(
        contributionSimulationReplySchema,
        sessionPath(session) + '/redevelopment/contribution-simulation',
        signal,
        'POST',
        { event_version: session.event_version, assumptions },
      );
      checkSimulationBinding(reply, session);
      return reply;
    },
    async marketEvidence(query: URLSearchParams, session: Session | null, signal?: AbortSignal) {
      const reply = await request(marketEvidenceSchema, '/api/p32/market-evidence?' + query.toString(), signal);
      if (session) {
        const b = reply.binding;
        checkBinding(b && b.session_id === session.session_id &&
          b.scenario_id === session.view.request.scenario.scenario_id &&
          b.event_version === session.event_version && b.site_id === session.view.mapping.site_id &&
          b.site_version === session.view.mapping.site_version && b.source_snapshot === session.view.snapshot_id);
      } else {
        checkBinding(!reply.binding && reply.site.key === query.get('site'));
      }
      return reply;
    },
    geographicMarket(query: URLSearchParams, signal?: AbortSignal) {
      return request(geographicMarketSchema, '/api/p32/geographic-market?' + query.toString(), signal);
    },
    geographicPricePreview(session: Session, input: GeographicPriceIntent, signal?: AbortSignal) {
      return request(geographicPricePreviewSchema, sessionPath(session) + '/market-price/preview', signal, 'POST', input);
    },
    async applyGeographicPrice(session: Session, input: GeographicPriceIntent, confirmationToken: string, operationId: string) {
      const reply = await request(sessionSchema, sessionPath(session) + '/market-price/apply', undefined, 'POST', {
        ...input, operation_id: operationId, confirmed: true, confirmation_token: confirmationToken,
      });
      checkBinding(sameSession(session, reply));
      return reply;
    },
    marketPricePreview(session: Session, input: PriceIntent, signal?: AbortSignal) {
      return request(pricePreviewSchema, sessionPath(session) + '/market-price/preview', signal, 'POST', input);
    },
    async applyMarketPrice(session: Session, input: PriceIntent, confirmationToken: string, operationId: string) {
      const reply = await request(sessionSchema, sessionPath(session) + '/market-price/apply', undefined, 'POST', {
        ...input, operation_id: operationId, confirmed: true, confirmation_token: confirmationToken,
      });
      checkBinding(sameSession(session, reply));
      return reply;
    },
    async generateInvestmentExport(session: Session, input: ExportRequest, signal?: AbortSignal) {
      const parsed = exportRequestSchema.safeParse(input);
      checkBinding(parsed.success && parsed.data.target.session_id === session.session_id);
      const manifest = await request(exportManifestSchema, sessionPath(session) + '/investment-export/generate',
        signal, 'POST', parsed.data);
      checkBinding(matchesExport(parsed.data, manifest));
      return manifest;
    },
    async downloadInvestmentExport(session: Session, manifest: ExportManifest, signal: AbortSignal) {
      checkBinding(manifest.target.session_id === session.session_id &&
        manifest.target.event_version === session.event_version);
      const deadline = AbortSignal.timeout(timeoutMs);
      const response = await send(sessionPath(session) + '/investment-export/download', {
        method: 'POST', signal: AbortSignal.any([signal, deadline]), cache: 'no-store',
        headers: workspaceHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ operation_id: manifest.operation_id, export_id: manifest.export_id }),
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => null);
        throw new ApiError('http', response.status, typeof payload?.error === 'string' ? payload.error : undefined);
      }
      checkBinding(response.headers.get('Content-Type') === xlsxMime &&
        response.headers.get('Content-Length') === String(manifest.size));
      const bytes = await response.arrayBuffer();
      const hash = await crypto.subtle.digest('SHA-256', bytes);
      const checksum = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('');
      checkBinding(bytes.byteLength === manifest.size && checksum === manifest.sha256);
      return new Blob([bytes], { type: xlsxMime });
    },
    cancelInvestmentExport(session: Session, operationId: string) {
      return request(exportCancelSchema, sessionPath(session) + '/investment-export/cancel',
        undefined, 'POST', { operation_id: operationId });
    },
    async reverseBaseline(session: Session, signal?: AbortSignal) {
      const response = await request(reverseBaselineSchema, sessionPath(session) + '/reverse/baseline', signal);
      checkBinding(matchesRiskBaseline(response.baseline, session));
      return response;
    },
    async reverse(session: Session, baseline: RiskBaseline, operation_id: string,
      action: 'run' | 'result' | 'cancel', input?: ReverseQuery, signal?: AbortSignal) {
      checkBinding(matchesRiskBaseline(baseline, session));
      const response = await request(reverseResultSchema, sessionPath(session) + '/reverse/' + action,
        signal, 'POST', { baseline, operation_id, ...input });
      if (response.baseline) checkBinding(matchesRiskBaseline(response.baseline, session) &&
        response.baseline.run_id === baseline.run_id && response.operation_id === operation_id);
      return response;
    },
    async reverseApply(session: Session, baseline: RiskBaseline, operation_id: string, candidate_hash: string,
      { allowScopedResult = false } = {}) {
      checkBinding(matchesRiskBaseline(baseline, session));
      const alternative = await request(sessionSchema, sessionPath(session) + '/reverse/apply', undefined,
        'POST', { baseline, operation_id, candidate_hash, confirmed: true });
      checkBinding(alternative.session_id !== session.session_id &&
        alternative.view.snapshot_id === session.view.snapshot_id &&
        alternative.view.mapping.site_id === session.view.mapping.site_id &&
        alternative.view.mapping.site_version === session.view.mapping.site_version &&
        alternative.event_version === 0 &&
        (alternative.view.result?.status === 'calculated' || (allowScopedResult && reviewState.currentScopedResult(alternative))));
      return alternative;
    },
    async diagnoseRatio(session: Session, evidence: RatioEvidenceInput, signal?: AbortSignal) {
      const view = session.view;
      const binding = { site_id: view.mapping.site_id, site_version: view.mapping.site_version,
        source_snapshot: view.snapshot_id };
      const restricted = ['restricted', 'denied', 'revoked', 'expired'];
      const isRestricted = (value: unknown) => typeof value === 'string' && restricted.includes(value);
      const rows = view.source.records?.filter(item => item.site_id === binding.site_id && item.version === binding.site_version);
      const row = rows?.length === 1 ? rows[0] : undefined;
      const parsed = ratioEvidenceInput.safeParse(evidence);
      const packet = view.source.legal_notice_evidence;
      const history = packet?.history;
      const ratios = parsed.success ? history?.ratios.filter(item =>
        item.site_id === binding.site_id && item.metric === parsed.data.metric && item.scope === parsed.data.scope &&
        item.definition === parsed.data.definition && item.edition === parsed.data.edition &&
        item.reference_date === parsed.data.reference_date && item.source === parsed.data.source &&
        (['approved_value', 'legal_site_area', 'building_footprint', 'gross_floor_area', 'far_floor_area', 'plan_limit'] as const)
          .every(key => parsed.data[key] === undefined || parsed.data[key] === item[key])) : undefined;
      const ratio = ratios?.length === 1 ? ratios[0] : undefined;
      checkBinding(parsed.success && parsed.data.site_id === binding.site_id && row &&
        view.source.snapshot_id === binding.source_snapshot && view.mapping.snapshot_id === binding.source_snapshot &&
        ['ready', 'partial', 'missing_fields'].includes(view.source_state) &&
        !Object.values(view.freshness).includes('stale') && !Object.values(view.source.freshness).includes('stale') &&
        !isRestricted(view.source.usage_rights) && !isRestricted(row.usage_rights) &&
        !isRestricted(row.fields.source_code?.evidence.usage_rights) &&
        !isRestricted(view.claim_boundary.usage_rights) && packet && history && ratio &&
        packet.site_id === binding.site_id && packet.site_version === binding.site_version &&
        packet.source_version === view.source.source_version && packet.source_snapshot === binding.source_snapshot &&
        !isRestricted(packet.usage_rights) && !isRestricted(packet.change_record.usage_rights) &&
        !packet.notices.some(item => isRestricted(item.usage_rights)) &&
        !history.notices.some(item => isRestricted(item.usage_rights)) &&
        history.notices.some(item => item.edition === ratio.edition && item.official_url === ratio.source &&
          item.publication_date === ratio.reference_date) &&
        parsed.data.source_verified !== true && parsed.data.limit_source_verified !== true &&
        parsed.data.far_category_resolved !== true);
      const reply = await request(ratioDiagnosticSchema, '/api/b2/evaluate', signal, 'POST',
        { ratio_diagnostic: { binding, evidence: parsed.data } });
      checkBinding(reply.binding.site_id === binding.site_id && reply.binding.site_version === binding.site_version &&
        reply.binding.source_snapshot === binding.source_snapshot &&
        Object.entries(parsed.data).every(([key, value]) => reply.evidence[key as keyof RatioEvidenceInput] === value));
      return reply;
    },
    async contractDisclosures(selection: DisclosureRequest, signal?: AbortSignal) {
      const { corp_code, start, end, session_id, event_version } = selection;
      const params = new URLSearchParams({ corp_code, start, end });
      if (session_id !== undefined && event_version !== undefined) {
        params.set('session_id', session_id);
        params.set('event_version', event_version);
      }
      const reply = await request(disclosureReplySchema, '/api/review/contract-disclosures?' + params, signal);
      checkBinding(reply.corp_code === selection.corp_code && reply.start === selection.start && reply.end === selection.end &&
        reply.evidence.every(item => !('corp_code' in item) || item.corp_code === selection.corp_code));
      const siteReview = reply.site_review;
      if (selection.session_id || siteReview) {
        const receipts = new Set(reply.evidence.filter(item => 'corp_code' in item).map(item => item.receipt_no));
        checkBinding(!!siteReview && siteReview.session_id === (selection.session_id ?? null) &&
          siteReview.event_version === (selection.session_id ? Number(selection.event_version) : null) &&
          siteReview.assessments.length === receipts.size &&
          new Set(siteReview.assessments.map(item => item.receipt_no)).size === receipts.size &&
          siteReview.assessments.every(item => receipts.has(item.receipt_no) &&
            item.bindings.every(binding => binding.source_snapshot === siteReview.catalog_snapshot)) &&
          (!siteReview.selected_site || siteReview.selected_site.source_snapshot === siteReview.catalog_snapshot));
      }
      return reply;
    },
    async fixedStress(session: Session, baseline: RiskBaseline, operationId: string, terms: StressTerms, signal?: AbortSignal) {
      checkBinding(matchesRiskBaseline(baseline, session));
      const reply = await request(replySchema, sessionPath(session) + '/fixed-stress', signal, 'POST', {
        baseline, operation_id: operationId, terms,
      });
      checkBinding(matchesRiskBaseline(reply.baseline, session) && sameJson(reply.baseline, baseline) &&
        reply.operation_id === operationId);
      if (reply.result.state === 'calculated') {
        const result = reply.result;
        const fixed = ['contract_version', 'model_version', 'quantity_model_version', 'site_id', 'plan_id',
          'plan_version', 'source_version', 'scenario_id', 'scenario_version', 'quantity_hash'] as const;
        const hasAllocations = Object.values(result.streams.baseline).some(line => line.allocations !== null) ||
          Object.values(result.streams.stress).some(line => line.allocations !== null);
        checkBinding(sameJson(result.terms, terms) &&
          result.assumption_provenance.baseline_input_hash === baseline.run.binding.input_hash &&
          fixed.every(key => result.binding[key] === baseline.run.binding[key]) &&
          result.monthly.baseline.length === result.monthly.stress.length &&
          (hasAllocations
            ? sameJson(result.monthly.baseline.map(row => row.month), baseline.run.comparison_basis.periods) &&
              sameJson(result.monthly.stress.map(row => row.month), baseline.run.comparison_basis.periods)
            : result.monthly.baseline.length === 0 && result.monthly.stress.length === 0) &&
          sameJson(Object.keys(result.streams.baseline).sort(), Object.keys(result.streams.stress).sort()) &&
          Object.values(result.streams.baseline).every(line => line.allocations === null || line.allocations.length === result.monthly.baseline.length) &&
          Object.values(result.streams.stress).every(line => line.allocations === null || line.allocations.length === result.monthly.stress.length) &&
          (Object.keys(result.delta) as (keyof typeof result.delta)[]).every(key => {
            const before = result.baseline[key], after = result.stress[key], change = result.delta[key];
            if (typeof before === 'string' && typeof after === 'string' && typeof change === 'string' &&
                key !== 'first_shortfall_month') return BigInt(after) - BigInt(before) === BigInt(change);
            return change === null;
          }));
      }
      return reply;
    },
    async riskBaseline(session: Session, signal?: AbortSignal) {
      const baseline = await request(riskBaselineSchema, sessionPath(session) + '/risk/baseline', signal);
      checkBinding(matchesRiskBaseline(baseline, session));
      return baseline;
    },
    async runRisk(session: Session, baseline: RiskBaseline, input: RiskRequest, signal?: AbortSignal) {
      await riskOperation(session, baseline, input, 'run', signal);
      // A new session event can invalidate a group between execution and delivery.
      return riskOperation(session, baseline, input, 'result', signal);
    },
    riskResult: (session: Session, baseline: RiskBaseline, input: RiskRequest, signal?: AbortSignal) =>
      riskOperation(session, baseline, input, 'result', signal),
    async runRiskGrid(session: Session, baseline: RiskBaseline, input: RiskGridRequest, signal?: AbortSignal) {
      await riskGridOperation(session, baseline, input, 'run', signal);
      return riskGridOperation(session, baseline, input, 'result', signal);
    },
    riskGridResult: (session: Session, baseline: RiskBaseline, input: RiskGridRequest, signal?: AbortSignal) =>
      riskGridOperation(session, baseline, input, 'result', signal),
    catalog: (query: CatalogQuery, signal?: AbortSignal) => {
      const params = new URLSearchParams();
      for (const [key, value] of Object.entries(query)) if (value !== undefined && value !== '') params.set(key, String(value));
      return request(catalogSchema, '/api/atlas/catalog?' + params.toString(), signal);
    },
    async executeAx(session: Session, input: AxQuery, signal?: AbortSignal) {
      const operation_id = crypto.randomUUID();
      const reply = await request(axExecutionSchema, '/api/ax/sessions/' + session.session_id + '/execute', signal, 'POST', {
        operation_id, query_mode: 'composite', ...input,
        expected_review: { event_version: session.event_version, revision: session.view.revision,
          request_sequence: session.view.request_sequence },
      }, configuredTimeout ?? 90_000);
      const matches = (binding: typeof reply.binding) => binding.session_id === session.session_id &&
        binding.event_version === session.event_version && binding.revision === session.view.revision &&
        binding.source_snapshot === session.view.snapshot_id;
      checkBinding(reply.operation_id === operation_id && matches(reply.binding) &&
        (!reply.review || (matches(reply.review.snapshot.binding) &&
          reply.review.snapshot.binding.site_id === session.view.mapping.plan_site_id)));
      return reply;
    },
    async executeAxGlobal(input: AxGlobalQuery) {
      const operation_id = crypto.randomUUID();
      const reply = await request(axGlobalExecutionSchema, '/api/ax/execute', undefined, 'POST',
        { operation_id, ...input }, configuredTimeout ?? 90_000);
      checkBinding(reply.operation_id === operation_id && reply.path === ('intent' in input ? input.intent.path : 'discover') &&
        (!reply.project_binding || ('intent' in input && input.intent.path === 'reassess' &&
          reply.project_binding.project_id === input.intent.project_id)));
      return reply;
    },
    async applyAxDevelopment(session: Session, approval: DevelopmentApproval, operation_id: string) {
      checkBinding(approval.event_version === session.event_version);
      const reply = await request(axAppliedSchema, '/api/ax/sessions/' + session.session_id + '/execute', undefined, 'POST', {
        operation_id, intent: { ...approval, confirmed: true },
      }, configuredTimeout ?? 90_000);
      const alternative = reply.alternative;
      checkBinding(reply.baseline.session_id === session.session_id && reply.baseline.event_version === session.event_version &&
        alternative.session_id !== session.session_id && alternative.event_version === 0 &&
        alternative.view.snapshot_id === session.view.snapshot_id &&
        alternative.view.mapping.site_id === session.view.mapping.site_id &&
        alternative.view.mapping.site_version === session.view.mapping.site_version);
      return alternative;
    },
    health: (signal?: AbortSignal) => request(healthSchema, '/health', signal),
    example: (exampleCase: ExampleCase, signal?: AbortSignal) =>
      request(viewSchema, '/api/x1/examples?case=' + encodeURIComponent(exampleCase), signal),
    async source(sourceCase: SourceCase, signal?: AbortSignal) {
      const reply = await request(sourceSchema, '/api/review/source?case=' + encodeURIComponent(sourceCase), signal);
      checkBinding(reply.fixture_case === sourceCase);
      return reply;
    },
    async projectSource(reference: string | { siteId: string }, signal?: AbortSignal) {
      const byCatalog = typeof reference === 'string';
      const query = new URLSearchParams(byCatalog ? [['catalog_id', reference]] : [['site_id', reference.siteId]]);
      const reply = await request(sourceSchema, '/api/review/project-source?' + query,
        signal, 'GET', undefined, projectTimeoutMs);
      const source = reply.response;
      const project = source.project_review;
      const regional = project?.regional_evidence;
      const linked = regional?.catalog_id === reference &&
        regional?.identity_relationship.catalog_id === project?.catalog_id;
      checkBinding(reply.fixture_case === 'recorded' && !reply.simulated && source.mode === 'recorded' &&
        project && source.records?.length === 1 &&
        (byCatalog ? project.catalog_id === reference || linked : source.records[0].site_id === reference.siteId) &&
        matchesRegulatorySourceBinding(source));
      return reply;
    },
    async create(exampleCase: ExampleCase, signal?: AbortSignal) {
      const reply = await request(sessionSchema, '/api/x1/sessions', signal, 'POST', { case: exampleCase });
      checkBinding(reply.event_version === 0);
      return reply;
    },
    async select(selection: SourceSelection, signal?: AbortSignal) {
      const reply = await request(sessionSchema, '/api/review/sessions', signal, 'POST', selection,
        selection.catalog_id ? projectTimeoutMs : timeoutMs);
      const context = reply.source_selection;
      checkBinding(reply.event_version === 0 && context &&
        context.site_id === selection.site_id && context.source_snapshot === selection.source_snapshot &&
        context.source_case === selection.source_case && context.catalog_id === selection.catalog_id && context.use_fallback === selection.use_fallback &&
        context.selected_mode === reply.view.mode &&
        reply.view.snapshot_id === selection.source_snapshot && reply.view.mapping.site_id === selection.site_id &&
        matchesRegulatorySourceBinding(reply.view.source));
      return reply;
    },
    async rebind(intent: RebindIntent) {
      const reply = await request(rebindReplySchema, '/api/review/sessions', undefined, 'POST', {
        ...intent.selection, rebinding: intent.rebinding,
      });
      checkBinding(matchesRebind(reply, intent) && matchesRegulatorySourceBinding(reply.view.source));
      return reply;
    },
    async refresh(session: Session, signal?: AbortSignal) {
      const reply = await request(sessionSchema, sessionPath(session), signal);
      checkBinding(sameSession(session, reply) && reply.event_version >= session.event_version &&
        reply.view.revision >= session.view.revision &&
        reply.view.request_sequence >= session.view.request_sequence);
      if (reply.event_version === session.event_version) {
        checkBinding(reply.view.revision === session.view.revision &&
          reply.view.request_sequence === session.view.request_sequence);
      }
      return reply;
    },
    async command(session: Session, command: Command, signal?: AbortSignal, operationId = crypto.randomUUID()) {
      const reply = await request(sessionSchema, sessionPath(session) + '/commands', signal, 'POST', {
        ...command, operation_id: operationId, revision: session.view.revision,
      }, configuredTimeout ?? 30_000);
      const { operation } = command;
      const edits = operation === 'edit' || operation === 'restore' || operation === 'undo' || operation === 'attach_screening';
      const starts = operation === 'begin' || operation === 'calculate';
      checkBinding(sameSession(session, reply) && reply.operation_id === operationId &&
        reply.event_version === session.event_version + 1 &&
        reply.view.revision === session.view.revision + Number(edits) &&
        reply.view.request_sequence === session.view.request_sequence + Number(starts) &&
        (operation !== 'begin' || reply.job_id));
      return reply;
    },
    async compare(baseline: Session, alternative: Session, signal?: AbortSignal) {
      const reply = await request(comparisonSchema, '/api/x1/compare', signal, 'POST', {
        baseline_session_id: baseline.session_id, alternative_session_id: alternative.session_id,
        baseline_event_version: baseline.event_version, alternative_event_version: alternative.event_version,
      });
      checkBinding(reply.baseline.session_id === baseline.session_id &&
        reply.baseline.event_version === baseline.event_version &&
        reply.alternative.session_id === alternative.session_id &&
        reply.alternative.event_version === alternative.event_version);
      if (reply.comparison.state === 'comparable') {
        checkBinding(matchesComparison(reply.comparison, baseline, alternative));
      }
      return reply;
    },
    delete: (session: Session, signal?: AbortSignal) =>
      request(deletionSchema, sessionPath(session), signal, 'DELETE'),
  };
}

type Outcome<T> = { value: T } | { error: unknown };

// One instance per UI slot. The synchronous publish closes the check/commit race.
const managementRegistrationSchema = z.strictObject({
  proposal_id: z.string().min(1),
  site: z.record(z.string(), z.unknown()),
  plan_ref: z.string().min(1),
  scenario_ref: z.string().min(1),
  source_snapshot: z.record(z.string(), z.unknown()),
  provenance: z.record(z.string(), z.unknown()),
  management_start_date: z.iso.date(),
  baseline: z.record(z.string(), z.unknown()),
  owner: z.string().nullable().optional(),
  decision_reference: z.strictObject({
    decision: z.string().min(1), note: z.string().min(1),
    session_id: z.string().regex(/^[a-f0-9]{32}$/), event_version: z.number().int().nonnegative(),
    input_hash: z.string().regex(/^[a-f0-9]{64}$/),
  }).optional(),
});
export type ManagementRegistration = z.input<typeof managementRegistrationSchema>;

export async function listManagementProjects(signal: AbortSignal) {
  return parseProjects(await readManagement('/api/management/projects', signal));
}

export async function loadProject(id: string, signal: AbortSignal): Promise<Project> {
  const project = projectSchema.parse(await readManagement('/api/management/projects/' + encodeURIComponent(id), signal));
  if (project.id !== id) throw new Error('management_identity_mismatch');
  return project;
}

export async function registerManagement(input: ManagementRegistration): Promise<Project> {
  const endpoint = '/api/management/projects';
  const body = JSON.stringify(managementRegistrationSchema.parse(input));
  const submitted: unknown = JSON.parse(body);
  const matches = (project: Project) => /^[a-f0-9]{32}$/.test(project.id) && sameJson(project.registration, submitted);
  try {
    const reply = await managementFetch(endpoint, {
      method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body,
    });
    if (!reply.ok) {
      const payload = await reply.json().catch(() => null);
      throw Error(payload?.error === 'management_storage_unconfigured' ? 'management_unconfigured' : 'management_register_' + reply.status);
    }
    const project = projectSchema.parse(await reply.json());
    if (!matches(project)) throw Error('management_registration_mismatch');
    return project;
  } catch (error) {
    if (error instanceof Error && /^management_(unconfigured|register_4(?!09)\d\d)$/.test(error.message)) throw error;
    // A timed-out or malformed acknowledgement can follow a committed write.
    // Verify the exact registration before presenting the success state.
    const reply = await managementFetch(endpoint + '?' + new URLSearchParams({ proposal_id: input.proposal_id }),
      { headers: { Accept: 'application/json' }, cache: 'no-store' });
    if (!reply.ok) throw error;
    const projects = projectSchema.array().parse(await reply.json());
    if (projects.length === 1 && matches(projects[0])) return projects[0];
    throw error;
  }
}

export class LatestRequest {
  private pending?: AbortController;

  invalidate() {
    const previous = this.pending;
    this.pending = undefined;
    previous?.abort();
  }

  async run<T>(load: (signal: AbortSignal) => Promise<T>, publish: (outcome: Outcome<T>) => void) {
    this.invalidate();
    const controller = new AbortController();
    this.pending = controller;
    let outcome: Outcome<T>;
    try {
      outcome = { value: await load(controller.signal) };
    } catch (error) {
      outcome = { error };
    }
    if (this.pending === controller) {
      this.pending = undefined;
      publish(outcome);
    }
  }
}
