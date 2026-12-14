import { useDraftSnapshot, type DraftProps } from '../finance/editor-drafts';
import type { AutomaticValue } from '../../state';
import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from 'react';
import { z } from 'zod';
import type { ProjectReview, ReviewRequest, Session } from '../../contracts';
import { Button } from '../../previews/evidence-and-claims/primitives';
import { ProjectSpatialFacts } from './ProjectSpatialFacts';
import type { ParcelAreaReference } from './SpatialAnalysisPanel';
import {
  areaFields,
  developmentDraft,
  developmentRequest,
  farSubtotalAssumption,
  withFarSubtotalAssumption,
  hasIndependentTotal,
  type DevelopmentDraft,
  type GfaCalculationMethod,
} from './development-draft';
import {
  extractFieldConflicts,
  formatAreaDisplay,
  formatCountDisplay,
  resolveFieldProvenance,
} from './plan-provenance';
import {
  appliedPlanQuantities,
  primaryQuantityKeys,
  quantityForPlan,
  type BaselinePlan,
} from './studio-model';
import { HousingTypesTable } from './HousingTypesTable';
import { salePriceReferences, salePriceTypeReference } from '../finance/price-adoption';
import { buildScreeningModel } from '../screening/screening-presentation';

const planDetailSchema = z.object({
  evidence_ids: z.array(z.string()).optional(),
  total_units: z.int().nonnegative().nullish(),
  products: z
    .array(
      z.looseObject({
        type_id: z.string(),
        units: z.int().nonnegative().nullable(),
        private_m2: z.union([z.string(), z.number()]).nullable().optional(),
        common_m2: z.union([z.string(), z.number()]).nullable().optional(),
        other_common_m2: z.union([z.string(), z.number()]).nullable().optional(),
        supply_m2: z.union([z.string(), z.number()]).nullable().optional(),
        contract_m2: z.union([z.string(), z.number()]).nullable().optional(),
      }),
    )
    .nullable(),
  allocations: z
    .object({
      general_sale: z.int().nonnegative().nullable(),
      member_including_reserved: z.int().nonnegative().nullable().optional(),
      rental: z.int().nonnegative().nullable().optional(),
    })
    .nullish(),
  areas: z.record(z.string(), z.unknown()).optional(),
});

const INTEGER_KEYS = new Set(['total_units', 'general_sale_units', 'member_units', 'rental_units']);

function formatDecimalInput(value: number): string {
  if (!Number.isFinite(value)) return '';
  return String(Math.round(value * 10000) / 10000);
}

function parseNonNegative(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed || !/^\d{1,24}(?:\.\d{1,8})?$/.test(trimmed)) return null;
  const n = Number(trimmed);
  return Number.isFinite(n) && n >= 0 ? n : null;
}

function validateDraft(base: DevelopmentDraft, draft: DevelopmentDraft, request: ReviewRequest, preserveTotal: boolean): string | null {
  try {
    developmentRequest(request, base, draft, preserveTotal);
    return null;
  } catch (err) {
    return err instanceof Error ? err.message : '입력을 확인하세요.';
  }
}

