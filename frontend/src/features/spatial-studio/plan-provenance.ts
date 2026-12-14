import type { ProjectReview, ReviewRequest, Session } from '../../contracts';
import { evidenceUrl } from '../evidence/evidence-reader';
import { developmentDraft, farSubtotalAssumption } from './development-draft';

const safeUrl = (raw: string | null | undefined): string | undefined => evidenceUrl(raw) ?? undefined;

export type ProvenanceKind = 'official' | 'catalog' | 'assumed' | 'derived' | 'unknown' | 'not_applicable';

export interface FieldProvenance {
  kind: ProvenanceKind;
  label: string;
  shortLabel?: string;
  url?: string;
}

export interface ConflictOption {
  value: string;
  documentName: string;
  date: string;
  url?: string;
}

export interface EvidenceDocumentGroup {
  key: string;
  documentName: string;
  subtitle: string;
  url?: string;
  values: Array<{ label: string; value: string; unit: string }>;
  appliedToCurrent: boolean;
}

export interface DevelopmentEvidenceModel {
  supply: {
    totalUnits: number | null;
    generalSaleUnits: number | null;
    memberUnits: number | null;
    rentalUnits: number | null;
    documentName: string;
    date?: string;
    statusLabel: string;
    url?: string;
  } | null;
  areaDocuments: EvidenceDocumentGroup[];
  userAssumptions: Array<{ label: string; value: string }>;
  otherDocuments: Array<{ key: string; documentName: string; date: string; url?: string }>;
  sourceFailed: boolean;
}

const EXCLUDED_CLASSIFICATIONS = new Set(['prior', 'termination', 'superseded']);

function isExcludedObs(obs: {
  classification?: string | null;
  is_latest_valid?: boolean | null;
  status?: string | null;
}) {
  return (
    obs.is_latest_valid === false ||
    (obs.classification != null && EXCLUDED_CLASSIFICATIONS.has(obs.classification)) ||
    obs.status === 'estimate' ||
    obs.status === 'invalid' ||
    obs.status === 'superseded'
  );
}

export function formatAreaDisplay(raw: string | number | null | undefined, maxDecimals = 2): string {
  if (raw == null || raw === '') return '미확인';
  const num = Number(raw);
  if (!Number.isFinite(num)) return String(raw);
  return num.toLocaleString('ko-KR', {
    minimumFractionDigits: Number.isInteger(num) ? 0 : Math.min(maxDecimals, 2),
    maximumFractionDigits: maxDecimals,
  });
}

export function formatCountDisplay(raw: string | number | null | undefined): string {
  if (raw == null || raw === '') return '미확인';
  const num = Number(raw);
  if (!Number.isFinite(num)) return String(raw);
  return Math.trunc(num).toLocaleString('ko-KR');
}

function hasEvidenceReference(evidenceIds: unknown[], ...candidates: Array<string | null | undefined>): boolean {
  const valid = candidates.filter((c): c is string => typeof c === 'string' && c.length > 0);
  if (valid.length === 0) return false;
  return valid.some(c => evidenceIds.includes(c));
}

function findMatchingSpatialRow(
  project: ProjectReview | undefined,
  fields: string[],
  value: unknown,
  plan: Record<string, any>,
) {
  if (!project || value == null || project.identity_conflict) return undefined;
  const evidenceIds = Array.isArray(plan.evidence_ids) ? (plan.evidence_ids as unknown[]) : [];
  const mustVerifyLink = plan.evidence_status === 'assumed';
  return project.spatial.find(
    row =>
      row.status === 'observed' &&
      row.applied !== false &&
      !isExcludedObs(row) &&
      (!mustVerifyLink || hasEvidenceReference(evidenceIds, row.version, row.sha256)) &&
      ((row.field && fields.includes(row.field)) ||
        (fields.includes('total_units') && /^(총\s*세대수|전체\s*세대수|공급\s*세대수|공급 예정 세대수)$/.test(row.label)) ||
        (fields.includes('general_sale_units') && row.label === '일반분양') ||
        (fields.includes('gross_floor_area_m2') && row.label === '총연면적') ||
        (fields.includes('building_footprint_m2') && row.label === '건축면적') ||
        (fields.includes('site_area_m2') && row.label === '대지면적')) &&
      Number(row.value) === Number(value),
  );
}

