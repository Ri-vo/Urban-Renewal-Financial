import type { ReviewRequest } from '../../contracts';

const todayIso = () => new Date().toISOString().slice(0, 10);

/**
 * Convert KRW/pyeong to exact KRW/m2 using statutory 1 pyeong = 400/121 m2 (i.e. * 0.3025).
 * Uses BigInt decimal arithmetic so values like 7,130,000 KRW/pyeong convert to exact 2,156,825 KRW/m2.
 */
export function pyeongRateToKrwPerM2(raw: string | number): string {
  const text = String(raw).trim();
  const match = /^(\d+)(?:\.(\d{1,6}))?$/.exec(text);
  if (!match) throw new Error('유효한 평당 공사비 숫자가 아닙니다.');
  const [, whole, frac = ''] = match;
  const scale = 10n ** BigInt(frac.length);
  const scaled = BigInt(whole + frac);
  if (scaled <= 0n) throw new Error('공사비 단가는 0보다 커야 합니다.');
  // * 0.3025 = * 3025 / 10000
  const numer = scaled * 3025n;
  const denom = scale * 10000n;
  const integer = numer / denom;
  const rem = numer % denom;
  if (rem === 0n) return integer.toString();
  const fracDigits = ((rem * 1_000_000n + denom / 2n) / denom).toString().padStart(6, '0').replace(/0+$/, '');
  return fracDigits ? `${integer}.${fracDigits}` : integer.toString();
}

export function syncConstructionSemanticScope(
  next: Record<string, any>,
  options: {
    includesFinance?: boolean | null;
    preserveIncludesFinance?: boolean;
    evidenceRef?: string;
    scopeSourceRef?: string;
    createIfMissing?: boolean;
  } = {},
) {
  const construction = next.budget?.base_evidence?.construction;
  if (!construction || typeof construction !== 'object') return;
  const periods = Array.isArray(next.scenario?.periods) ? [...next.scenario.periods] : [];
  const ref = options.evidenceRef || String(construction.source_ref || 'user-confirmed-construction');
  const vatBasis = String(construction.vat_basis || 'not_applicable');
  const existingScope = next.semantic_scope && typeof next.semantic_scope === 'object' ? next.semantic_scope : null;
  const existingEntry = existingScope?.cost_finance?.construction;
  const preserve = options.preserveIncludesFinance !== false;
  const includesFinance =
    preserve && existingEntry && 'includes_finance' in existingEntry
      ? existingEntry.includes_finance
      : (options.includesFinance === undefined ? false : options.includesFinance);

  if (!existingScope && options.createIfMissing === false) return;

  const hasRevenues = next.budget?.revenues && Object.keys(next.budget.revenues).length > 0;
  next.semantic_scope = {
    version: 'x1-finance-input-1',
    source_ref: existingScope?.source_ref || options.scopeSourceRef || 'user-confirmed-construction-scope',
    revenue_kinds: hasRevenues ? { ...(existingScope?.revenue_kinds ?? {}) } : {},
    cost_finance: {
      construction: {
        includes_finance: includesFinance,
        evidence_ref: ref,
        periods,
        vat_basis: vatBasis,
      },
    },
  };
}