export function SpatialStudio({
  savedDraft, onDraftState,
  session,
  liveSession = session,
  baseline,
  locked,
  applying,
  financeDraftDirty,
  selectedParcelArea,
  recovery,
  secondarySpatial,
  onDirtyChange,
  onAutomaticValue,
  onApplyRequest,
  onUndo,
  onOpenEvidence,
  onNavigateFinance,
}: DraftProps<'development'> & {
  session: Session;
  liveSession?: Session;
  baseline: BaselinePlan | null;
  locked: boolean;
  applying: boolean;
  financeDraftDirty: boolean;
  selectedParcelArea?: ParcelAreaReference;
  recovery?: ReactNode;
  secondarySpatial?: ReactNode;
  onDirtyChange: (dirty: boolean) => void;
  onAutomaticValue?: (value: AutomaticValue) => void;
  onApplyRequest: (request: ReviewRequest) => Promise<void>;
  onUndo: () => void;
  onOpenEvidence?: () => void;
  onNavigateFinance: () => void;
}) {
  const titleId = useId();
  const housingId = `${titleId}-housing`;
  const conditionsId = `${titleId}-conditions`;

  const request = session.view.request;
  const project: ProjectReview | undefined = session.view.source.project_review;
  const screening = useMemo(() => buildScreeningModel(session), [session]);
  const regionalFar = screening.permitted ? project?.regional_evidence?.assumptions.assumed_far_percent : undefined;
  const noticeFar = screening.ratios?.FAR;
  const publishedPlanFar = screening.permitted && !screening.ratios?.hasBindingConflict &&
    noticeFar?.publishedPercent && !noticeFar.discrepancyNote && !noticeFar.conflictSummary
    ? noticeFar : null;
  const sourceFar = regionalFar?.value ?? publishedPlanFar?.publishedPercent ?? '';
  const sourceFarLabel = regionalFar ? '공개 신축 용적률' : '인가 고시의 계획 용적률';

  const [base] = useState<DevelopmentDraft>(() => {
    const initial = developmentDraft(request);
    if (regionalFar && Array.isArray(request.plan.evidence_ids) && request.plan.evidence_ids.includes(regionalFar.evidence_id)) {
      initial.references.regionalFar = [regionalFar.evidence_id];
    }
    return initial;
  });
  // Atlas catalog type is a default, not an override of a saved development assumption.
  const catalogType = project?.identity_conflict ? '' : (project?.catalog_context?.project_type ?? '').replace(/\s+/g, '');
  const catalogScopeType = (() => {
    if (['redevelopment', 'reconstruction', 'small_scale', 'urban_env_non_residential', 'residential_improvement', 'non_residential'].includes(catalogType)) return catalogType;
    if (catalogType.includes('주거환경개선')) return 'residential_improvement';
    if (catalogType.includes('도시정비') || catalogType.includes('도시환경') || catalogType === 'urban_env_residential') {
      if (catalogType.includes('비주거') || catalogType.includes('상업') || catalogType.includes('업무')) return 'urban_env_non_residential';
      return typeof request.plan.total_units === 'number' && request.plan.total_units >= 30 ? 'urban_env_residential' : '';
    }
    if (catalogType.includes('소규모') || catalogType.includes('가로주택') || catalogType.includes('자율주택')) return 'small_scale';
    if (catalogType.includes('재건축') && !catalogType.includes('재개발')) return 'reconstruction';
    if (catalogType.includes('재개발') && !catalogType.includes('재건축')) return 'redevelopment';
    if (catalogType.includes('비주거')) return 'non_residential';
    return '';
  })();
  const [draft, setDraft] = useState<DevelopmentDraft>(() => {
    if (savedDraft) return savedDraft.draft;
    // Prefer FAR for an unfilled plan; preserve an existing calculation method and values.
    const defaults = !base.scopeType && catalogScopeType ? { ...base, scopeType: catalogScopeType } : base;
    if (base.gfaMode !== 'direct' || base.area.assumed_total_gfa_m2) return defaults;
    return {
      ...defaults,
      gfaMode: 'far',
      farMode: 'ratio',
      far: sourceFar,
      area: { ...base.area },
      references: { ...base.references, regionalFar: regionalFar ? [regionalFar.evidence_id] : [] },
    };
  });
  const [initialDraft, setInitialDraft] = useState(() => {
    const initial = savedDraft?.initialDraft ?? draft;
    if (!savedDraft) return initial;
    const member = savedDraft.memberSuggestion;
    const site = savedDraft.automaticSiteArea;
    return {
      ...initial,
      ...(member && draft.member === String(member.value) ? { member: draft.member } : {}),
      ...(site && draft.area.legal_site_area_m2 === site.value ? {
        area: { ...initial.area, legal_site_area_m2: site.value },
        references: { ...initial.references, parcel: draft.references.parcel },
      } : {}),
    };
  });
  const memberTouched = useRef(savedDraft?.memberTouched ?? false);
  const [memberSuggestion, setMemberSuggestion] = useState<{ value: number; kind: 'existing' | 'planned'; evidence_id?: string } | undefined>(savedDraft?.memberSuggestion);
  useEffect(() => {
    if (locked || applying || base.member !== '' || draft.member !== '' ||
        memberTouched.current || !screening.permitted || !project?.catalog_id || project.identity_conflict) return;
    const controller = new AbortController();
    const query = new URLSearchParams({ session_id: liveSession.session_id, event_version: String(liveSession.event_version) });
    const schema = z.object({ member: z.object({
      value: z.number().int().nonnegative(), kind: z.enum(['existing', 'planned']), evidence_id: z.string().optional(),
    }).nullable() });
    void fetch('/api/review/member-preview?' + query, { signal: controller.signal })
      .then(async response => response.ok ? schema.parse(await response.json()).member : null)
      .then(member => {
        if (!member || controller.signal.aborted || memberTouched.current) return;
        memberTouched.current = true;
        setMemberSuggestion(member);
        setInitialDraft(prev => ({ ...prev, member: String(member.value) }));
        onAutomaticValue?.({ field: 'member', value: String(member.value), kind: member.kind,
          evidenceIds: member.evidence_id ? [member.evidence_id] : undefined });
        setDraft(prev => prev.member !== '' ? prev : { ...prev, member: String(member.value) });
      })
      .catch(() => { /* An unavailable suggestion leaves the field unknown. */ });
    return () => controller.abort();
  }, [locked, applying, base.member, draft.member, screening.permitted,
    project?.catalog_id, project?.identity_conflict, liveSession.session_id, liveSession.event_version]);
  const [projectAreas, setProjectAreas] = useState<{
    reference?: ParcelAreaReference; intersection?: ParcelAreaReference;
  }>({});
  const referenceSiteArea = projectAreas.reference?.area ?? savedDraft?.referenceSiteArea;
  const [automaticSiteArea, setAutomaticSiteArea] = useState<{ value: string; source: 'parcel' | 'reference' } | undefined>(savedDraft?.automaticSiteArea);
  const siteAreaTouched = useRef(savedDraft?.siteAreaTouched ?? false);
  const eligibleSelectedParcelArea = project?.identity_conflict ? undefined : selectedParcelArea;
  const spatialArea = projectAreas.intersection ?? eligibleSelectedParcelArea;
  useEffect(() => {
    if (locked || applying || siteAreaTouched.current || base.area.legal_site_area_m2.trim()) return;
    const current = draft.area.legal_site_area_m2.trim();
    if (current && current !== automaticSiteArea?.value) return;
    const area = spatialArea?.area ?? referenceSiteArea;
    const formatted = area == null ? '' : formatDecimalInput(area);
    const evidenceIds = spatialArea?.evidenceIds ?? projectAreas.reference?.evidenceIds ?? [];
    const source = spatialArea ? 'parcel' : 'reference';
    if (current === formatted && JSON.stringify(draft.references.parcel) === JSON.stringify(evidenceIds)) return;
    const withArea = (prev: DevelopmentDraft) => ({
      ...prev, area: { ...prev.area, legal_site_area_m2: formatted },
      references: { ...prev.references, parcel: evidenceIds },
    });
    setInitialDraft(withArea);
    setDraft(withArea);
    setAutomaticSiteArea(formatted ? { value: formatted, source } : undefined);
    if (formatted) onAutomaticValue?.({ field: 'legal_site_area_m2', value: formatted, kind: source, evidenceIds });
  }, [locked, applying, draft.area.legal_site_area_m2, draft.references.parcel,
    base.area.legal_site_area_m2, spatialArea, projectAreas.reference, referenceSiteArea, automaticSiteArea]);
  const [submitError, setSubmitError] = useState('');
  const [areaDetailOpen, setAreaDetailOpen] = useState(() => base.gfaMode === 'components');
  const [farInfoOpen, setFarInfoOpen] = useState(false);
  const [showEmptyRows, setShowEmptyRows] = useState(false);

  // An untouched, incomplete default FAR suggestion is not an area edit.
  // Keep its UI available while allowing independent household inputs to be applied.
  const automaticSiteMatches = automaticSiteArea !== undefined && draft.area.legal_site_area_m2 === automaticSiteArea.value;
  const deferredFar = base.gfaMode === 'direct' && !base.area.assumed_total_gfa_m2 &&
    initialDraft.gfaMode === 'far' && draft.gfaMode === 'far' && draft.farMode === initialDraft.farMode &&
    draft.far === initialDraft.far && (!draft.far || !(Number(draft.area.legal_site_area_m2) > 0)) &&
    ['legal_site_area_m2', 'above_grade_excluded_m2', 'below_grade_gfa_m2', 'other_residential_far_m2', 'commercial_far_m2', 'assumed_total_gfa_m2'].every(key => {
      const k = key as keyof DevelopmentDraft['area'];
      return draft.area[k] === initialDraft.area[k] ||
        (k === 'legal_site_area_m2' && automaticSiteMatches);
    }) && (
      JSON.stringify(draft.references.parcel) === JSON.stringify(initialDraft.references.parcel) ||
      (automaticSiteMatches && automaticSiteArea.source === 'parcel')
    );
  const effectiveDraft: DevelopmentDraft = deferredFar ? {
    ...draft, gfaMode: base.gfaMode, farMode: base.farMode, far: base.far,
    area: { ...draft.area,
      above_grade_excluded_m2: base.area.above_grade_excluded_m2, below_grade_gfa_m2: base.area.below_grade_gfa_m2 },
    references: { ...draft.references, regionalFar: base.references.regionalFar },
  } : draft;
  const applyDraft = withFarSubtotalAssumption(base, effectiveDraft);
  const subtotalAssumption = farSubtotalAssumption(applyDraft);
  const usesSubtotal = subtotalAssumption !== null && applyDraft.area.assumed_total_gfa_m2 === subtotalAssumption;
  const dirty = JSON.stringify(initialDraft) !== JSON.stringify(draft);
  const hasChangesToApply = JSON.stringify(base) !== JSON.stringify(applyDraft);
  useDraftSnapshot({ draft, initialDraft, memberTouched: memberTouched.current, siteAreaTouched: siteAreaTouched.current,
    memberSuggestion, referenceSiteArea, automaticSiteArea }, dirty, onDraftState);
  const provenance = resolveFieldProvenance(request, project);
  const preserveTotal = hasIndependentTotal(request, provenance.totalUnits.kind);
  useEffect(() => {
    onDirtyChange(dirty);
    return () => onDirtyChange(false);
  }, [dirty, onDirtyChange]);

  const validationError = useMemo(
    () => (hasChangesToApply ? validateDraft(base, applyDraft, request, preserveTotal) : null),
    [hasChangesToApply, base, applyDraft, request, preserveTotal],
  );
  const valid = validationError === null;

  const patch = (changes: Partial<DevelopmentDraft>) => {
    setSubmitError('');
    setDraft(prev => ({ ...prev, ...changes }));
  };

  const patchArea = (key: typeof areaFields[number][0], val: string) => {
    if (key === 'legal_site_area_m2') {
      siteAreaTouched.current = true;
    }
    setSubmitError('');
    setDraft(prev => ({
      ...prev,
      area: { ...prev.area, [key]: val },
      references: {
        ...prev.references,
        ...(key === 'legal_site_area_m2' ? { parcel: val === initialDraft.area[key] ? initialDraft.references.parcel : [] }
          : key === 'assumed_total_gfa_m2' ? { gfa: val === initialDraft.area[key] ? initialDraft.references.gfa : [] } : {}),
      },
    }));
  };

  const switchGfaMode = (nextMode: GfaCalculationMethod) => {
    setSubmitError('');
    setDraft(prev => {
      if (prev.gfaMode === nextMode) return prev;
      if (nextMode === 'far') {
        // Non-FAR modes must never carry a previously entered area into the ratio field.
        const retainedRatio = prev.farMode === 'area' ? '' : prev.far;
        const useSource = !retainedRatio && Boolean(sourceFar);
        return {
          ...prev,
          gfaMode: 'far',
          farMode: 'ratio',
          far: retainedRatio || sourceFar,
          area: {
            ...prev.area,
            above_grade_excluded_m2: '',
            below_grade_gfa_m2: '',
          },
          references: {
            ...prev.references,
            regionalFar: regionalFar && (useSource || (retainedRatio === regionalFar.value && prev.references.regionalFar.includes(regionalFar.evidence_id)))
              ? [regionalFar.evidence_id] : [],
          },
        };
      }
      return {
        ...prev,
        gfaMode: nextMode,
        farMode: 'components',
        // Retain a ratio for reuse, but discard an area (㎡) when leaving FAR mode.
        far: prev.farMode === 'area' ? '' : prev.far,
      };
    });
  };

  const committedQuantity = quantityForPlan(session);
  const parsedPlan = planDetailSchema.safeParse(request.plan).data;
  const rawProducts = parsedPlan?.products ?? [];
  const conflicts = extractFieldConflicts(project);
  const hasContractTotal = Boolean(request.p33_construction_total);

  // Authoritative committed summary values (never silently show unapplied edits as committed quantities)
  const committedValues = (committedQuantity?.values ?? {}) as Record<string, unknown>;
  const summaryTotalUnits = committedValues.total_units ?? parsedPlan?.total_units ?? null;
  const summaryGeneralSale = committedValues.general_sale_units ?? parsedPlan?.allocations?.general_sale ?? null;
  const summaryTotalGfa =
    committedValues.total_gfa_m2 ??
    (parsedPlan?.areas?.observed_total_gfa_m2 as string | null | undefined) ??
    (parsedPlan?.areas?.assumed_total_gfa_m2 as string | null | undefined) ??
    null;
  const summaryBasisArea =
    hasContractTotal
      ? null
      : committedValues.construction_basis_area_m2 ??
        (request.plan.construction_basis === 'total_gfa_m2' ? summaryTotalGfa : request.plan.construction_basis_area_m2 ?? null);

  // Live draft previews for detailed calculators (clearly labeled as preview / auto-calculated)
  const draftSiteArea = parseNonNegative(draft.area.legal_site_area_m2);
  const draftFootprint = draft.bcrMode === 'area' ? parseNonNegative(draft.bcr) : null;
  const draftBcrInput = draft.bcrMode === 'ratio' ? parseNonNegative(draft.bcr) : null;
  const derivedBcr =
    draftSiteArea && draftSiteArea > 0 && draftFootprint !== null
      ? (draftFootprint / draftSiteArea) * 100
      : null;
  const derivedFootprintFromBcr =
    draftSiteArea && draftSiteArea > 0 && draftBcrInput !== null && draftBcrInput <= 100
      ? (draftSiteArea * draftBcrInput) / 100
      : null;

  const productSupplyAggregate = useMemo(() => {
    if (draft.products.length === 0) return null;
    let total = 0;
    for (const row of draft.products) {
      const units = /^\d+$/.test(row.units.trim()) ? Number(row.units) : null;
      const baseRow =
        base.products.find(item => (row.sourceTypeId ? item.sourceTypeId === row.sourceTypeId : item.id === row.id)) ?? null;
      const rawRow = rawProducts.find(item => item.type_id === (row.sourceTypeId || row.id)) ?? null;
      const unedited =
        baseRow &&
        rawRow &&
        row.private_m2 === baseRow.private_m2 &&
        row.common_m2 === baseRow.common_m2;
      const supply = unedited && rawRow?.supply_m2 != null
        ? Number(rawRow.supply_m2)
        : (() => {
            const p = parseNonNegative(row.private_m2);
            const c = parseNonNegative(row.common_m2);
            return p !== null && c !== null ? p + c : null;
          })();
      if (units === null || supply === null || !Number.isFinite(supply)) return null;
      total += units * supply;
    }
    return total;
  }, [draft.products, base.products, rawProducts]);

  const draftOtherRes = parseNonNegative(draft.area.other_residential_far_m2);
  const draftCommercial = parseNonNegative(draft.area.commercial_far_m2);
  const draftExcluded = parseNonNegative(draft.area.above_grade_excluded_m2);
  const draftBelow = parseNonNegative(draft.area.below_grade_gfa_m2);

  const farPreviewCounted = useMemo(() => {
    if (draft.gfaMode === 'far') {
      const val = parseNonNegative(draft.far);
      if (val === null) return null;
      if (draft.farMode === 'area') return val;
      if (draftSiteArea && draftSiteArea > 0) return (draftSiteArea * val) / 100;
      return null;
    }
    if (draft.gfaMode === 'components') {
      if (productSupplyAggregate === null || draftOtherRes === null || draftCommercial === null) return null;
      return productSupplyAggregate + draftOtherRes + draftCommercial;
    }
    return committedValues.far_counted_gfa_m2 != null ? Number(committedValues.far_counted_gfa_m2) : null;
  }, [draft.gfaMode, draft.farMode, draft.far, draftSiteArea, productSupplyAggregate, draftOtherRes, draftCommercial, committedValues.far_counted_gfa_m2]);

  const previewTotalGfa = useMemo(() => {
    if (draft.gfaMode === 'direct') {
      return parseNonNegative(draft.area.assumed_total_gfa_m2);
    }
    if (usesSubtotal) return Number(subtotalAssumption);
    if (farPreviewCounted === null || draftExcluded === null || draftBelow === null) return null;
    return farPreviewCounted + draftExcluded + draftBelow;
  }, [draft.gfaMode, draft.area.assumed_total_gfa_m2, farPreviewCounted, draftExcluded, draftBelow, usesSubtotal, subtotalAssumption]);

  // Reference-only subtotal: missing areas remain unknown in the persisted plan.
  const partialGfa = draft.gfaMode === 'far' && previewTotalGfa === null && farPreviewCounted !== null &&
    (!draft.area.above_grade_excluded_m2.trim() || draftExcluded !== null) &&
    (!draft.area.below_grade_gfa_m2.trim() || draftBelow !== null)
    ? farPreviewCounted + (draftExcluded ?? 0) + (draftBelow ?? 0) : null;
  const partialCostRate = parseNonNegative(String(request.scenario.construction_rate_krw_m2 ?? ''));
  const partialCost = partialGfa !== null && partialCostRate !== null && partialCostRate > 0 && !hasContractTotal
    ? partialGfa * partialCostRate : null;

  // Undo availability: prefer server `can_undo` when present, fallback to baseline comparison
  const withoutVersions = (val: unknown) =>
    JSON.stringify(val, (key, item) => (key === 'version' || key === 'plan_version' ? undefined : item));
  const canUndo =
    typeof session.view.can_undo === 'boolean'
      ? session.view.can_undo
      : !!baseline && withoutVersions(baseline.request) !== withoutVersions(session.view.request);

  const generalSaleLiveCount = useMemo(() => {
    if (draft.products.length > 0) {
      if (!draft.products.every(r => /^\d+$/.test(r.units.trim()) && Number.isSafeInteger(Number(r.units)))) return null;
      const sum = draft.products.reduce((s, r) => s + Number(r.units), 0);
      return Number.isSafeInteger(sum) ? sum : null;
    }
    if (draft.productsMode === 'empty' && !draft.generalSale.trim()) return 0;
    return /^\d+$/.test(draft.generalSale.trim()) && Number.isSafeInteger(Number(draft.generalSale)) ? Number(draft.generalSale) : null;
  }, [draft.products, draft.generalSale, draft.productsMode]);
  const liveCount = (raw: string) => /^\d+$/.test(raw.trim()) && Number.isSafeInteger(Number(raw)) ? Number(raw) : null;
  const memberCount = liveCount(draft.member);
  const rentalCount = liveCount(draft.rental);
  const completeCount = generalSaleLiveCount !== null && memberCount !== null && rentalCount !== null
    ? generalSaleLiveCount + memberCount + rentalCount : null;
  const allocationEdited = draft.generalSale !== base.generalSale || draft.member !== base.member || draft.rental !== base.rental ||
    draft.productsMode !== base.productsMode || JSON.stringify(draft.products.map(row => [row.sourceTypeId || row.id, row.units])) !==
      JSON.stringify(base.products.map(row => [row.sourceTypeId || row.id, row.units]));
  const retainedTotal = allocationEdited && !preserveTotal ? null : summaryTotalUnits;
  const liveTotalUnits = completeCount !== null && Number.isSafeInteger(completeCount) ? completeCount : retainedTotal;
  const areaEdited = applyDraft.gfaMode !== base.gfaMode || applyDraft.farMode !== base.farMode ||
    applyDraft.far !== base.far || applyDraft.partition !== base.partition ||
    (Object.keys(base.area) as (keyof DevelopmentDraft['area'])[]).some(key =>
      key !== 'construction_basis_area_m2' && applyDraft.area[key] !== base.area[key]) ||
    (applyDraft.gfaMode === 'components' && JSON.stringify(applyDraft.products) !== JSON.stringify(base.products));
  const liveGfa = areaEdited ? previewTotalGfa : summaryTotalGfa;
  const basisEdited = areaEdited || draft.basis !== base.basis ||
    draft.area.construction_basis_area_m2 !== base.area.construction_basis_area_m2;
  const liveBasis = hasContractTotal ? null : basisEdited
    ? draft.basis === 'total_gfa_m2' ? liveGfa : draft.basis === 'explicit' ? parseNonNegative(draft.area.construction_basis_area_m2) : null
    : summaryBasisArea;
  const saleEdited = draft.generalSale !== base.generalSale || draft.productsMode !== base.productsMode ||
    JSON.stringify(draft.products.map(row => row.units)) !== JSON.stringify(base.products.map(row => row.units));
  const liveSale = saleEdited ? generalSaleLiveCount : summaryGeneralSale;
  const totalEdited = allocationEdited && liveTotalUnits !== summaryTotalUnits;
  const memberReference = memberSuggestion && draft.member === String(memberSuggestion.value) &&
    !base.member
    ? memberSuggestion.kind === 'existing' ? '기존 세대수 기준 추정' : '공개 계획 참고'
    : draft.member === base.member && draft.member !== '' && Array.isArray(request.plan.evidence_ids)
    ? request.plan.evidence_ids.some(id => id.startsWith('regional-existing-households:')) ? '기존 세대수 기준 추정'
      : request.plan.evidence_ids.some(id => id.startsWith('regional-planned-member:')) ? '공개 계획 참고' : undefined
    : undefined;

  // Preview only: do not publish draft quantities or change the baseline binding.
  const committedRows = appliedPlanQuantities(baseline, session, false);
  const previewValues: Record<string, string | number | null> = {};
  const preview = (key: string, value: unknown) => {
    previewValues[key] = typeof value === 'number' && Number.isFinite(value) ? formatDecimalInput(value) :
      typeof value === 'string' && /^\d+(?:\.\d+)?$/.test(value) ? value : null;
  };
  const deferredSite = deferredFar && draft.area.legal_site_area_m2 !== applyDraft.area.legal_site_area_m2;
  const siteEdited = applyDraft.area.legal_site_area_m2 !== base.area.legal_site_area_m2;
  const footprintEdited = siteEdited || applyDraft.bcrMode !== base.bcrMode || applyDraft.bcr !== base.bcr;
  const farEdited = siteEdited || areaEdited;
  if (siteEdited || deferredSite) preview('legal_site_area_m2', draftSiteArea);
  if (footprintEdited) {
    preview('building_footprint_m2', draft.bcrMode === 'ratio' ? (deferredSite ? null : derivedFootprintFromBcr) : draftFootprint);
    preview('bcr_percent', deferredSite ? null : draft.bcrMode === 'ratio' ? (derivedFootprintFromBcr !== null ? draftBcrInput : null) : derivedBcr);
  }
  if (farEdited) {
    preview('far_counted_gfa_m2', farPreviewCounted);
    preview('mathematical_far_percent', draftSiteArea && farPreviewCounted !== null ? farPreviewCounted / draftSiteArea * 100 : null);
    // The server owns residual/conservation calculations; do not reuse a stale residual.
    preview('unallocated_far_gfa_m2', null);
    preview('total_gfa_m2', previewTotalGfa);
  }
  for (const key of ['other_residential_far_m2', 'commercial_far_m2', 'above_grade_excluded_m2', 'below_grade_gfa_m2'] as const) {
    if (applyDraft.area[key] !== base.area[key] || applyDraft.gfaMode !== base.gfaMode) preview(key, parseNonNegative(applyDraft.area[key]));
  }
  if (allocationEdited) {
    preview('total_units', liveTotalUnits);
    preview('general_sale_units', liveSale);
    preview('member_units', memberCount);
    preview('rental_units', rentalCount);
  }
  if (!hasContractTotal && (basisEdited || farEdited)) preview('construction_basis_area_m2',
    liveBasis);
  const hasPreview = Object.keys(previewValues).length > 0;
  const quantities = committedRows.map(row => {
    if (!Object.prototype.hasOwnProperty.call(previewValues, row.key)) return row;
    const value = previewValues[row.key];
    return { ...row, b: value == null ? null : String(value), delta: null,
      incompatibleBasis: row.incompatibleBasis || (row.key === 'construction_basis_area_m2' && draft.basis !== base.basis) };
  });
  const mainRows = quantities
    .filter(row => (primaryQuantityKeys as readonly string[]).includes(row.key))
    .sort(
      (a, b) =>
        primaryQuantityKeys.indexOf(a.key as typeof primaryQuantityKeys[number]) -
        primaryQuantityKeys.indexOf(b.key as typeof primaryQuantityKeys[number]),
    );
  // 12/10 · 기준안·수정안 모두 값이 없는 행은 '아직 값이 없는 항목'으로 접는다.
  const isEmptyRow = (row: (typeof quantities)[number]) => row.a === null && row.b === null && !row.aNotApplicable && !row.bNotApplicable;
  const emptyRows = quantities.filter(isEmptyRow);
  const detailRows = quantities.filter(row => !(primaryQuantityKeys as readonly string[]).includes(row.key) && !isEmptyRow(row));
  const hasIncompatibleBasis = quantities.some(row => row.incompatibleBasis);

  const formatCell = (key: string, value: string | null, notApplicable = false) => {
    if (key === 'construction_basis_area_m2' && notApplicable) {
      return <span className="cv-spatial-missing">해당 없음</span>;
    }
    if (value === null) return <span className="cv-spatial-missing">미확인</span>;
    return INTEGER_KEYS.has(key) ? formatCountDisplay(value) : formatAreaDisplay(value, 2);
  };

  const renderCompareRow = (row: (typeof quantities)[number]) => {
    const changed = row.delta !== null && row.delta !== '0';
    const bothNotApplicable = row.aNotApplicable && row.bNotApplicable;
    let deltaNode: ReactNode;
    if (bothNotApplicable) {
      deltaNode = <span className="cv-spatial-missing">—</span>;
    } else if (row.incompatibleBasis) {
      deltaNode = <span className="cv-spatial-missing">기준 상이</span>;
    } else if (Object.prototype.hasOwnProperty.call(previewValues, row.key)) {
      deltaNode = <span className="cv-spatial-missing">{deferredSite && row.key === 'legal_site_area_m2' ? '참고 가정' : '변경값'}</span>;
    } else if (row.delta === null) {
      deltaNode = <span className="cv-spatial-missing">미산정</span>;
    } else if (row.delta === '0') {
      deltaNode = <span className="cv-spatial-missing" title="변경 없음">—</span>;
    } else {
      const formatted = INTEGER_KEYS.has(row.key)
        ? (row.delta.startsWith('+') ? '+' : row.delta.startsWith('−') ? '−' : '') + formatCountDisplay(row.delta.replace(/^[+−]/, ''))
        : (row.delta.startsWith('+') ? '+' : row.delta.startsWith('−') ? '−' : '') + formatAreaDisplay(row.delta.replace(/^[+−]/, ''), 2);
      deltaNode = formatted;
    }

    return (
      <tr key={row.key}>
        <th scope="row">{row.label}</th>
        <td>{formatCell(row.key, row.a, row.aNotApplicable)}</td>
        <td className={changed || row.incompatibleBasis ? 'cv-spatial-changed' : undefined}>
          {formatCell(row.key, row.b, row.bNotApplicable)}
        </td>
        <td className={changed ? 'cv-spatial-changed' : undefined}>{deltaNode}</td>
      </tr>
    );
  };

  async function handleApply() {
    if (locked || applying || !hasChangesToApply || !valid) return;
    try {
      setSubmitError('');
      const next = developmentRequest(request, base, applyDraft, preserveTotal);
      if (memberSuggestion?.evidence_id && applyDraft.member === String(memberSuggestion.value)) {
        const evidence = next.plan.evidence_ids as string[];
        if (!evidence.includes(memberSuggestion.evidence_id)) {
          next.plan.evidence_ids = [...evidence, memberSuggestion.evidence_id];
        }
      }
      await onApplyRequest(next);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : '입력을 확인하세요.');
    }
  }

  function handleNavigateFinance() {
    // Same-review navigation keeps the mounted editor and its unapplied draft.
    onNavigateFinance();
  }

  const primaryInputsDisabled = locked || applying;
  function jumpTo(focusId: string | null, sectionId: string) {
    requestAnimationFrame(() => {
      const section = document.getElementById(sectionId);
      section?.scrollIntoView({ block: 'start', behavior: 'smooth' });
      const target = focusId ? document.getElementById(focusId) : section?.querySelector<HTMLElement>('input:not([disabled]), select:not([disabled])');
      target?.focus({ preventScroll: true });
    });
  }

  return (
    <div className="cv-spatial-redesign">
      {/* 2. 12/10 · 계산에 필요한 값: 채움 상태를 먼저 보이고, 누르면 그 입력칸으로 간다 */}
      {(() => {
        const inputAction = (label: string, filled: boolean, onClick: () => void) => filled
          ? <button type="button" className="secondary" title="수정" aria-label={`${label} 수정`} onClick={onClick}
              style={{ width: 32, minWidth: 32, padding: 0, border: 0, background: 'transparent', boxShadow: 'none', color: 'var(--accent)', display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="m16 3 5 5M4 20l4.5-1 12-12a2.1 2.1 0 0 0-3-3l-12 12L4 20Z" />
              </svg>
            </button>
          : <button type="button" className="secondary" title="입력" aria-label={`${label} 입력`} onClick={onClick}
              style={{ width: 32, minWidth: 32, padding: 0, border: 0, background: 'transparent', boxShadow: 'none', color: 'var(--accent)', display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                <path d="M12 5v14M5 12h14" />
              </svg>
            </button>;
        const gfaPartial = liveGfa == null && partialGfa !== null;
        const basisPartial = !hasContractTotal && liveBasis == null && draft.basis === 'total_gfa_m2' && gfaPartial;
        const items: { key: string; label: string; filled: boolean; partial?: boolean; value: ReactNode; action?: ReactNode }[] = [
          { key: 'gfa', label: '총연면적', filled: liveGfa != null, partial: gfaPartial,
            value: liveGfa != null ? <>{formatAreaDisplay(String(liveGfa), 2)}㎡{!areaEdited && !usesSubtotal && provenance.totalGfa.kind !== 'unknown' && ` · ${provenance.totalGfa.label}`}</> : gfaPartial ? `${formatAreaDisplay(String(partialGfa), 2)}㎡ · 부분 산정` : '비어 있음',
            action: inputAction('총연면적', liveGfa != null, () => jumpTo(`${titleId}-total-gfa`, `${titleId}-edit`)) },
          { key: 'sale', label: '일반분양 세대수', filled: liveSale != null,
            value: liveSale != null ? <>{formatCountDisplay(liveSale as number)}세대{!saleEdited && provenance.generalSale.kind !== 'unknown' && ` · ${provenance.generalSale.label}`}</> : '비어 있음',
            action: inputAction('일반분양 세대수', liveSale != null, () => jumpTo(null, housingId)) },
          { key: 'basis', label: '공사비 기준면적', filled: hasContractTotal || liveBasis != null, partial: basisPartial,
            value: hasContractTotal ? `해당 없음${provenance.constructionBasis.kind !== 'unknown' ? ` · ${provenance.constructionBasis.label}` : ''}` : liveBasis != null ? <>{formatAreaDisplay(String(liveBasis), 2)}㎡{!basisEdited && !(usesSubtotal && draft.basis === 'total_gfa_m2') && provenance.constructionBasis.kind !== 'unknown' && ` · ${provenance.constructionBasis.label}`}</> : basisPartial ? '부분 산정 · 전체 기준면적 미확정' : draft.basis === 'total_gfa_m2' ? '총연면적 입력 후 자동' : '기준면적 지정 필요',
            action: hasContractTotal || liveBasis != null || basisPartial || draft.basis !== 'total_gfa_m2'
              ? inputAction('공사비 기준면적', hasContractTotal || liveBasis != null, () => { jumpTo(null, `${titleId}-basis`); })
              : <span className="cv-spatial-needs-auto">산정 대기</span> },
          { key: 'units', label: '전체 세대수', filled: liveTotalUnits != null,
            value: liveTotalUnits != null ? <>{formatCountDisplay(liveTotalUnits as number)}세대{!totalEdited && provenance.totalUnits.kind !== 'unknown' && ` · ${provenance.totalUnits.label}`}</> : '비어 있음',
            action: inputAction('전체 세대수', liveTotalUnits != null, () => jumpTo(null, housingId)) },
        ];
        const filled = items.filter(item => item.filled).length;
        const partial = items.filter(item => !item.filled && item.partial).length;
        return <section className="cv-surface cv-spatial-needs" aria-labelledby={`${titleId}-needs`}>
          <div className="cv-spatial-needs-head"><h2 id={`${titleId}-needs`} className="cv-h2">계산에 필요한 값</h2><span>완료 {filled} · 부분 산정 {partial} · 미입력 {items.length - filled - partial}</span></div>
          <ul>{items.map(item => <li key={item.key} className={item.filled ? 'is-filled' : item.partial ? 'is-partial' : undefined}>
            <span className="cv-spatial-needs-mark" aria-hidden="true">{item.filled ? '✓' : item.partial ? '◐' : ''}</span>
            <span className="cv-spatial-needs-text"><strong>{item.label}</strong><span>{item.filled ? '' : <span className="peak-sr-only">{item.partial ? '부분 산정 · ' : '입력 필요 · '}</span>}{item.value}</span></span>
            {item.action}
          </li>)}</ul>
        </section>;
      })()}

      {/* 3. Main two-column workspace (45% / 55%) */}
      <div className="cv-spatial-grid">
        {/* Left column: Development editing */}
        <section className="cv-surface cv-spatial-card cv-spatial-edit" aria-labelledby={`${titleId}-edit`}>
          <div className="cv-spatial-card-head">
            <h2 id={`${titleId}-edit`} className="cv-h2">수정안 편집</h2>
            <p className="cv-tech">확보된 개발계획을 기준으로 필요한 물량만 수정합니다.</p>
          </div>

          {project?.catalog_id && !project.identity_conflict && <div hidden>
            <ProjectSpatialFacts key={project.catalog_id} catalogId={project.catalog_id} hasMarker={false} onAreas={setProjectAreas} />
          </div>}
          {recovery}
          {financeDraftDirty && (
            <p className="cv-note-sand" role="status">
              다른 영역의 미적용 입력은 보존됩니다. 물량을 적용한 뒤에는 변경된 물량 기준으로 사업수지를 다시 산정하세요.
            </p>
          )}

          <div className="cv-spatial-primary-field">
            <label className="cv-label">
              <span>사업 대지면적 가정 (㎡)</span>
              <span className="cv-input">
                <input
                  type="text"
                  inputMode="decimal"
                  value={draft.area.legal_site_area_m2}
                  disabled={primaryInputsDisabled}
                  placeholder="미확인"
                  onChange={e => patchArea('legal_site_area_m2', e.target.value)}
                />
              </span>
            </label>
            {automaticSiteMatches && automaticSiteArea.source === 'parcel' && (
              <p className="cv-tech">{draft.references.parcel.some(id => id.startsWith('parcel-intersection|')) ? '참고 경계 내 교차 필지 면적' : '선택 필지 합계 면적'}을 초기 검토 가정으로 사용합니다. 사업지 공식 경계와 별도입니다.</p>
            )}
            {automaticSiteMatches && automaticSiteArea.source === 'reference' && (
              <p className="cv-tech">참고 구역 면적을 초기 가정으로 사용합니다. 공식 사업 경계와 별도입니다.</p>
            )}
            {!automaticSiteMatches && draft.references.parcel.length > 0 && (
              <p className="cv-tech">{draft.references.parcel.some(id => id.startsWith('reference-boundary-area|')) ? '참고 구역' : draft.references.parcel.some(id => id.startsWith('parcel-intersection|')) ? '참고 경계 내 교차 필지' : '선택 필지 합계'} 면적 가정 적용 중</p>
            )}
            {eligibleSelectedParcelArea !== undefined && (
              <button
                type="button"
                className="cv-link-button cv-spatial-helper-link"
                disabled={primaryInputsDisabled}
                onClick={() => {
                  siteAreaTouched.current = true;
                  setAutomaticSiteArea(undefined);
                  setSubmitError('');
                  setDraft(prev => ({
                    ...prev,
                    area: { ...prev.area, legal_site_area_m2: formatDecimalInput(eligibleSelectedParcelArea.area) },
                    references: { ...prev.references, parcel: eligibleSelectedParcelArea.evidenceIds },
                  }));
                }}
              >
                선택 필지 합계 {eligibleSelectedParcelArea.area.toLocaleString('ko-KR')} ㎡ 적용
              </button>
            )}
          </div>

          {draft.gfaMode !== 'far' && (
            <div className="cv-spatial-primary-field">
              <label htmlFor={`${titleId}-total-gfa`} className="cv-label">
                <span>총연면적 (㎡)</span>
                {draft.gfaMode === 'direct' ? (
                  <span className="cv-input cv-spatial-input-with-tag">
                    <input
                      id={`${titleId}-total-gfa`}
                      type="text"
                      inputMode="decimal"
                      value={draft.area.assumed_total_gfa_m2}
                      disabled={primaryInputsDisabled}
                      placeholder="미확인"
                      onChange={e => patchArea('assumed_total_gfa_m2', e.target.value)}
                    />
                    {provenance.totalGfa.kind === 'official' &&
                    draft.area.assumed_total_gfa_m2 === base.area.assumed_total_gfa_m2 &&
                    onOpenEvidence ? (
                      <button
                        type="button"
                        className="cv-spatial-inline-prov"
                        onClick={onOpenEvidence}
                      >
                        인가 문서 ↗
                      </button>
                    ) : (
                      <span className="cv-spatial-inline-tag">
                        {dirty && draft.area.assumed_total_gfa_m2 !== base.area.assumed_total_gfa_m2
                          ? '수정 중'
                          : provenance.totalGfa.shortLabel ?? '㎡'}
                      </span>
                    )}
                  </span>
                ) : (
                  <div className="cv-spatial-derived-box">
                    <strong className="cv-num">
                      {previewTotalGfa !== null ? `${formatAreaDisplay(previewTotalGfa, 2)} ㎡` : '미산정'}
                    </strong>
                    <span className="cv-spatial-inline-tag">
                      구성 면적 합계
                    </span>
                  </div>
                )}
              </label>

              {conflicts.observed_total_gfa_m2 && draft.gfaMode === 'direct' && (
                <div className="cv-spatial-conflict-picker" role="group" aria-label="총연면적 상충 출처 선택">
                  <span className="cv-tech">동일 기준일의 상충 문서가 있습니다. 적용할 수치를 선택하세요:</span>
                  <div className="cv-spatial-conflict-options">
                    {conflicts.observed_total_gfa_m2.map(opt => (
                      <button
                        key={opt.value}
                        type="button"
                        className="cv-link-button"
                        disabled={primaryInputsDisabled}
                        onClick={() => patchArea('assumed_total_gfa_m2', opt.value)}
                      >
                        {opt.documentName} · {formatAreaDisplay(opt.value, 2)} ㎡
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <button type="button" className="cv-link-button" disabled={primaryInputsDisabled}
                onClick={() => switchGfaMode('far')}>용적률 기반으로 산정</button>
            </div>
          )}

          {draft.gfaMode === 'far' && (
            <div className="cv-spatial-sub-panel cv-stack">
              <div className="cv-spatial-method-block">
                <span className="cv-spatial-field-label">용적률 산정 연면적</span>
                <div className="cv-spatial-segmented" role="group" aria-label="용적률 산정 연면적 방식">
                  {([['ratio', '용적률로 산정'], ['area', '면적 직접 입력']] as const).map(([mode, label]) => (
                    <button key={mode} type="button" aria-pressed={draft.farMode === mode}
                      disabled={primaryInputsDisabled}
                      onClick={() => {
                        if (draft.farMode === mode) return;
                        patch({
                          farMode: mode,
                          far: mode === 'ratio' ? sourceFar : '',
                          references: { ...draft.references, regionalFar: mode === 'ratio' && regionalFar ? [regionalFar.evidence_id] : [] },
                        });
                      }}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              {sourceFar && (draft.farMode !== 'ratio' || draft.far !== sourceFar) && (
                <button
                  type="button"
                  className="cv-link-button cv-spatial-helper-link"
                  disabled={primaryInputsDisabled}
                  onClick={() =>
                    patch({
                      farMode: 'ratio',
                      far: sourceFar,
                      references: { ...draft.references, regionalFar: regionalFar ? [regionalFar.evidence_id] : [] },
                    })
                  }
                >
                  {sourceFarLabel} {sourceFar}% 사용
                </button>
              )}

              <label className="cv-label">
                <span>{draft.farMode === 'area' ? '용적률 산정 연면적 (㎡)' : '신축 계획 용적률 가정 (%)'}</span>
                <span className="cv-input">
                  <input
                    type="text"
                    inputMode="decimal"
                    value={draft.far}
                    disabled={primaryInputsDisabled}
                    placeholder={draft.farMode === 'area' ? '연면적 입력' : '예: 250'}
                    onChange={e =>
                      patch({
                        far: e.target.value,
                        references: { ...draft.references, regionalFar: [] },
                      })
                    }
                  />
                  <span aria-hidden="true">{draft.farMode === 'area' ? '㎡' : '%'}</span>
                </span>
              </label>

              {draft.farMode === 'ratio' && sourceFar && draft.far === sourceFar && (
                <p className="cv-tech">
                  {sourceFarLabel} {sourceFar}%{publishedPlanFar && !regionalFar && <> · {publishedPlanFar.referenceDateText}</>} · 입력값은 수정안 가정
                  {publishedPlanFar && !regionalFar && publishedPlanFar.laterChangeNote && <> · {publishedPlanFar.laterChangeNote}</>}
                </p>
              )}
              <div className="cv-spatial-preview-box">
                <div>
                  <span className="cv-tech">용적률 산정 연면적</span>
                  <strong className="cv-num">
                    {farPreviewCounted !== null ? `${formatAreaDisplay(farPreviewCounted, 2)} ㎡` : '미산정'}
                  </strong>
                </div>
                <div>
                  <span className="cv-tech">{usesSubtotal ? '총연면적' : '총연면적 (제외·지하 포함)'}</span>
                  <strong className="cv-num">
                    {previewTotalGfa !== null ? `${formatAreaDisplay(previewTotalGfa, 2)} ㎡` : '미산정'}
                  </strong>
                </div>
              </div>
              {partialGfa !== null && (
                <div className="cv-spatial-preview-box">
                  <div>
                    <span className="cv-tech">확인된 입력 면적 합계 · 부분 산정</span>
                    <strong className="cv-num">{formatAreaDisplay(partialGfa, 2)} ㎡</strong>
                  </div>
                  {partialCost !== null && <div>
                    <span className="cv-tech">참고 부분 공사비</span>
                    <strong className="cv-num">{(partialCost / 100000000).toLocaleString('ko-KR', { maximumFractionDigits: 2 })} 억원</strong>
                  </div>}
                </div>
              )}
              {usesSubtotal ? (
                <p className="cv-tech">입력된 면적 합계를 총연면적 가정으로 적용합니다. 미확인 면적이 제외되어 공사비가 과소 산정될 수 있습니다.</p>
              ) : previewTotalGfa === null && (
                <p className="cv-tech">미입력 면적은 미확인으로 유지합니다.</p>
              )}
              <span className="cv-spatial-field-label">총연면적 상세 산정</span>
              <div className="cv-spatial-two-inputs">
                <label className="cv-label">
                  <span>지상 용적률 제외 면적 (㎡)</span>
                  <span className="cv-input">
                    <input
                      type="text"
                      inputMode="decimal"
                      value={draft.area.above_grade_excluded_m2}
                      disabled={primaryInputsDisabled}
                      placeholder="미확인"
                      onChange={e => patchArea('above_grade_excluded_m2', e.target.value)}
                    />
                  </span>
                </label>
                <label className="cv-label">
                  <span>지하 연면적 (㎡)</span>
                  <span className="cv-input">
                    <input
                      type="text"
                      inputMode="decimal"
                      value={draft.area.below_grade_gfa_m2}
                      disabled={primaryInputsDisabled}
                      placeholder="미확인"
                      onChange={e => patchArea('below_grade_gfa_m2', e.target.value)}
                    />
                  </span>
                </label>
              </div>
            </div>
          )}

                {draft.gfaMode === 'direct' && (
                  <div className="cv-spatial-sub-panel">
                    <button
                      type="button"
                      className="cv-spatial-collapse-btn cv-spatial-collapse-sub"
                      aria-expanded={farInfoOpen}
                      onClick={() => setFarInfoOpen(v => !v)}
                    >
                      <span className="cv-spatial-chevron" aria-hidden="true">{farInfoOpen ? '▾' : '▸'}</span>
                      <span>용적률 및 구성 면적 정보</span>
                    </button>
                    {farInfoOpen && (
                      <div className="cv-spatial-info-grid">
                        <div>
                          <span className="cv-tech">용적률 산정 연면적</span>
                          <strong className="cv-num">
                            {committedValues.far_counted_gfa_m2 != null
                              ? `${formatAreaDisplay(String(committedValues.far_counted_gfa_m2), 2)} ㎡`
                              : '미확인'}
                          </strong>
                        </div>
                        <div>
                          <span className="cv-tech">용적률</span>
                          <strong className="cv-num">
                            {committedValues.mathematical_far_percent != null
                              ? `${formatAreaDisplay(String(committedValues.mathematical_far_percent), 2)}%`
                              : '미확인'}
                          </strong>
                        </div>
                      </div>
                    )}
                  </div>
                )}

          <div className="cv-spatial-collapsible">
            <h3 className="cv-spatial-field-label">건축면적·건폐율</h3>
            <div className="cv-spatial-detail-body">
              <div className="cv-spatial-segmented" role="group" aria-label="건축면적 산정 방식">
                {([['ratio', '건폐율로 산정'], ['area', '건축면적 입력']] as const).map(([mode, label]) => (
                  <button key={mode} type="button" aria-pressed={draft.bcrMode === mode}
                    disabled={primaryInputsDisabled} onClick={() => {
                      if (draft.bcrMode === mode) return;
                      patch({ bcrMode: mode, bcr: '', references: { ...draft.references, footprint: [] } });
                    }}>{label}</button>
                ))}
              </div>
                <div>
                  {draft.bcrMode === 'area' ? (
                    <label className="cv-label">
                      <span>건축면적 (㎡)</span>
                      <span className="cv-input">
                        <input
                          type="text"
                          inputMode="decimal"
                          value={draft.bcr}
                          disabled={primaryInputsDisabled}
                          placeholder="미확인"
                          onChange={e =>
                            patch({
                              bcr: e.target.value,
                              references: { ...draft.references, footprint: [] },
                            })
                          }
                        />
                      </span>
                    </label>
                  ) : (
                    <label className="cv-label">
                      <span>건폐율 가정 (%)</span>
                      <span className="cv-input">
                        <input
                          type="text"
                          inputMode="decimal"
                          value={draft.bcr}
                          disabled={primaryInputsDisabled}
                          placeholder="예: 20.5"
                          onChange={e =>
                            patch({
                              bcr: e.target.value,
                              references: { ...draft.references, footprint: [] },
                            })
                          }
                        />
                        <span aria-hidden="true">%</span>
                      </span>
                    </label>
                  )}
                </div>

                <div className="cv-spatial-bcr-row">
                  <div className="cv-spatial-bcr-value">
                    <span className="cv-tech">{draft.bcrMode === 'area' ? '건폐율' : '산정 건축면적'}</span>
                    <strong className="cv-num">
                      {draft.bcrMode === 'area'
                        ? derivedBcr !== null
                          ? `${derivedBcr.toFixed(2)}%`
                          : '미확인'
                        : derivedFootprintFromBcr !== null
                          ? `${formatAreaDisplay(derivedFootprintFromBcr, 2)} ㎡`
                          : '미산정'}
                    </strong>
                  </div>
                  <span className="cv-tech">자동 산정</span>
                </div>

            </div>
          </div>

          <div className="cv-spatial-collapsible">
            <button type="button" className="cv-spatial-collapse-btn"
              aria-expanded={areaDetailOpen}
              onClick={() => {
                if (!areaDetailOpen && !primaryInputsDisabled &&
                    draft.gfaMode !== 'components' && farPreviewCounted === null && previewTotalGfa === null &&
                    summaryTotalGfa == null && committedValues.far_counted_gfa_m2 == null && !draft.far.trim() &&
                    !draft.area.assumed_total_gfa_m2.trim()) {
                  switchGfaMode('components');
                }
                setAreaDetailOpen(v => !v);
              }}>
              <span className="cv-spatial-chevron" aria-hidden="true">{areaDetailOpen ? '▾' : '▸'}</span>
              <span>용도별 면적 상세 산정</span>
            </button>
            {areaDetailOpen && (
              <div className="cv-spatial-detail-body">
                <div className="cv-spatial-method-block">
                  {draft.gfaMode !== 'components' && (
                    <button type="button" className="cv-link-button" disabled={primaryInputsDisabled}
                      onClick={() => switchGfaMode('components')}>구성 면적 합계 방식으로 변경</button>
                  )}
                  <p className="cv-tech">용도별 면적과 지하 연면적이 확인된 경우 사용합니다.</p>
                </div>

                {draft.gfaMode === 'components' && (
                  <div className="cv-spatial-sub-panel cv-spatial-components-panel">
                    <div className="cv-spatial-components-grid">
                      <div className="cv-spatial-components-inputs">
                        <div className="cv-spatial-comp-row">
                          <span>일반분양 공급면적 합계</span>
                          <span className="cv-input cv-spatial-readonly-input">
                            <input
                              type="text"
                              readOnly
                              value={
                                productSupplyAggregate !== null
                                  ? formatDecimalInput(productSupplyAggregate)
                                  : '자동 산정'
                              }
                            />
                            <span aria-hidden="true">㎡</span>
                          </span>
                        </div>
                        {(
                          [
                            ['other_residential_far_m2', '기타 주거 용적률 산정 면적'],
                            ['commercial_far_m2', '상가 용적률 산정 면적'],
                            ['above_grade_excluded_m2', '지상 용적률 제외 면적'],
                            ['below_grade_gfa_m2', '지하 연면적'],
                          ] as const
                        ).map(([key, label]) => (
                          <label key={key} className="cv-spatial-comp-row">
                            <span>{label}</span>
                            <span className="cv-input">
                              <input
                                type="text"
                                inputMode="decimal"
                                value={draft.area[key]}
                                disabled={primaryInputsDisabled}
                                placeholder="미확인"
                                onChange={e => patchArea(key, e.target.value)}
                              />
                              <span aria-hidden="true">㎡</span>
                            </span>
                          </label>
                        ))}
                      </div>
                      <div className="cv-spatial-components-preview">
                        <div>
                          <span className="cv-tech">용적률 산정 연면적</span>
                          <strong className="cv-num">
                            {farPreviewCounted !== null ? `${formatAreaDisplay(farPreviewCounted, 2)} ㎡` : '미산정'}
                          </strong>
                        </div>
                        <hr />
                        <div>
                          <span className="cv-tech">총연면적</span>
                          <strong className="cv-num">
                            {previewTotalGfa !== null ? `${formatAreaDisplay(previewTotalGfa, 2)} ㎡` : '미산정'}
                          </strong>
                        </div>
                        <span className="cv-tech">구성 면적 입력 후 자동 산정</span>
                      </div>
                    </div>
                    <p className="cv-tech">구성 면적이 확인되지 않은 경우 0으로 처리하지 않습니다.</p>
                  </div>
                )}

              </div>
            )}
          </div>

          <div className="cv-spatial-collapsible" id={`${titleId}-basis`}>
            <h3 className="cv-spatial-field-label">공사비 기준면적</h3>
              <div className="cv-spatial-detail-body">
                {hasContractTotal ? (
                  <p className="cv-tech">
                    도급 총액이 직접 적용되어 있어 별도 공사비 기준면적 입력이 필요하지 않습니다.
                  </p>
                ) : (
                  <>
                    <label className="cv-label">
                      <span className="peak-sr-only">공사비 기준면적 방식</span>
                      <select
                        className="cv-spatial-select"
                        value={draft.basis}
                        disabled={primaryInputsDisabled}
                        onChange={e => patch({ basis: e.target.value })}
                      >
                        <option value="total_gfa_m2">총연면적 사용</option>
                        <option value="explicit">별도 면적 지정</option>
                        <option value="">미지정</option>
                      </select>
                    </label>
                    {draft.basis === 'total_gfa_m2' && (
                      <p className="cv-tech">
                        {previewTotalGfa !== null
                          ? `${formatAreaDisplay(previewTotalGfa, 4)} ㎡ · 적용 단가 기준과 호환되는 경우`
                          : '총연면적 확인 후 자동 적용됩니다.'}
                      </p>
                    )}
                    {draft.basis === 'explicit' && (
                      <label className="cv-label">
                        <span>별도 공사비 기준면적 (㎡)</span>
                        <span className="cv-input">
                          <input
                            type="text"
                            inputMode="decimal"
                            value={draft.area.construction_basis_area_m2}
                            disabled={primaryInputsDisabled}
                            placeholder="면적 입력"
                            onChange={e => patchArea('construction_basis_area_m2', e.target.value)}
                          />
                          <span aria-hidden="true">㎡</span>
                        </span>
                      </label>
                    )}
                  </>
                )}
              </div>
          </div>

        </section>

        {/* Right column: Quantity comparison */}
        <section className="cv-surface cv-spatial-card cv-spatial-comparison" aria-labelledby={`${titleId}-result`}>
          <div className="cv-spatial-compare-head">
            <h2 id={`${titleId}-result`} className="cv-h2">물량 비교</h2>
          </div>

          <div className="cv-spatial-table-wrap">
            <table className="cv-table cv-spatial-table">
              <thead>
                <tr>
                  <th scope="col">항목</th>
                  <th scope="col">기준안</th>
                  <th scope="col">수정안</th>
                  <th scope="col">증감</th>
                </tr>
              </thead>
              <tbody>
                {mainRows.filter(row => !isEmptyRow(row)).map(renderCompareRow)}
                {detailRows.map(renderCompareRow)}
              </tbody>
              <tbody id={`${titleId}-empty`} hidden={!showEmptyRows} className="cv-spatial-empty-rows">
                {emptyRows.map(renderCompareRow)}
              </tbody>
            </table>
          </div>

          {hasIncompatibleBasis && (
            <p className="cv-tech">
              기준안과 수정안의 공사비 기준면적 방식이 달라 기준면적 증감은 비교하지 않습니다.
            </p>
          )}

          {emptyRows.length > 0 && <button
            type="button"
            className="cv-spatial-collapse-btn cv-spatial-compare-toggle"
            aria-expanded={showEmptyRows}
            aria-controls={`${titleId}-empty`}
            onClick={() => setShowEmptyRows(v => !v)}
          >
            <span className="cv-spatial-chevron" aria-hidden="true">{showEmptyRows ? '▾' : '▸'}</span>
            <span>아직 값이 없는 항목 {emptyRows.length}개</span>
          </button>}

          {hasPreview && deferredSite && (
            <p className="cv-spatial-compare-status" role="status">
              
              {deferredSite && <span> 참고 대지면적은 용적률 입력 전까지 적용되지 않습니다.</span>}
            </p>
          )}
          {!dirty && (!baseline?.quantity || !committedQuantity) && (
            <p className="cv-tech" role="status">기준안 또는 수정안의 물량 결과를 확인할 수 없어 증감을 산정하지 못했습니다.</p>
          )}
        </section>
      </div>

      {/* 4. Full-width Housing-Type Table */}
      <HousingTypesTable
        id={housingId}
        products={draft.products}
        productsMode={draft.productsMode}
        baseProducts={base.products}
        rawProducts={rawProducts}
        expectedMix={JSON.stringify(draft.products) === JSON.stringify(base.products) &&
          parsedPlan?.evidence_ids?.some(id => id.startsWith('housing-mix|expected|'))}
        aggregateGeneralSale={draft.generalSale}
        observedTotalUnits={retainedTotal != null && Number.isSafeInteger(Number(retainedTotal)) && Number(retainedTotal) >= 0 ? Number(retainedTotal) : null}
        memberReference={memberReference}
        observedTotalProvenance={provenance.totalUnits.label}
        member={draft.member}
        rental={draft.rental}
        locked={primaryInputsDisabled}
        priceReferenceByType={
          (Array.isArray(request.scenario?.price_rows) && request.scenario.price_rows.length > 0)
            || salePriceReferences(request).length > 0
            ? Object.fromEntries(
                draft.products
                  .map(row => row.sourceTypeId || row.id.trim())
                  .filter(Boolean)
                  .map(typeId => [typeId, salePriceTypeReference(request, typeId)]),
              )
            : undefined
        }
        onProductsChange={nextProducts => {
          setSubmitError('');
          setDraft(prev => {
            if (nextProducts.length > 0) {
              return { ...prev, products: nextProducts, productsMode: 'list' };
            }
            if (prev.products.length > 0) {
              const prevSum = prev.products.every(r => /^\d+$/.test(r.units.trim()))
                ? prev.products.reduce((s, r) => s + Number(r.units), 0)
                : null;
              const retainedAggregate =
                prevSum !== null
                  ? String(prevSum)
                  : parsedPlan?.allocations?.general_sale != null
                    ? String(parsedPlan.allocations.general_sale)
                    : prev.generalSale;
              return {
                ...prev,
                products: [],
                productsMode: retainedAggregate === '0' ? 'empty' : 'null',
                generalSale: retainedAggregate,
              };
            }
            return { ...prev, products: [] };
          });
        }}
        onGeneralSaleChange={generalSale =>
          patch({
            generalSale,
            productsMode: generalSale.trim() === '0' ? 'empty' : 'null',
          })
        }
        onConfirmZeroGeneralSale={() =>
          patch({
            products: [],
            productsMode: 'empty',
            generalSale: '0',
          })
        }
        onMemberChange={member => { memberTouched.current = true; patch({ member }); }}
        onRentalChange={rental => patch({ rental })}
      />

      {/* 5. Project conditions */}
      <section id={conditionsId} className="cv-surface cv-spatial-card" aria-labelledby={`${conditionsId}-heading`}>
        <h2 id={`${conditionsId}-heading`} className="cv-h2">사업 조건</h2>
        <div id={`${conditionsId}-body`} className="cv-spatial-conditions-grid">
          <label className="cv-label">
            <span>사업 유형</span>
            <select
              className="cv-spatial-select"
              value={draft.scopeType}
              disabled={primaryInputsDisabled}
              onChange={e => patch({ scopeType: e.target.value })}
            >
              <option value="">미지정</option>
              <option value="redevelopment">재개발</option>
              <option value="reconstruction">재건축</option>
              <option value="small_scale">소규모정비·가로주택</option>
              <option value="urban_env_residential">도시정비형 (주거 30세대 이상)</option>
              <option value="urban_env_non_residential">도시정비형 (비주거/복합)</option>
              <option value="residential_improvement">주거환경개선</option>
              <option value="non_residential">비주거</option>
              <option value="unknown" hidden>미지정</option>
            </select>
            {catalogScopeType && draft.scopeType === catalogScopeType && !base.scopeType && (
              <span className="cv-tech">Atlas 사업 유형 기준</span>
            )}
          </label>
          <label className="cv-label">
            <span>지상 최고 층수</span>
            <span className="cv-input">
              <input
                type="text"
                inputMode="numeric"
                value={draft.aboveFloors}
                disabled={primaryInputsDisabled}
                placeholder="미확인"
                onChange={e => patch({ aboveFloors: e.target.value })}
              />
            </span>
          </label>
          <label className="cv-label">
            <span>지하 층수</span>
            <span className="cv-input">
              <input
                type="text"
                inputMode="numeric"
                value={draft.belowFloors}
                disabled={primaryInputsDisabled}
                placeholder="미확인"
                onChange={e => patch({ belowFloors: e.target.value })}
              />
            </span>
          </label>
        </div>
      </section>

      {/* 6. Secondary spatial info */}
      {secondarySpatial}

      {/* 7. Consolidated Action Area */}
      <footer className="cv-surface cv-spatial-action-bar" aria-label="개발안 적용 및 다음 단계">
        <div className="cv-spatial-action-status" role="status">
          {submitError || validationError ? (
            <span className="bad">{submitError || validationError}</span>
          ) : dirty ? (
            <span>적용할 변경사항이 있습니다.</span>
          ) : null}
        </div>
        <div className="cv-spatial-action-buttons">
          {dirty && (
            <button type="button" className="cv-spatial-reset-action"
              disabled={applying}
              onClick={() => {
                setDraft(initialDraft);
                setSubmitError('');
              }}
            >
              되돌리기
            </button>
          )}
          {!dirty && canUndo && (
            <Button disabled={locked || financeDraftDirty || applying} onClick={onUndo}>
              직전 적용 되돌리기
            </Button>
          )}
          {hasChangesToApply && (
            <Button
              kind={valid ? 'primary' : 'secondary'}
              disabled={locked || applying || !valid}
              loading={applying}
              loadingLabel="적용 중…"
              onClick={() => void handleApply()}
            >
              수정안 적용
            </Button>
          )}
          <Button
            kind={dirty ? 'secondary' : 'primary'}
            onClick={handleNavigateFinance}
          >
            사업수지 검토 →
          </Button>
        </div>
      </footer>
    </div>
  );
}