function findMatchingApprovedObs(
  project: ProjectReview | undefined,
  fields: string[],
  labels: string[],
  value: unknown,
  plan: Record<string, any>,
) {
  if (!project || value == null || project.identity_conflict) return undefined;
  const evidenceIds = Array.isArray(plan.evidence_ids) ? (plan.evidence_ids as unknown[]) : [];
  const mustVerifyLink = plan.evidence_status === 'assumed';
  return (project.observations ?? []).find(
    obs =>
      !isExcludedObs(obs) &&
      (obs.kind === 'approved_plan' || obs.kind === 'published_plan') &&
      (!mustVerifyLink || hasEvidenceReference(evidenceIds, obs.document_id, obs.edition, obs.source_sha256)) &&
      (fields.includes(obs.field) || labels.includes(obs.label)) &&
      Number(obs.value) === Number(value),
  );
}

export function resolveFieldProvenance(
  request: ReviewRequest,
  project?: ProjectReview,
): Record<'totalUnits' | 'generalSale' | 'totalGfa' | 'constructionBasis' | 'siteArea' | 'footprint', FieldProvenance> {
  const plan = request.plan as Record<string, any>;
  const areas = (plan.areas ?? {}) as Record<string, unknown>;
  const allocations = (plan.allocations ?? {}) as Record<string, unknown>;
  const products = (plan.products ?? []) as Array<Record<string, unknown>>;
  const catalogUnits = project?.basic_information?.fields['공급 예정 세대수'];
  const catalogEdition = project?.basic_information?.catalog_edition;

  // 1. Total units
  let totalUnits: FieldProvenance = { kind: 'unknown', label: '미확인' };
  const rawTotalUnits = plan.total_units;
  if (rawTotalUnits != null) {
    const officialSupply =
      findMatchingSpatialRow(project, ['total_units'], rawTotalUnits, plan) ??
      findMatchingApprovedObs(project, ['total_units'], ['총세대수', '전체 세대수'], rawTotalUnits, plan);
    const regionalTotal = project?.regional_evidence?.assumptions.total_units;
    const fromRegionalPlan = !project?.identity_conflict && !!regionalTotal && regionalTotal.value === rawTotalUnits &&
      Array.isArray(plan.evidence_ids) && plan.evidence_ids.includes(regionalTotal.evidence_id);
    const fromCatalog =
      !officialSupply &&
      catalogUnits != null &&
      plan.source_version === catalogEdition &&
      Number(catalogUnits) === Number(rawTotalUnits);
    if (officialSupply) {
      totalUnits = {
        kind: 'official',
        label: '공식 문서 기록',
        url: safeUrl('url' in officialSupply ? officialSupply.url : officialSupply.source_url),
      };
    } else if (fromRegionalPlan) {
      totalUnits = { kind: 'catalog', label: '공개 계획', url: safeUrl(project?.regional_evidence?.source.source_url) };
    } else if (fromCatalog) {
      totalUnits = { kind: 'catalog', label: '공개 계획' };
    } else if (
      [allocations.general_sale, allocations.member_including_reserved, allocations.rental].every(v => typeof v === 'number') &&
      Number(allocations.general_sale) + Number(allocations.member_including_reserved) + Number(allocations.rental) === rawTotalUnits &&
      plan.evidence_status === 'assumed'
    ) {
      totalUnits = { kind: 'derived', label: '주택형·배정 합계' };
    } else {
      totalUnits = { kind: 'assumed', label: '사용자 가정' };
    }
  }

  // 2. General sale units
  let generalSale: FieldProvenance = { kind: 'unknown', label: '미확인' };
  const rawSale = allocations.general_sale;
  if (rawSale != null) {
    if (products.length > 0 && products.every(p => typeof p.units === 'number')) {
      generalSale = { kind: 'derived', label: '주택형별 합계' };
    } else {
      const officialSale =
        findMatchingSpatialRow(project, ['general_sale_units'], rawSale, plan) ??
        findMatchingApprovedObs(project, ['general_sale_units'], ['일반분양', '일반분양 세대수'], rawSale, plan);
      generalSale = officialSale
        ? { kind: 'official', label: '공식 문서 기록', url: safeUrl('url' in officialSale ? officialSale.url : officialSale.source_url) }
        : { kind: 'assumed', label: '사용자 가정' };
    }
  }

  // 3. Total GFA
  const subtotal = farSubtotalAssumption(developmentDraft(request));
  const lowerBoundGfa = areas.observed_total_gfa_m2 == null && subtotal !== null &&
    areas.assumed_total_gfa_m2 != null && String(areas.assumed_total_gfa_m2) === subtotal;
  let totalGfa: FieldProvenance = { kind: 'unknown', label: '미확인' };
  if (areas.observed_total_gfa_m2 != null) {
    const match =
      findMatchingSpatialRow(project, ['gross_floor_area_m2'], areas.observed_total_gfa_m2, plan) ??
      findMatchingApprovedObs(project, ['gross_floor_area_m2', 'observed_total_gfa_m2'], ['총연면적'], areas.observed_total_gfa_m2, plan);
    totalGfa = {
      kind: 'official',
      label: '인가 문서 기록',
      shortLabel: '인가 문서',
      url: match ? safeUrl('url' in match ? match.url : match.source_url) : undefined,
    };
  } else if (lowerBoundGfa) {
    totalGfa = { kind: 'assumed', label: '면적 합계 기준', shortLabel: '자동 산정' };
  } else if (areas.assumed_far_percent != null || areas.assumed_far_gfa_m2 != null) {
    totalGfa = { kind: 'derived', label: '용적률 기반 산정', shortLabel: '자동 산정' };
  } else if (plan.area_partition === 'synthetic_assumed' || plan.area_partition === 'documented_partition') {
    totalGfa = { kind: 'derived', label: '구성 면적 합계', shortLabel: '자동 산정' };
  } else if (areas.assumed_total_gfa_m2 != null) {
    totalGfa = { kind: 'assumed', label: '사용자 가정', shortLabel: '사용자 가정' };
  }

  // 4. Construction basis
  let constructionBasis: FieldProvenance = { kind: 'unknown', label: '기준면적 미지정' };
  if (request.p33_construction_total) {
    constructionBasis = { kind: 'not_applicable', label: '도급 총액 직접 적용' };
  } else if (plan.construction_basis === 'total_gfa_m2') {
    constructionBasis =
      areas.observed_total_gfa_m2 != null || areas.assumed_total_gfa_m2 != null || totalGfa.kind === 'derived'
        ? { kind: 'assumed', label: '총연면적 기준 가정' }
        : { kind: 'unknown', label: '총연면적 미확인' };
  } else if (plan.construction_basis === 'explicit' && plan.construction_basis_area_m2 != null) {
    constructionBasis = { kind: 'assumed', label: '별도 지정 면적' };
  }

  // 5. Legal site area & footprint (field-level, independent of plan-level evidence_status!)
  const siteAreaVal = areas.legal_site_area_m2;
  let siteArea: FieldProvenance = { kind: 'unknown', label: '미확인' };
  if (siteAreaVal != null) {
    const hasParcelRef =
      Array.isArray(plan.evidence_ids) &&
      plan.evidence_ids.some(id => typeof id === 'string' && id.startsWith('parcel-area|'));
    const hasIntersectionRef = Array.isArray(plan.evidence_ids) &&
      plan.evidence_ids.some(id => typeof id === 'string' && id.startsWith('parcel-intersection|'));
    const hasBoundaryRef = Array.isArray(plan.evidence_ids) &&
      plan.evidence_ids.some(id => typeof id === 'string' && id.startsWith('reference-boundary-area|'));
    const match = !hasParcelRef && !hasIntersectionRef && !hasBoundaryRef && (
      findMatchingSpatialRow(project, ['site_area_m2', 'legal_site_area_m2'], siteAreaVal, plan) ??
      findMatchingApprovedObs(project, ['site_area_m2', 'legal_site_area_m2'], ['대지면적'], siteAreaVal, plan)
    );
    siteArea = match
      ? { kind: 'official', label: '인가 문서 기록', shortLabel: '인가 문서' }
      : hasBoundaryRef
        ? { kind: 'assumed', label: '참고 구역 면적 가정', shortLabel: '참고 구역' }
      : hasIntersectionRef
        ? { kind: 'assumed', label: '참고 경계 내 교차 면적 가정', shortLabel: '교차 면적' }
        : hasParcelRef
        ? { kind: 'assumed', label: '선택 필지 합계 가정', shortLabel: '선택 필지' }
        : { kind: 'assumed', label: '사용자 가정', shortLabel: '사용자 가정' };
  }

  const footprintVal = areas.building_footprint_m2;
  let footprint: FieldProvenance = { kind: 'unknown', label: '미확인' };
  if (areas.assumed_bcr_percent != null) {
    footprint = { kind: 'derived', label: '건폐율 역산', shortLabel: '자동 산정' };
  } else if (footprintVal != null) {
    const match =
      findMatchingSpatialRow(project, ['building_footprint_m2'], footprintVal, plan) ??
      findMatchingApprovedObs(project, ['building_footprint_m2'], ['건축면적'], footprintVal, plan);
    footprint = match
      ? { kind: 'official', label: '인가 문서 기록', shortLabel: '인가 문서' }
      : { kind: 'assumed', label: '사용자 가정', shortLabel: '사용자 가정' };
  }

  return { totalUnits, generalSale, totalGfa, constructionBasis, siteArea, footprint };
}

