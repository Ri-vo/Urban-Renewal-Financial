import { useEffect, useRef, useState } from 'react';
import type { Session } from '../../contracts';
import type { createApiClient } from '../../api';
import { ApiError } from '../../api';
import { matchesRiskBaseline, type RiskBaseline } from '../risk/risk-contract';
import { reviewState } from '../../state';
import type { StressReply, StressTerms } from './contract';

type Api = ReturnType<typeof createApiClient>;
type Operation = { key: string; baseline: RiskBaseline; operationId: string; terms: StressTerms; terminal: boolean };
export type StressState =
  | { state: 'idle' | 'stale'; reply: null }
  | { state: 'calculating' | 'error'; reply: null; message?: string }
  | { state: 'calculated' | 'not_calculable' | 'not_applicable'; reply: StressReply };

const COST_SEMANTIC_BLOCKS = new Set([
  'semantic_classification_required',
  'semantic_scope_unverified',
  'finance_cost_scope_unresolved',
  'finance_inclusive_cost_unsupported',
]);
const REV_SEMANTIC_BLOCKS = new Set([
  'refundability_unresolved',
  'refundable_amount_unsupported',
]);

export function stressCapabilities(session: Session | null) {
  const full = session ? reviewState.currentResult(session) : null;
  const scoped = full || !session ? null : reviewState.currentScopedResult(session);
  const active = full ?? scoped;
  const violated = (active as { financing_constraints?: { state?: string } } | null)?.financing_constraints?.state === 'violated';
  if (!active || violated || scoped?.reason === 'unsupported_interest_mode') {
    return { eligible: false, hasCost: false, hasDelay: false, hasFinancing: false };
  }
  const semanticReason = scoped?.semantic_reason ?? undefined;
  const costBlocked = Boolean(semanticReason && COST_SEMANTIC_BLOCKS.has(semanticReason));
  const revBlocked = Boolean(semanticReason && REV_SEMANTIC_BLOCKS.has(semanticReason));
  const hasCost = !costBlocked && (full
    ? typeof full.economics.cost_before_finance === 'number'
    : typeof scoped!.scoped_metrics?.cost_before_finance === 'number');
  const gsLine = active.lines?.find(line => line.id === 'general_sale');
  const hasDelay = !revBlocked && (gsLine
    ? gsLine.economic_total !== null && gsLine.cash_total != null &&
      gsLine.cash_total > 0 && Array.isArray(gsLine.allocations) && gsLine.allocations.length > 0
    : !!full && full.economics.revenue > 0 && full.periods.some(period => period.receipts > 0));
  const hasFinancing = !!full || typeof scoped!.scoped_metrics?.finance_cost === 'number';
  return { eligible: hasCost || hasDelay, hasCost, hasDelay, hasFinancing };
}

export function stressBlockReason(
  session: Session | null,
  { busy = false, needsRefresh = false, draftBlocked = false }: { busy?: boolean; needsRefresh?: boolean; draftBlocked?: boolean } = {},
): string | null {
  if (!session) return '검토할 사업지를 선택하거나 직접 조건을 입력한 뒤 사업수지를 산정하세요.';
  if (draftBlocked) return '적용되지 않은 입력 변경이 있습니다. 상단 또는 상세 조건에서 입력을 적용하고 재산정한 뒤 스트레스를 실행할 수 있습니다.';
  if (needsRefresh) return '세션 상태를 다시 불러온 뒤 재산정하면 스트레스를 실행할 수 있습니다.';
  if (busy) return '계산이 진행 중입니다. 완료 후 스트레스 조건을 실행하세요.';
  const full = reviewState.currentResult(session);
  const scoped = full ? null : reviewState.currentScopedResult(session);
  const active = full ?? scoped;
  if (!active) return '먼저 상단에서 사업수지 산정(또는 재산정)을 실행해 기준 결과를 만드세요.';
  if (scoped?.reason === 'unsupported_interest_mode') {
    return '현재 이자 산정 방식은 지원하지 않습니다. 상세 조건 → 기간·수납·지급·금융비용 가정 수정에서 월별 명시 일정으로 변경하세요.';
  }
  const { eligible } = stressCapabilities(session);
  if (eligible) return null;
  if (scoped?.semantic_reason) {
    if (REV_SEMANTIC_BLOCKS.has(scoped.semantic_reason)) {
      return '분양·수입 항목의 환불 가능 여부 또는 적용 범위가 미확인 상태입니다. 사업비·수입 구성을 확인한 뒤 재산정하세요.';
    }
    return '직접공사비의 VAT 기준 또는 금융비 포함 여부가 미확인 상태입니다. 상세 조건 → 공사비 산정 기준에서 확인한 뒤 재산정하세요.';
  }
  return '공사비 증가 스트레스를 위한 직접공사비(상세 조건 → 공사비 산정 기준) 또는 수납 지연 스트레스를 위한 일반분양 수납 일정(상세 조건 → 기간·수납·지급 일정) 중 하나 이상이 먼저 산정되어야 합니다.';
}

