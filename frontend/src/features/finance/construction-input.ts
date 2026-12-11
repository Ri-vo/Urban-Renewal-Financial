import type { ReviewRequest } from '../../contracts';

const todayIso = () => new Date().toISOString().slice(0, 10);

/** Convert KRW/pyeong to KRW/m2 using 1 pyeong = 400/121 m2 (* 0.3025). */
export function pyeongRateToKrwPerM2(raw: string | number): string {
  const n = Number(String(raw).trim());
  if (!Number.isFinite(n) || n <= 0) throw new Error('유효한 평당 공사비 숫자가 아닙니다.');
  return Number((n * 0.3025).toFixed(6)).toString();
}

function updateConstructionCost(
  request: ReviewRequest,
  {
    rate,
    totalKrw,
    vatBasis,
    includesFinance,
    preserveIncludesFinance = true,
    isSourceAdoption = false,
    sourceRef,
    asOf,
    note,
    evidenceNote,
    basis,
    basisAreaM2,
    markPlanAssumed,
  }: {
    rate?: string | null;
    totalKrw?: number;
    vatBasis?: string;
    includesFinance?: boolean | null;
    preserveIncludesFinance?: boolean;
    isSourceAdoption?: boolean;
    sourceRef?: string;
    asOf?: string;
    note?: string;
    evidenceNote?: string;
    basis?: 'total_gfa_m2' | 'explicit';
    basisAreaM2?: string | null;
    markPlanAssumed?: boolean;
  },
): ReviewRequest {
  const next = structuredClone(request) as any;
  const today = todayIso();
  const prevEv = next.budget.base_evidence.construction ?? {};
  // The active calculation assumption is not proof of the underlying contract.
  // Preserve any original observation verbatim for audit and export consumers.
  // For older requests the original is the currently active evidence; for
  // subsequent edits it is the retained, unmodified original.
  const originalEvidence = next.construction_observed_evidence ??
    ((prevEv.status === 'observed' || prevEv.status === 'derived')
      ? {
          ...structuredClone(prevEv),
          // Snapshot the inputs before editing. Plan/semantic declarations may
          // themselves be assumptions; this does not verify a contract's area.
          input_snapshot: {
            version: 'construction-observation-1',
            construction_rate_krw_m2: next.scenario?.construction_rate_krw_m2 ?? null,
            construction_total: structuredClone(next.p33_construction_total ?? null),
            construction_basis: next.plan.construction_basis ?? null,
            construction_basis_area_m2: next.plan.construction_basis_area_m2 ?? null,
            plan_evidence_status: next.plan.evidence_status ?? 'unknown',
            observed_total_gfa_m2: next.plan.areas?.observed_total_gfa_m2 ?? null,
            assumed_total_gfa_m2: next.plan.areas?.assumed_total_gfa_m2 ?? null,
            finance_scope: structuredClone(next.semantic_scope?.cost_finance?.construction ?? null),
          },
        } : undefined);
  if (originalEvidence !== undefined) next.construction_observed_evidence = originalEvidence;

  const prevRate = request.scenario?.construction_rate_krw_m2 ?? null;
  const prevTotal = (request.p33_construction_total as { value?: string | number } | undefined)?.value;
  const rateAmountChanged = rate !== undefined && (
    prevTotal !== undefined ||
    (rate === null) !== (prevRate === null) ||
    (rate !== null && prevRate !== null && Number(rate) !== Number(prevRate))
  );
  const totalAmountChanged = totalKrw !== undefined && (
    prevTotal === undefined || Number(totalKrw) !== Number(prevTotal)
  );
  const amountChanged = rateAmountChanged || totalAmountChanged;

  if (totalKrw !== undefined) {
    next.scenario.construction_rate_krw_m2 = null;
    next.p33_construction_total = {
      unit: 'KRW',
      status: 'assumed',
      value: totalKrw,
      as_of: asOf ?? (isSourceAdoption || totalAmountChanged ? today : String(prevEv.as_of || today)),
      ...(sourceRef ? { source_ref: sourceRef } : {}),
      note: note ?? '사용자가 직접공사비 총액 가정을 입력했습니다.',
    };
  } else if (rate !== undefined) {
    delete next.p33_construction_total;
    next.scenario.construction_rate_krw_m2 = rate;
  }

  if (basis !== undefined) {
    next.plan.construction_basis = basis;
    next.plan.construction_basis_area_m2 =
      basis === 'total_gfa_m2'
        ? null
        : (basisAreaM2 === undefined ? (next.plan.construction_basis_area_m2 ?? null) : basisAreaM2);
    if (markPlanAssumed !== false) next.plan.evidence_status = 'assumed';
  } else if (basisAreaM2 !== undefined) {
    next.plan.construction_basis = 'explicit';
    next.plan.construction_basis_area_m2 = basisAreaM2;
    if (markPlanAssumed !== false) next.plan.evidence_status = 'assumed';
  }

  const isCleared = totalKrw === undefined && rate === null;
  const resolvedVat = vatBasis ?? (isSourceAdoption ? 'unknown' : String(prevEv.vat_basis || 'unknown'));
  const resolvedRef = sourceRef ?? (isCleared || (!isSourceAdoption && amountChanged) ? 'user-input-construction' : String(prevEv.source_ref || 'user-confirmed-construction'));
  const resolvedAsOf = asOf ?? (isSourceAdoption || isCleared || amountChanged ? today : String(prevEv.as_of || today));
  const resolvedNote = evidenceNote ?? note ?? (isSourceAdoption ? '사용자가 직접공사비 가정을 입력했습니다.' : String(prevEv.note || '사용자가 직접공사비 가정을 입력했습니다.'));
  next.budget.base_evidence.construction = isCleared
    ? { status: 'unknown', source_ref: resolvedRef, as_of: today, note: 'Unavailable', vat_basis: resolvedVat }
    : {
        status: 'assumed',
        source_ref: resolvedRef,
        as_of: resolvedAsOf,
        vat_basis: resolvedVat,
        note: resolvedNote,
      };

  const prevEntry = next.semantic_scope?.cost_finance?.construction;
  const hasExplicitFinance = includesFinance !== undefined;
  const resolvedFinance =
    !isSourceAdoption && preserveIncludesFinance && prevEntry && 'includes_finance' in prevEntry
      ? prevEntry.includes_finance
      : (hasExplicitFinance ? includesFinance : null);

  if (next.semantic_scope || (!isCleared && typeof resolvedFinance === 'boolean')) {
    const periods = Array.isArray(next.scenario?.periods) ? [...next.scenario.periods] : [];
    const hasRevenues = next.budget?.revenues && Object.keys(next.budget.revenues).length > 0;
    next.semantic_scope = {
      version: 'x1-finance-input-1',
      source_ref: isSourceAdoption ? resolvedRef : (next.semantic_scope?.source_ref || resolvedRef),
      revenue_kinds: hasRevenues ? { ...(next.semantic_scope?.revenue_kinds ?? {}) } : {},
      cost_finance: {
        construction: {
          includes_finance: resolvedFinance,
          evidence_ref: resolvedRef,
          periods,
          vat_basis: resolvedVat,
        },
      },
    };
  }
  return next;
}

export function applyConstructionRateInput(
  request: ReviewRequest,
  options: Omit<Parameters<typeof updateConstructionCost>[1], 'totalKrw' | 'evidenceNote'>,
): ReviewRequest {
  return updateConstructionCost(request, options);
}

export function applyConstructionTotalInput(
  request: ReviewRequest,
  options: Omit<Parameters<typeof updateConstructionCost>[1], 'rate' | 'basis' | 'basisAreaM2' | 'markPlanAssumed'>,
): ReviewRequest {
  return updateConstructionCost(request, { ...options, preserveIncludesFinance: options.preserveIncludesFinance ?? false });
}