export function extractFieldConflicts(
  project?: ProjectReview,
): Partial<Record<'observed_total_gfa_m2' | 'building_footprint_m2' | 'legal_site_area_m2', ConflictOption[]>> {
  if (!project || project.identity_conflict) return {};
  const result: Partial<Record<'observed_total_gfa_m2' | 'building_footprint_m2' | 'legal_site_area_m2', ConflictOption[]>> = {};
  const mappings = [
    { target: 'observed_total_gfa_m2' as const, fields: ['gross_floor_area_m2', 'observed_total_gfa_m2'], labels: ['총연면적'] },
    { target: 'building_footprint_m2' as const, fields: ['building_footprint_m2'], labels: ['건축면적'] },
    { target: 'legal_site_area_m2' as const, fields: ['site_area_m2', 'legal_site_area_m2'], labels: ['대지면적'] },
  ];
  for (const { target, fields, labels } of mappings) {
    const rows = (project.observations ?? []).filter(
      obs =>
        !isExcludedObs(obs) &&
        obs.kind === 'approved_plan' &&
        obs.verification === 'reviewed' &&
        obs.unit === '㎡' &&
        (fields.includes(obs.field) || labels.includes(obs.label)) &&
        /^\d+(?:\.\d+)?$/.test(String(obs.value).trim()) &&
        Number(obs.value) > 0,
    );
    if (rows.length < 2) continue;
    const latestDate = rows.map(r => r.reference_date ?? '').sort().at(-1) ?? '';
    const atLatest = rows.filter(r => (r.reference_date ?? '') === latestDate);
    const byValue = new Map<string, ConflictOption>();
    for (const row of atLatest) {
      const normalized = String(Number(row.value));
      if (!byValue.has(normalized)) {
        byValue.set(normalized, {
          value: String(row.value).trim(),
          documentName: row.document_id || row.edition,
          date: row.reference_date ?? '',
          url: safeUrl(row.source_url),
        });
      }
    }
    if (byValue.size >= 2) {
      result[target] = [...byValue.values()];
    }
  }
  return result;
}