export function applyConstructionRateInput(
  request: ReviewRequest,
  options: {
    rate: string | null;
    vatBasis?: string;
    includesFinance?: boolean | null;
    preserveIncludesFinance?: boolean;
    sourceRef?: string;
    scopeSourceRef?: string;
    asOf?: string;
    note?: string;
    basis?: 'total_gfa_m2' | 'explicit';
    basisAreaM2?: string | null;
    markPlanAssumed?: boolean;
  },
): ReviewRequest {
  const next = structuredClone(request) as any;
  const today = todayIso();
  delete next.p33_construction_total;
  next.scenario.construction_rate_krw_m2 = options.rate;

  if (options.basis !== undefined) {
    next.plan.construction_basis = options.basis;
    if (options.basis === 'total_gfa_m2') {
      next.plan.construction_basis_area_m2 = null;
    } else if (options.basisAreaM2 !== undefined) {
      next.plan.construction_basis_area_m2 = options.basisAreaM2;
    }
    if (options.markPlanAssumed !== false) {
      next.plan.evidence_status = 'assumed';
    }
  } else if (options.basisAreaM2 !== undefined) {
    next.plan.construction_basis = 'explicit';
    next.plan.construction_basis_area_m2 = options.basisAreaM2;
    if (options.markPlanAssumed !== false) {
      next.plan.evidence_status = 'assumed';
    }
  }

  const prevEv = next.budget.base_evidence.construction ?? {};
  if (options.rate === null) {
    next.budget.base_evidence.construction = {
      status: 'unknown',
      source_ref: options.sourceRef ?? 'user-input-construction',
      as_of: today,
      note: 'Unavailable',
      vat_basis: options.vatBasis ?? 'not_applicable',
    };
    if (next.semantic_scope) {
      syncConstructionSemanticScope(next, {
        includesFinance: options.includesFinance,
        preserveIncludesFinance: options.preserveIncludesFinance,
        evidenceRef: next.budget.base_evidence.construction.source_ref,
        scopeSourceRef: options.scopeSourceRef,
        createIfMissing: false,
      });
    }
    return next;
  }

  const vatBasis = options.vatBasis ?? String(prevEv.vat_basis || 'not_applicable');
  const sourceRef = options.sourceRef ?? 'user-input-construction';
  next.budget.base_evidence.construction = {
    ...prevEv,
    status: 'assumed',
    source_ref: sourceRef,
    as_of: options.asOf ?? today,
    vat_basis: vatBasis,
    note: options.note ?? '사용자가 직접공사비 단가 가정을 입력했습니다.',
  };

  syncConstructionSemanticScope(next, {
    includesFinance: options.includesFinance,
    preserveIncludesFinance: options.preserveIncludesFinance,
    evidenceRef: sourceRef,
    scopeSourceRef: options.scopeSourceRef,
    createIfMissing: true,
  });
  return next;
}

export function applyConstructionTotalInput(
  request: ReviewRequest,
  options: {
    totalKrw?: number;
    vatBasis: string;
    includesFinance?: boolean | null;
    preserveIncludesFinance?: boolean;
    sourceRef?: string;
    scopeSourceRef?: string;
    asOf?: string;
    note?: string;
    evidenceNote?: string;
  },
): ReviewRequest {
  const next = structuredClone(request) as any;
  const today = todayIso();
  next.scenario.construction_rate_krw_m2 = null;

  if (options.totalKrw !== undefined) {
    next.p33_construction_total = {
      unit: 'KRW',
      status: 'assumed',
      value: options.totalKrw,
      as_of: options.asOf ?? today,
      ...(options.sourceRef ? { source_ref: options.sourceRef } : {}),
      note: options.note ?? '사용자가 직접공사비 총액 가정을 입력했습니다.',
    };
  }

  const prevEv = next.budget.base_evidence.construction ?? {};
  const sourceRef = options.sourceRef ?? (prevEv.status === 'unknown' ? 'user-confirmed-construction' : String(prevEv.source_ref || 'user-confirmed-construction'));
  next.budget.base_evidence.construction = {
    ...prevEv,
    status: 'assumed',
    source_ref: sourceRef,
    as_of: options.asOf ?? today,
    vat_basis: options.vatBasis,
    note: options.evidenceNote ?? (prevEv.status === 'unknown' || prevEv.vat_basis !== options.vatBasis
      ? '사용자가 확인한 직접공사비 산정 범위'
      : String(prevEv.note || '사용자가 확인한 직접공사비 산정 범위')),
  };

  syncConstructionSemanticScope(next, {
    includesFinance: options.includesFinance,
    preserveIncludesFinance: options.preserveIncludesFinance,
    evidenceRef: sourceRef,
    scopeSourceRef: options.scopeSourceRef,
    createIfMissing: true,
  });
  return next;
}