export function stressBaselineSupported(session: Session | null): boolean {
  return stressCapabilities(session).eligible;
}

export function contextKey(session: Session | null, enabled: boolean): string {
  const result = session && (reviewState.currentResult(session) ?? reviewState.currentScopedResult(session));
  if (!enabled || !session || !result) return '';
  return JSON.stringify([session.session_id, session.event_version, session.view.revision,
    session.view.request_sequence, session.view.snapshot_id, session.view.mapping, result.binding]);
}

export function useFixedStress(api: Api, session: Session | null, enabled: boolean) {
  const key = contextKey(session, enabled);
  const current = useRef({ key, session });
  current.current = { key, session };
  const [baselineRef, setBaselineRef] = useState<{ key: string; value: RiskBaseline } | null>(null);
  const [stored, setStored] = useState<{ key: string; value: StressState }>({ key: '', value: { state: 'idle', reply: null } });
  const operation = useRef<Operation | null>(null);
  const inflight = useRef<number | null>(null);
  const generation = useRef(0);
  const checking = useRef<Operation | null>(null);

  useEffect(() => {
    generation.current += 1;
    operation.current = null;
    setBaselineRef(null);
    const target = current.current.session;
    if (key && target) {
      void api.riskBaseline(target).then(value => {
        if (current.current.key === key && current.current.session &&
            matchesRiskBaseline(value, current.current.session)) setBaselineRef({ key, value });
      }).catch(() => { /* The calculation action reports a current baseline failure. */ });
    }
    setStored(previous => ({ key, value: { state: previous.value.state === 'idle' ? 'idle' : 'stale', reply: null } }));
  }, [key]);

  async function dispatch(op: Operation, serial: number, replay = false) {
    if (op.terminal || current.current.key !== op.key || !current.current.session) return;
    if (replay) {
      if (checking.current === op) return;
      checking.current = op;
    } else {
      if (inflight.current === serial) return;
      inflight.current = serial;
    }
    setStored({ key: op.key, value: { state: 'calculating', reply: null } });
    try {
      const reply = await api.fixedStress(current.current.session, op.baseline, op.operationId, op.terms);
      const latest = current.current;
      if (op.terminal || operation.current !== op || serial !== generation.current || latest.key !== op.key || !latest.session ||
          !matchesRiskBaseline(reply.baseline, latest.session)) return;
      if (reply.result.state === 'calculating') {
        setStored({ key: op.key, value: { state: 'calculating', reply: null } });
      } else if (reply.result.state === 'error') {
        op.terminal = true;
        operation.current = null;
        setStored({ key: op.key, value: { state: 'error', reply: null, message: reply.result.reason } });
      } else {
        op.terminal = true;
        setStored({ key: op.key, value: { state: reply.result.state, reply } });
      }
    } catch (error) {
      if (op.terminal || operation.current !== op || serial !== generation.current || current.current.key !== op.key) return;
      if (error instanceof ApiError && (error.code === 'risk_baseline_changed' || error.kind === 'binding_mismatch')) {
        operation.current = null;
        setStored({ key: op.key, value: { state: 'stale', reply: null } });
      } else {
        const reason = error instanceof ApiError ? error.code ?? error.kind : 'network';
        if (reason === 'operation_id_conflict') operation.current = null;
        setStored({ key: op.key, value: { state: 'error', reply: null, message: reason } });
      }
    } finally {
      if (replay && checking.current === op) checking.current = null;
      if (!replay && inflight.current === serial) inflight.current = null;
    }
  }

  async function execute(terms: StressTerms) {
    if (inflight.current === generation.current || !key || !session) return;
    const serial = ++generation.current;
    inflight.current = serial;
    operation.current = null;
    setStored({ key, value: { state: 'calculating', reply: null } });
    try {
      const baseline = await api.riskBaseline(session);
      if (serial !== generation.current || current.current.key !== key || !current.current.session ||
          !matchesRiskBaseline(baseline, current.current.session)) return;
      const op = { key, baseline, operationId: crypto.randomUUID(), terms, terminal: false };
      operation.current = op;
      if (inflight.current === serial) inflight.current = null;
      await dispatch(op, serial);
    } catch (error) {
      if (serial === generation.current && current.current.key === key)
        setStored({ key, value: { state: 'error', reply: null, message: error instanceof ApiError && error.code ? error.code : 'network' } });
    } finally {
      if (inflight.current === serial) inflight.current = null;
    }
  }

  async function check() {
    const op = operation.current;
    if (op) await dispatch(op, generation.current, true);
  }

  const value: StressState = stored.key === key && key ? stored.value :
    { state: stored.value.state === 'idle' ? 'idle' : 'stale', reply: null };
  return { value, execute, check, baselineRunId: baselineRef?.key === key ? baselineRef.value.run_id : null, canCheck: !!operation.current && operation.current.key === key };
}