function humanizeDocumentLabel(raw: string, fallback = '공식 인가 문서'): string {
  const trimmed = raw.trim();
  if (!trimmed || /^(molit:|sha256:|[0-9a-f]{16,}$)/i.test(trimmed)) {
    return fallback;
  }
  return trimmed;
}

function noticeDisplayName(documentId: string, authority?: string, fallbackTitle?: string) {
  const clean = humanizeDocumentLabel(documentId, '');
  if (!clean) {
    const alt = fallbackTitle ? humanizeDocumentLabel(fallbackTitle, '') : '';
    return alt || (authority ? `${authority} 관련 문서` : '관련 행정 문서');
  }
  if (/고시/.test(clean)) return clean;
  if (authority && !clean.startsWith(authority)) return `${authority} ${clean}`;
  return clean;
}

export function buildDevelopmentEvidenceModel(
  project: ProjectReview,
  session: Session,
): DevelopmentEvidenceModel {
  const { request, source_state: sourceState } = session.view;
  const plan = request.plan as Record<string, any>;
  const areas = (plan.areas ?? {}) as Record<string, unknown>;
  const allocations = (plan.allocations ?? {}) as Record<string, unknown>;
  const sourceFailed = ['auth_error', 'timeout', 'malformed_response', 'source_failure'].includes(sourceState);
  const provenance = resolveFieldProvenance(request, project);

  // 1. Supply section
  const totalUnits = typeof plan.total_units === 'number' ? plan.total_units : null;
  const generalSaleUnits = typeof allocations.general_sale === 'number' ? allocations.general_sale : null;
  const memberUnits = typeof allocations.member_including_reserved === 'number' ? allocations.member_including_reserved : null;
  const rentalUnits = typeof allocations.rental === 'number' ? allocations.rental : null;

  const supplySpatial = project.spatial.find(
    row => !isExcludedObs(row) && row.status === 'observed' && row.unit === '세대' &&
      (row.field === 'total_units' || /^(총\s*세대수|전체\s*세대수)$/.test(row.label)),
  );
  const supplyObs = (project.observations ?? []).find(
    obs => !isExcludedObs(obs) && (obs.kind === 'published_plan' || obs.kind === 'approved_plan') &&
      obs.unit === '세대' && (obs.field === 'total_units' || obs.label === '총세대수'),
  );
  const catalogUnits = project.basic_information?.fields['공급 예정 세대수'];
  const catalogDate = project.basic_information?.reference_date ?? project.catalog_date ?? undefined;
  const catalogUrl = safeUrl(project.basic_information?.source_url);

  let supply: DevelopmentEvidenceModel['supply'] = null;
  if (totalUnits != null || generalSaleUnits != null || catalogUnits != null) {
    const rawDocName = supplyObs?.document_id ?? supplySpatial?.version ?? '';
    const docName =
      provenance.totalUnits.kind === 'assumed'
        ? '사용자 수정 개발안'
        : rawDocName.includes('최초 입주자모집공고')
          ? '최초 입주자모집공고'
          : rawDocName || (catalogUnits != null ? '사업지 카탈로그' : '현재 개발안');
    const docDate =
      provenance.totalUnits.kind === 'assumed'
        ? undefined
        : (supplyObs?.reference_date ?? supplySpatial?.date ?? catalogDate ?? undefined);
    const docUrl =
      provenance.totalUnits.kind === 'assumed'
        ? undefined
        : safeUrl(supplyObs?.source_url ?? supplySpatial?.url) ?? catalogUrl;
    const statusLabel =
      provenance.totalUnits.kind === 'official'
        ? '공식 문서 기록'
        : provenance.totalUnits.kind === 'catalog'
          ? '카탈로그 참고'
          : provenance.totalUnits.kind === 'assumed' || provenance.totalUnits.kind === 'derived'
            ? '사용자 가정'
            : '현재 개발안';
    supply = {
      totalUnits: totalUnits ?? (catalogUnits != null && /^\d+$/.test(catalogUnits) ? Number(catalogUnits) : null),
      generalSaleUnits,
      memberUnits,
      rentalUnits,
      documentName: docName,
      date: docDate ? docDate.replaceAll('-', '.') : undefined,
      statusLabel,
      url: docUrl,
    };
  }

  // 2. Development area documents grouped by document identity (no raw IDs / hashes)
  const docGroups = new Map<string, EvidenceDocumentGroup>();
  const addAreaEntry = (
    docKey: string,
    documentName: string,
    date: string,
    scope: string,
    url: string | undefined,
    label: string,
    val: string,
    unit: string,
    applied: boolean,
  ) => {
    const existing = docGroups.get(docKey);
    if (existing) {
      if (!existing.values.some(v => v.label === label && v.value === val)) {
        existing.values.push({ label, value: val, unit });
      }
      if (applied) existing.appliedToCurrent = true;
      return;
    }
    docGroups.set(docKey, {
      key: docKey,
      documentName,
      subtitle: [date ? date.replaceAll('-', '.') : '', scope].filter(Boolean).join(' · '),
      url,
      values: [{ label, value: val, unit }],
      appliedToCurrent: applied,
    });
  };

  for (const obs of project.observations ?? []) {
    if (isExcludedObs(obs) || obs.kind !== 'approved_plan' || obs.unit !== '㎡') continue;
    if (!['site_area_m2', 'legal_site_area_m2', 'building_footprint_m2', 'gross_floor_area_m2', 'far_counted_gfa_m2'].includes(obs.field) &&
        !['대지면적', '건축면적', '총연면적', '용적률 산정용 연면적'].includes(obs.label)) {
      continue;
    }
    const docKey = obs.source_sha256 || `${obs.document_id}|${obs.reference_date ?? ''}`;
    addAreaEntry(
      docKey,
      humanizeDocumentLabel(obs.document_id || obs.edition, '인가 문서 기록'),
      obs.reference_date ?? '',
      obs.scope || '인가 계획',
      safeUrl(obs.source_url),
      obs.label,
      formatAreaDisplay(obs.value),
      '㎡',
      true,
    );
  }

  for (const row of project.spatial) {
    if (isExcludedObs(row) || row.status !== 'observed' || row.unit !== '㎡') continue;
    if (!['site_area_m2', 'building_footprint_m2', 'gross_floor_area_m2', 'far_counted_gfa_m2'].includes(row.field ?? '') &&
        !['대지면적', '건축면적', '총연면적'].includes(row.label)) {
      continue;
    }
    const docKey = row.sha256 || `${row.version}|${row.date}`;
    addAreaEntry(
      docKey,
      humanizeDocumentLabel(row.version, '인가 문서 기록'),
      row.date,
      row.label === '구역면적' ? '정비구역 지정' : '사업시행변경인가',
      safeUrl(row.url),
      row.label,
      formatAreaDisplay(row.value),
      '㎡',
      row.applied,
    );
  }

  // 3. User-modified assumptions (field-level, never mislabeling untouched official values)
  const userAssumptions: DevelopmentEvidenceModel['userAssumptions'] = [];
  if (provenance.totalGfa.kind === 'assumed' && areas.assumed_total_gfa_m2 != null) {
    userAssumptions.push({ label: provenance.totalGfa.label === '면적 합계 기준' ? '총연면적 (면적 합계)' : '총연면적 (직접 가정)', value: `${formatAreaDisplay(String(areas.assumed_total_gfa_m2))} ㎡` });
  } else if (provenance.totalGfa.kind === 'derived') {
    userAssumptions.push({
      label: '총연면적 산정 방식',
      value: areas.assumed_far_percent != null
        ? `용적률 ${areas.assumed_far_percent}% 기반`
        : areas.assumed_far_gfa_m2 != null
          ? `용적률 산정 연면적 ${formatAreaDisplay(String(areas.assumed_far_gfa_m2))} ㎡`
          : '구성 면적 합계',
    });
  }
  if (provenance.siteArea.kind === 'assumed' && areas.legal_site_area_m2 != null) {
    userAssumptions.push({ label: '대지면적', value: `${formatAreaDisplay(String(areas.legal_site_area_m2))} ㎡` });
  }
  if (provenance.footprint.kind === 'assumed' && areas.building_footprint_m2 != null) {
    userAssumptions.push({ label: '건축면적', value: `${formatAreaDisplay(String(areas.building_footprint_m2))} ㎡` });
  } else if (areas.assumed_bcr_percent != null) {
    userAssumptions.push({ label: '건폐율 가정', value: `${areas.assumed_bcr_percent}%` });
  }
  if (plan.construction_basis === 'explicit' && plan.construction_basis_area_m2 != null) {
    userAssumptions.push({ label: '공사비 기준면적 (별도 지정)', value: `${formatAreaDisplay(String(plan.construction_basis_area_m2))} ㎡` });
  }

  // 4. Other related documents (deduplicated by document identity, excluding area docs already shown)
  const seenDocs = new Set<string>(docGroups.keys());
  const otherDocuments: DevelopmentEvidenceModel['otherDocuments'] = [];
  const rawDocs = [
    ...(project.notices ?? []).map(n => ({
      id: n.document_id,
      title: n.edition,
      authority: n.authority,
      date: n.reference_date,
      url: safeUrl(n.source_url),
      sha: n.source_sha256,
    })),
    ...(project.external_evidence?.approvals ?? []).map(a => ({
      id: a.document_id,
      title: a.document_id,
      authority: a.authority,
      date: a.reference_date ?? a.publication_date ?? '',
      url: safeUrl(a.source_url ?? a.source_refs?.[0]?.source_url),
      sha: a.source_sha256,
    })),
  ];
  for (const doc of rawDocs) {
    const key = doc.sha || `${doc.id}|${doc.date}`;
    if (seenDocs.has(key)) continue;
    seenDocs.add(key);
    otherDocuments.push({
      key,
      documentName: noticeDisplayName(doc.id, doc.authority, doc.title),
      date: doc.date ? doc.date.replaceAll('-', '.') : '기준일 미제공',
      url: doc.url,
    });
  }
  otherDocuments.sort((a, b) => a.date.localeCompare(b.date));

  return {
    supply,
    areaDocuments: [...docGroups.values()],
    userAssumptions,
    otherDocuments,
    sourceFailed,
  };
}
