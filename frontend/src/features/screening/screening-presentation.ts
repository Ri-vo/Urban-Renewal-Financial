import type {
  RatioEvaluation, Session, SpatialLayerKey,
} from '../../contracts';
import { reviewState } from '../../state';
import { displayLabel } from '../../shared/display-label';
import {
  boundLegalNotices, evidenceRightsRestricted, evidenceUrl, selectedEvidenceRow,
  type EvidenceCategory,
} from '../evidence/evidence-reader';
import { evidenceGate } from './ClaimBoundary';
import {
  limitRelationLabels, queryScopeLabels, ratioFieldLabels, regulatoryReasonLabel,
  spatialEvalStatusLabels, spatialLayerLabels,
} from './evidence-copy';

const SPATIAL_KEYS: readonly SpatialLayerKey[] = [
  'LT_C_UQ111',
  'LT_C_UQ121',
  'LT_C_UQ123',
  'LT_C_UPISUQ161',
];

export type ScreeningTone = 'recorded' | 'limited' | 'review' | 'neutral';

export interface ScreeningContextAttribute {
  label: string;
  value: string;
}

export interface ScreeningProjectContext {
  siteName: string | null;
  stage: string | null;
  attributes: ScreeningContextAttribute[];
  officialIdentity: {
    status: 'verified' | 'conflict' | 'unverified' | 'restricted';
    label: string;
    officialId: string | null;
    url: string | null;
  };
}

export interface ScreeningSpatialRow {
  key: SpatialLayerKey;
  label: string;
  resultText: string;
  qualifier: string | null;
  tone: ScreeningTone;
}

export interface ScreeningRegulationSummary {
  conflict: boolean;
  conflictNotice: string | null;
  sharedScopeNotice: string | null;
  rows: ScreeningSpatialRow[];
  sources: string[];
}

export interface ScreeningRatioSummaryItem {
  metric: 'BCR' | 'FAR';
  label: string;
  status:
    | 'observed'
    | 'conflict_unresolved'
    | 'conflict_with_verified'
    | 'registry_only'
    | 'source_failure'
    | 'missing'
    | 'binding_conflict'
    | 'restricted';
  publishedPercent: string | null;
  referenceDateText: string | null;
  applicabilityText: string | null;
  laterChangeNote: string | null;
  discrepancyNote: string | null;
  historicalNote: string | null;
  limitNote: string | null;
  conflictSummary: string | null;
  registryFallback: { percent: string; note: string } | null;
}

export interface ScreeningDocumentItem {
  key: string;
  title: string;
  detail: string | null;
  referenceDate: string | null;
  url: string | null;
  availability: 'original_available' | 'contents_unavailable' | 'reference_only' | 'applicability_unresolved';
  statusLabel: string;
  originalObtained?: boolean;
  category: EvidenceCategory;
}

export interface ScreeningRequirementItem {
  id: string;
  title: string;
  detail: string;
  severity: 'warning' | 'action' | 'info';
  category?: EvidenceCategory;
}

export interface ScreeningModel {
  permitted: boolean;
  gateNotice: string | null;
  context: ScreeningProjectContext;
  regulations: ScreeningRegulationSummary | null;
  ratios: {
    BCR: ScreeningRatioSummaryItem;
    FAR: ScreeningRatioSummaryItem;
    hasAnyValue: boolean;
    hasBindingConflict: boolean;
  } | null;
  documents: ScreeningDocumentItem[];
  requirements: ScreeningRequirementItem[];
}

export function formatDotDate(value?: string | null): string | null {
  if (!value) return null;
  const trimmed = value.trim();
  return trimmed ? trimmed.replaceAll('-', '.') : null;
}

function formatSignedPercentDelta(raw?: string | null): string | null {
  if (raw == null || raw === '') return null;
  const num = Number(raw);
  if (!Number.isFinite(num)) return `${raw}%p`;
  if (num > 0) return `+${raw}%p`;
  return `${raw}%p`;
}

type FieldLookupResult =
  | { state: 'available'; value: string }
  | { state: 'restricted' }
  | { state: 'missing' };

function readFieldGroup(
  row: NonNullable<Session['view']['source']['records']>[number] | undefined,
  keys: readonly string[],
): FieldLookupResult {
  if (!row) return { state: 'missing' };
  let sawRestricted = false;
  for (const key of keys) {
    const field = Object.hasOwn(row.fields, key) ? row.fields[key] : undefined;
    if (!field) continue;
    if (evidenceRightsRestricted(field.evidence.usage_rights)) {
      sawRestricted = true;
      continue;
    }
    if (typeof field.value === 'string' && field.value.trim()) {
      return { state: 'available', value: field.value.trim() };
    }
    if (typeof field.value === 'number' && Number.isFinite(field.value)) {
      return { state: 'available', value: String(field.value) };
    }
  }
  return sawRestricted ? { state: 'restricted' } : { state: 'missing' };
}

function buildContext(session: Session, permitted: boolean): ScreeningProjectContext {
  if (!permitted) {
    return {
      siteName: null,
      stage: null,
      attributes: [],
      officialIdentity: {
        status: 'restricted',
        label: '표시 제한',
        officialId: null,
        url: null,
      },
    };
  }
  const { view } = session;
  const row = selectedEvidenceRow(view.source, view.mapping.site_id, view.mapping.site_version);
  const project = view.source.project_review;
  const claim = reviewState.claim(session);

  const siteNameField = readFieldGroup(row, ['site_name']);
  const siteName = siteNameField.state === 'available'
    ? siteNameField.value
    : siteNameField.state === 'restricted'
      ? null
      : (project?.basic_information?.fields['구역명칭']?.trim() || null);

  const regionField = readFieldGroup(row, ['jurisdiction', 'district', 'sigungu']);
  const region = regionField.state === 'available'
    ? regionField.value
    : regionField.state === 'restricted'
      ? null
      : ([project?.basic_information?.fields['시도'], project?.basic_information?.fields['시군구']]
        .filter((v): v is string => Boolean(v && v.trim()))
        .join(' ') || null);

  const projectTypeField = readFieldGroup(row, ['project_type', 'business_type']);
  const projectType = projectTypeField.state === 'available'
    ? displayLabel(projectTypeField.value) ?? null
    : projectTypeField.state === 'restricted'
      ? null
      : displayLabel(
        project?.catalog_context?.project_type
        ?? project?.basic_information?.fields['사업유형'],
      ) ?? null;

  const stageField = readFieldGroup(row, ['project_stage', 'stage']);
  const stage = stageField.state === 'available'
    ? stageField.value
    : stageField.state === 'restricted'
      ? null
      : project?.catalog_context?.stage
        ?? project?.basic_information?.fields['현 사업추진단계']
        ?? null;

  const unitsField = readFieldGroup(row, ['housing_total']);
  const rawUnits = unitsField.state === 'available'
    ? unitsField.value
    : unitsField.state === 'restricted'
      ? null
      : (project?.basic_information?.fields['공급 예정 세대수']
        ?? (project?.regional_evidence?.assumptions.total_units?.value != null
          ? String(project.regional_evidence.assumptions.total_units.value)
          : null));

  const attributes: ScreeningContextAttribute[] = [];
  if (region) attributes.push({ label: '관할 지역', value: region });
  if (projectType) attributes.push({ label: '사업 유형', value: projectType });
  if (rawUnits) {
    const parsed = Number(rawUnits);
    if (rawUnits === '0' || parsed === 0) {
      attributes.push({ label: '계획 세대수', value: '원천 0 표기 (미확인)' });
    } else if (Number.isFinite(parsed) && parsed > 0) {
      attributes.push({ label: '계획 세대수', value: `${parsed.toLocaleString('ko-KR')}세대` });
    }
  }

  const officialId = !project?.identity_conflict
    ? (project?.official_project_id ?? project?.registry_identity?.official_project_id ?? null)
    : null;
  const identityUrl = !project?.identity_conflict
    ? evidenceUrl(project?.identity_url ?? project?.registry_identity?.source_url)
    : null;

  const officialIdentity: ScreeningProjectContext['officialIdentity'] = project?.identity_conflict
    ? { status: 'conflict', label: '공식 사업 식별 충돌', officialId: null, url: null }
    : (officialId && (claim?.axes.official_identity.state === 'eligible' || Boolean(project?.registry_identity)))
      ? { status: 'verified', label: '공식 사업 식별 확인', officialId, url: identityUrl }
      : { status: 'unverified', label: '공식 사업 연결 미확인', officialId: null, url: null };

  return { siteName, stage, attributes, officialIdentity };
}

const SCOPE_SENTENCES: Record<string, string> = {
  reference_boundary: '참고 정비구역 기준으로 조회한 결과입니다. 공식 사업구역은 아직 확인되지 않았습니다.',
  reference_parcel: '대표 필지 기준으로 조회한 결과입니다. 사업지 전체 경계는 아직 확인되지 않았습니다.',
  reference_point: '대표 지점 기준으로 조회한 결과입니다. 사업지 전체 경계는 아직 확인되지 않았습니다.',
  partial_schedule_parcel: '일부 필지 조서 기준으로 조회한 결과입니다. 사업지 전체 경계는 아직 확인되지 않았습니다.',
};

function buildRegulations(session: Session, permitted: boolean): ScreeningRegulationSummary | null {
  const regulatory = reviewState.regulatoryEvaluations(session);
  if (!regulatory) return null;

  if (!permitted) {
    return {
      conflict: false,
      conflictNotice: null,
      sharedScopeNotice: null,
      rows: SPATIAL_KEYS.map(key => ({
        key,
        label: spatialLayerLabels[key],
        resultText: '표시 제한',
        qualifier: null,
        tone: 'neutral',
      })),
      sources: [],
    };
  }

  const conflict = regulatory.state === 'binding_conflict'
    || (regulatory.evaluations.binding.status !== 'verified' && regulatory.evaluations.binding.status !== 'missing');

  if (conflict) {
    const reason = regulatory.state === 'binding_conflict'
      ? regulatory.reason
      : regulatory.evaluations.binding.status;
    return {
      conflict: true,
      conflictNotice: `사업지 또는 자료 판본 불일치 (${regulatoryReasonLabel(reason)}) — 현재 사업지와 일치하지 않아 규제 결과를 표시하지 않습니다.`,
      sharedScopeNotice: null,
      rows: SPATIAL_KEYS.map(key => ({
        key,
        label: spatialLayerLabels[key],
        resultText: spatialEvalStatusLabels.binding_conflict,
        qualifier: null,
        tone: 'review',
      })),
      sources: [],
    };
  }

  const layers = SPATIAL_KEYS.map(key => ({ key, layer: regulatory.evaluations.spatial[key] }));

  // Collect scopes across queried layers to decide shared group notice vs per-row differences.
  const queriedScopes = new Set<string>();
  const allSources = new Set<string>();
  for (const { layer } of layers) {
    for (const q of layer.queries) {
      if (q.scope && q.status !== 'missing_evidence') queriedScopes.add(q.scope);
      if (q.source && q.status !== 'missing_evidence' && q.status !== 'source_failure') {
        allSources.add(q.source);
      }
    }
  }

  const singleScope = queriedScopes.size === 1 ? [...queriedScopes][0] : null;
  const anyFailure = layers.some(({ layer }) => layer.status === 'source_failure');
  const allUnqueried = layers.every(({ layer }) => layer.status === 'missing_evidence' || layer.status === 'source_failure');

  let sharedScopeNotice: string | null = null;
  if (allUnqueried) {
    sharedScopeNotice = anyFailure
      ? '규제 자료 조회에 실패했거나 위치 근거가 없어 전체 항목을 확인하지 못했습니다.'
      : '위치 및 필지 근거가 확인되지 않아 규제 항목을 조회할 수 없습니다.';
  } else if (singleScope && SCOPE_SENTENCES[singleScope]) {
    sharedScopeNotice = SCOPE_SENTENCES[singleScope];
  } else if (queriedScopes.size > 1) {
    sharedScopeNotice = '규제 항목별로 조회 기준 범위가 다릅니다. 사업지 전체 경계는 아직 확인되지 않았습니다.';
  } else {
    sharedScopeNotice = '사업지 전체 경계는 아직 확인되지 않았습니다.';
  }

  const rows: ScreeningSpatialRow[] = layers.map(({ key, layer }) => {
    const label = spatialLayerLabels[key];
    const matches = new Map<string, string>();
    for (const q of layer.queries) {
      for (const m of q.matches) {
        const matchLabel = m.label?.trim() || '';
        const matchKey = `${matchLabel}|${m.code ?? ''}`;
        if (matchLabel && !matches.has(matchKey)) {
          matches.set(matchKey, matchLabel);
        }
      }
    }
    const distinctMatches = [...matches.values()];

    let resultText: string;
    let tone: ScreeningTone;
    if (layer.status === 'confirmed_observation') {
      resultText = distinctMatches.length > 0
        ? distinctMatches.join(' · ')
        : spatialEvalStatusLabels.confirmed_observation;
      tone = 'recorded';
    } else if (layer.status === 'verified_absence') {
      resultText = spatialEvalStatusLabels.verified_absence;
      tone = 'limited';
    } else if (layer.status === 'partial_coverage') {
      resultText = distinctMatches.length > 0
        ? `${distinctMatches.join(' · ')} (일부 범위만 확인됨)`
        : '일부 범위만 확인됨 (미확인 구간 있음)';
      tone = 'limited';
    } else if (layer.status === 'source_failure') {
      resultText = spatialEvalStatusLabels.source_failure;
      tone = 'review';
    } else if (layer.status === 'binding_conflict') {
      resultText = spatialEvalStatusLabels.binding_conflict;
      tone = 'review';
    } else {
      resultText = spatialEvalStatusLabels.missing_evidence;
      tone = 'neutral';
    }

    // Preserve material scope or failure differences per row when they differ from the group norm.
    const rowScopes = [...new Set(layer.queries.map(q => q.scope).filter((s): s is string => Boolean(s)))];
    const qualifierParts: string[] = [];
    if (queriedScopes.size > 1 && rowScopes.length > 0 && layer.status !== 'missing_evidence') {
      qualifierParts.push(`${rowScopes.map(s => queryScopeLabels[s] ?? s).join('·')} 기준`);
    }
    if (layer.status === 'partial_coverage' || layer.status === 'source_failure') {
      const materialReasons = layer.reasons
        .filter(r => r !== 'project_extent_unverified' && r !== 'query_coverage_unverified')
        .slice(0, 2)
        .map(regulatoryReasonLabel);
      if (materialReasons.length > 0) qualifierParts.push(materialReasons.join(' · '));
    }

    return {
      key,
      label,
      resultText,
      qualifier: qualifierParts.length > 0 ? qualifierParts.join(' · ') : null,
      tone,
    };
  });

  return {
    conflict: false,
    conflictNotice: null,
    sharedScopeNotice,
    rows,
    sources: [...allSources],
  };
}

function validatedLegalNotices(session: Session) {
  const { view } = session;
  const row = selectedEvidenceRow(view.source, view.mapping.site_id, view.mapping.site_version);
  if (!row) return null;
  return boundLegalNotices(view.source, row);
}

function hasSubsequentUnconfirmedAmendment(session: Session, latestObsDate: string | null): boolean {
  const legal = validatedLegalNotices(session);
  if (!legal) return false;
  const change = legal.change_record;
  if (change && change.document_access === 'contents_unavailable') {
    if (!latestObsDate || change.record_date > latestObsDate) return true;
  }
  const events = legal.history?.events ?? [];
  if (latestObsDate && events.some(ev => ev.date > latestObsDate && ev.document_status !== 'original_obtained')) {
    return true;
  }
  return false;
}

type RatioNoticeRef = RatioEvaluation['observations'][number]['evidence'];

function matchesRatioNoticeReference(a: RatioNoticeRef, b: RatioNoticeRef): boolean {
  if (a.source_sha256 && b.source_sha256 && a.source_sha256 !== b.source_sha256) return false;
  if (a.reference_date && b.reference_date && a.reference_date !== b.reference_date) return false;
  if (a.source_url && b.source_url && a.source_url !== b.source_url) return false;
  return a.document_id === b.document_id && a.edition === b.edition;
}

function buildRatioSummaryItem(
  metric: 'BCR' | 'FAR',
  ratio: RatioEvaluation,
  session: Session,
  permitted: boolean,
  globalBindingConflict: boolean,
): ScreeningRatioSummaryItem {
  const label = metric === 'BCR' ? '건폐율' : '용적률';
  if (!permitted) {
    return {
      metric, label, status: 'restricted',
      publishedPercent: null, referenceDateText: null, applicabilityText: null,
      laterChangeNote: null, discrepancyNote: null, historicalNote: null,
      limitNote: null, conflictSummary: null, registryFallback: null,
    };
  }
  if (globalBindingConflict || ratio.status === 'binding_conflict') {
    return {
      metric, label, status: 'binding_conflict',
      publishedPercent: null, referenceDateText: null, applicabilityText: '사업지 또는 자료 판본 불일치',
      laterChangeNote: null, discrepancyNote: null, historicalNote: null,
      limitNote: null, conflictSummary: null, registryFallback: null,
    };
  }

  const hasConflict = ratio.status === 'evidence_conflict' || ratio.conflicts.length > 0;
  const conflictSummary = hasConflict
    ? (ratio.conflicts.length > 0
      ? ratio.conflicts.map(c => {
        const fields = c.fields.map(f => ratioFieldLabels[f] ?? f).join(', ');
        return `${c.evidence.document_id}${c.evidence.reference_date ? ` (${formatDotDate(c.evidence.reference_date)})` : ''} · ${fields}`;
      }).join(' / ')
      : '고시 판본·수치 충돌 확인')
    : null;

  const sorted = [...ratio.observations].sort((a, b) => {
    const dateCmp = (b.evidence.reference_date ?? '').localeCompare(a.evidence.reference_date ?? '');
    if (dateCmp !== 0) return dateCmp;
    const aMatch = a.arithmetic.arithmetic_status === 'matches_published' ? 1 : 0;
    const bMatch = b.arithmetic.arithmetic_status === 'matches_published' ? 1 : 0;
    return bMatch - aMatch;
  });

  const primary = sorted[0] ?? null;

  if (!primary) {
    if (hasConflict) {
      return {
        metric, label, status: 'conflict_unresolved',
        publishedPercent: null, referenceDateText: null,
        applicabilityText: '고시 판본·수치 충돌이 확인되어 대표 수치를 확정할 수 없습니다.',
        laterChangeNote: null, discrepancyNote: null, historicalNote: null,
        limitNote: null, conflictSummary, registryFallback: null,
      };
    }
    if (ratio.registry_observations.length > 0) {
      const reg = ratio.registry_observations[0];
      return {
        metric, label, status: 'registry_only',
        publishedPercent: null, referenceDateText: null,
        applicabilityText: '사업 전체 인가 고시 수치 없음',
        laterChangeNote: null, discrepancyNote: null, historicalNote: null,
        limitNote: null, conflictSummary: null,
        registryFallback: {
          percent: reg.published_percent,
          note: '개별 필지 보존 기록 기준 · 사업 전체 인가판본과 별개',
        },
      };
    }
    if (ratio.status === 'source_failure') {
      return {
        metric, label, status: 'source_failure',
        publishedPercent: null, referenceDateText: null,
        applicabilityText: '고시 자료를 조회하지 못했습니다.',
        laterChangeNote: null, discrepancyNote: null, historicalNote: null,
        limitNote: null, conflictSummary: null, registryFallback: null,
      };
    }
    return {
      metric, label, status: 'missing',
      publishedPercent: null, referenceDateText: null,
      applicabilityText: '확인 가능한 고시 수치 없음',
      laterChangeNote: null, discrepancyNote: null, historicalNote: null,
      limitNote: null, conflictSummary: null, registryFallback: null,
    };
  }

  const refDate = primary.evidence.reference_date;
  const dotDate = formatDotDate(refDate);
  const laterChange = hasSubsequentUnconfirmedAmendment(session, refDate);
  const discrepancyNote = primary.arithmetic.arithmetic_status === 'differs_from_published'
    ? `고시 수치(${primary.published_percent}%)와 재산정(${primary.arithmetic.calculated_percent ?? '미산정'}%) 불일치`
    : null;

  const comparableChange = [...ratio.historical_changes]
    .reverse()
    .find((c): c is Extract<typeof c, { before: unknown }> =>
      'before' in c
      && c.state === 'comparable'
      && matchesRatioNoticeReference(c.after, primary.evidence));
  const historicalNote = comparableChange
    ? (Number(comparableChange.delta) === 0
      ? `직전 고시(${formatDotDate(comparableChange.before.reference_date) ?? comparableChange.before.document_id})와 동일`
      : `직전 고시(${formatDotDate(comparableChange.before.reference_date) ?? comparableChange.before.document_id}) 대비 ${formatSignedPercentDelta(comparableChange.delta)}`)
    : null;

  const limitNote = primary.limit_comparison.state === 'comparable' && primary.limit_comparison.relation
    ? `${limitRelationLabels[primary.limit_comparison.relation]} (${formatSignedPercentDelta(primary.limit_comparison.delta)} · 법적 준수 판정 아님)`
    : null;

  return {
    metric,
    label,
    status: hasConflict ? 'conflict_with_verified' : 'observed',
    publishedPercent: primary.published_percent,
    referenceDateText: dotDate ? `${dotDate} 고시 기록` : '고시 기록',
    applicabilityText: '현재 적용 여부 미확인',
    laterChangeNote: laterChange ? '후속 변경 기록이 있어 현재 유효한 인가판본을 확인해야 합니다.' : null,
    discrepancyNote,
    historicalNote,
    limitNote,
    conflictSummary,
    registryFallback: null,
  };
}

function buildDocuments(session: Session, permitted: boolean): ScreeningDocumentItem[] {
  if (!permitted) return [];
  const project = session.view.source.project_review;
  const legal = validatedLegalNotices(session);
  const docs: ScreeningDocumentItem[] = [];
  const seenKeys = new Set<string>();
  const representedNotices: Array<{
    sha256?: string | null;
    edition?: string | null;
    documentId?: string | null;
    date?: string | null;
    url?: string | null;
  }> = [];

  const pushUnique = (item: ScreeningDocumentItem) => {
    if (seenKeys.has(item.key)) return;
    seenKeys.add(item.key);
    docs.push(item);
  };

  // 1. Bound administrative notices (latest obtained + unconfirmed subsequent change record)
  if (legal) {
    const obtainedNotices = legal.history?.notices.length ? legal.history.notices : legal.notices;
    for (const notice of obtainedNotices) {
      representedNotices.push({
        sha256: notice.sha256,
        edition: 'edition' in notice ? notice.edition : null,
        documentId: notice.number,
        date: notice.publication_date,
        url: evidenceUrl(notice.official_url),
      });
    }
    const sortedNotices = [...obtainedNotices].sort((a, b) => b.publication_date.localeCompare(a.publication_date));
    const latestNotice = sortedNotices[0];
    if (latestNotice) {
      const priorCount = sortedNotices.length - 1;
      pushUnique({
        key: `notice:${latestNotice.sha256}:${latestNotice.number}:${latestNotice.publication_date}`,
        title: '인가·변경 고시',
        detail: priorCount > 0 ? `${latestNotice.number} 외 이전 ${priorCount}건` : latestNotice.number,
        referenceDate: latestNotice.publication_date,
        url: evidenceUrl(latestNotice.official_url),
        availability: 'applicability_unresolved',
        statusLabel: '현재 적용 미확인',
        originalObtained: true,
        category: 'notices',
      });
    }
    const change = legal.change_record;
    if (change) {
      representedNotices.push({
        sha256: change.metadata_sha256,
        documentId: change.number,
        date: change.record_date,
        url: evidenceUrl(change.official_url),
      });
      pushUnique({
        key: `change:${change.metadata_sha256}:${change.number}:${change.record_date}`,
        title: '후속 변경 기록',
        detail: `${change.authority} ${change.number}`,
        referenceDate: change.record_date,
        url: evidenceUrl(change.official_url),
        availability: 'contents_unavailable',
        statusLabel: '원문 미확보',
        category: 'notices',
      });
    }
  }

  // 2. Project notices & retained approvals (deduplicated against obtained legal notices without merging conflicts)
  const approvalItems = [
    ...(project?.notices ?? []),
    ...(project?.external_evidence?.approvals ?? []),
  ];
  for (const item of approvalItems) {
    const sha = 'source_sha256' in item ? item.source_sha256 : null;
    const date = ('publication_date' in item ? item.publication_date : null) ?? item.reference_date ?? null;
    const url = evidenceUrl(item.source_url);
    const alreadyRepresented = representedNotices.some(entry => {
      if (sha && entry.sha256 && sha !== entry.sha256) return false;
      if (item.edition && entry.edition && item.edition !== entry.edition) return false;
      if (date && entry.date && date !== entry.date) return false;
      if (url && entry.url && url !== entry.url) return false;
      if (sha && entry.sha256 && sha === entry.sha256) return true;
      if (entry.edition && (item.edition === entry.edition || item.document_id === entry.edition)) return true;
      return Boolean(entry.documentId && item.document_id === entry.documentId);
    });
    if (alreadyRepresented) continue;

    const dedupeKey = `approval:${sha ?? ''}:${item.document_id}:${item.edition}:${date ?? ''}:${url ?? ''}`;
    const isUnavailable = item.status === 'contents_unavailable'
      || item.status === 'observed_metadata'
      || item.status === 'cited_in_acquired_official_successor_not_original_retrieved';
    const isUnadopted = 'relationship' in item
      && (item.relationship === 'candidate' || item.relationship === 'ambiguous' || item.relationship === 'conflicting');
    pushUnique({
      key: dedupeKey,
      title: '인가·변경 고시',
      detail: item.document_id,
      referenceDate: date,
      url: isUnavailable ? null : url,
      availability: isUnavailable ? 'contents_unavailable'
        : isUnadopted ? 'reference_only'
        : 'applicability_unresolved',
      statusLabel: isUnavailable ? '원문 미확보' : isUnadopted ? '미채택 참고' : '현재 적용 미확인',
      originalObtained: item.status === 'original_obtained',
      category: 'notices',
    });
  }

  // 3. Spatial / planning / initial sale documents from project.spatial & published_sale_schedule
  if (project?.published_sale_schedule) {
    const schedule = project.published_sale_schedule;
    const url = evidenceUrl(schedule.source_ref);
    pushUnique({
      key: `sale_schedule:${url ?? 'none'}:${schedule.reference_date ?? ''}`,
      title: '최초 분양공고',
      detail: schedule.sale_start ? `분양 개시 ${formatDotDate(schedule.sale_start)}` : '분양 일정 기록',
      referenceDate: schedule.reference_date ?? null,
      url,
      availability: url ? 'original_available' : 'reference_only',
      statusLabel: url ? '원문 열람' : '참고 기록',
      category: 'finance',
    });
  }

  const spatialRows = (project?.spatial ?? []).filter(r =>
    r.status === 'observed'
    && r.classification !== 'prior'
    && r.classification !== 'superseded'
    && r.classification !== 'termination'
    && r.is_latest_valid !== false,
  );
  for (const row of spatialRows) {
    const url = evidenceUrl(row.url);
    if (!url) continue;

    const isSaleNotice = row.version.includes('입주자모집공고') || row.field === 'general_sale_units';
    const isPlanField = row.field === 'total_units'
      || row.field === 'gross_floor_area_m2'
      || row.field === 'site_area_m2'
      || row.field === 'building_footprint_m2'
      || row.field === 'rental_units'
      || row.field === 'member_units_including_reserved';

    if (!isSaleNotice && !isPlanField) continue;
    const title = isSaleNotice ? '최초 분양공고' : '인가 물량';
    const dedupeKey = `spatial:${row.sha256 ?? ''}:${title}:${row.version}:${row.date}:${url}`;
    pushUnique({
      key: dedupeKey,
      title,
      detail: row.version !== title ? row.version : null,
      referenceDate: row.date,
      url,
      availability: row.applied ? 'original_available' : 'reference_only',
      statusLabel: row.applied ? '원문 열람' : '참고 자료',
      originalObtained: true,
      category: isSaleNotice ? 'finance' : 'planning',
    });
  }

  // 4. Construction contracts
  for (const contract of project?.external_evidence?.contracts ?? []) {
    const url = evidenceUrl(contract.observation.source_url ?? contract.observation.public_disclosure_url);
    const dedupeKey = `contract:${contract.source_sha256}:${contract.record_id}`;
    pushUnique({
      key: dedupeKey,
      title: '시공·도급 공시',
      detail: contract.issuer ?? contract.project_name ?? contract.record_id,
      referenceDate: contract.publication_date,
      url,
      availability: url ? 'reference_only' : 'contents_unavailable',
      statusLabel: contract.relationship === 'verified' || contract.relationship === 'supported' ? '참고 공시' : '연결 후보',
      category: 'construction',
    });
  }

  // 5. Fallback / Catalog reference if no primary documents exist
  if (docs.length === 0 && project?.basic_information) {
    const basic = project.basic_information;
    const url = evidenceUrl(basic.source_url);
    pushUnique({
      key: `basic:${basic.catalog_edition}:${basic.reference_date ?? ''}`,
      title: '사업지 목록 기록',
      detail: '정비사업 기본 현황',
      referenceDate: basic.reference_date,
      url,
      availability: 'reference_only',
      statusLabel: '참고 자료',
      category: 'records',
    });
  }

  return docs;
}

function buildRequirements(
  session: Session,
  permitted: boolean,
  ratios: ScreeningModel['ratios'],
  regulations: ScreeningRegulationSummary | null,
): ScreeningRequirementItem[] {
  const project = session.view.source.project_review;
  const claim = reviewState.claim(session);
  const items: ScreeningRequirementItem[] = [];

  if (!permitted) {
    items.push({
      id: 'evidence-gate',
      title: '사업지 자료 열람 조건 확인',
      detail: '현재 원천 상태 또는 이용 권한 제한으로 상세 근거 확인이 보류되었습니다.',
      severity: 'warning',
    });
    return items;
  }

  // 1. Official identity & association
  if (project?.identity_conflict || claim?.axes.official_identity.reason === 'project_identity_conflict') {
    items.push({
      id: 'identity-conflict',
      title: '공식 사업 식별 충돌 확인',
      detail: '선택한 사업지 목록과 공식 기관 등록 정보가 서로 달라 확인이 필요합니다.',
      severity: 'warning',
      category: 'records',
    });
  } else if (claim && claim.axes.official_identity.state !== 'eligible' && !project?.registry_identity) {
    items.push({
      id: 'official-identity',
      title: '공식 사업 연결 확인',
      detail: '공식 사업번호 및 인허가 기관 연결 근거를 확인해야 합니다.',
      severity: 'action',
      category: 'records',
    });
  }

  // 2. Spatial coverage & regulatory evaluation
  if (regulations?.conflict) {
    items.push({
      id: 'regulatory-binding-conflict',
      title: '사업지·규제 자료 판본 일치 확인',
      detail: '현재 선택된 사업지와 규제 평가 스냅샷이 일치하지 않습니다.',
      severity: 'warning',
      category: 'spatial',
    });
  } else if (regulations) {
    if (regulations.rows.some(r => r.resultText === spatialEvalStatusLabels.source_failure)) {
      items.push({
        id: 'spatial-source-failure',
        title: '미조회 공간 규제 재확인',
        detail: '일부 규제 항목의 자료 조회에 실패했습니다. 규제가 없는 것으로 간주할 수 없습니다.',
        severity: 'warning',
        category: 'spatial',
      });
    }
    items.push({
      id: 'spatial-boundary',
      title: '사업지 전체 경계 확인',
      detail: '현재 조회는 참고 필지·부분 범위 기준이며 법정 사업지 전체 경계는 확인되지 않았습니다.',
      severity: 'action',
      category: 'spatial',
    });
  } else if (!claim || claim.axes.spatial.state !== 'eligible') {
    items.push({
      id: 'spatial-boundary',
      title: '사업지 전체 경계 확인',
      detail: '공식 사업 구역 경계와 전체 필지 목록을 확인해야 합니다.',
      severity: 'action',
      category: 'spatial',
    });
  }

  // 3. Administrative notices, conflicts, arithmetic discrepancies, legal limits
  if (ratios) {
    const bcr = ratios.BCR;
    const far = ratios.FAR;
    if (bcr.status === 'conflict_unresolved' || far.status === 'conflict_unresolved'
      || bcr.status === 'conflict_with_verified' || far.status === 'conflict_with_verified') {
      items.push({
        id: 'notice-conflict',
        title: '고시 수치 불일치 확인',
        detail: '고시 판본 또는 면적·비율 수치 간 충돌이 있어 원문 대조가 필요합니다.',
        severity: 'warning',
        category: 'notices',
      });
    }
    if (bcr.discrepancyNote || far.discrepancyNote) {
      items.push({
        id: 'ratio-arithmetic-mismatch',
        title: '고시 비율 산식 불일치 확인',
        detail: '고시된 비율과 면적 기준 재산정 수치 간 차이가 확인되었습니다.',
        severity: 'warning',
        category: 'notices',
      });
    }
    if (bcr.laterChangeNote || far.laterChangeNote) {
      items.push({
        id: 'valid-approval-edition',
        title: '현재 유효한 인가판본 확인',
        detail: '후속 변경 기록이 확인되었으나 원문 내용과 효력 발생일이 미확인입니다.',
        severity: 'action',
        category: 'notices',
      });
    } else if (claim && claim.axes.administrative_edition.state !== 'eligible') {
      items.push({
        id: 'valid-approval-edition',
        title: '현재 유효한 인가판본 확인',
        detail: '현재 시점에 적용되는 인가·변경 고시 판본과 효력일을 확인해야 합니다.',
        severity: 'action',
        category: 'notices',
      });
    }
    if (bcr.status === 'source_failure' || far.status === 'source_failure') {
      items.push({
        id: 'notice-source-failure',
        title: '고시 이력 자료 재확인',
        detail: '인가·고시 이력 조회에 실패해 일부 비율 근거를 확인하지 못했습니다.',
        severity: 'warning',
        category: 'notices',
      });
    }
    const needLegalLimit = !bcr.limitNote || !far.limitNote;
    if (needLegalLimit) {
      items.push({
        id: 'legal-limit',
        title: '적용 가능한 법적 상한 확인',
        detail: '조례·지구단위계획 등에 따른 실제 적용 건폐율·용적률 상한을 별도 확인해야 합니다.',
        severity: 'action',
        category: 'notices',
      });
    }
  } else if (claim && claim.axes.administrative_edition.state !== 'eligible') {
    items.push({
      id: 'valid-approval-edition',
      title: '현재 유효한 인가판본 확인',
      detail: '현재 적용할 인가·변경 고시와 법적 상한을 확인해야 합니다.',
      severity: 'action',
      category: 'notices',
    });
  }

  return items;
}

// Group display rows after the existing document identity and access checks.
export function summarizeScreeningDocuments(documents: ScreeningDocumentItem[]) {
  const groups = new Map<string, ScreeningDocumentItem[]>();
  for (const document of documents) {
    const group = groups.get(document.title);
    if (group) group.push(document);
    else groups.set(document.title, [document]);
  }
  return Array.from(groups, ([title, group]) => {
    const referenceDate = group.reduce<string | null>((latest, item) => (
      item.referenceDate && (!latest || item.referenceDate > latest) ? item.referenceDate : latest
    ), null);
    const originals = group.filter(item => item.originalObtained || item.availability === 'original_available').length;
    const originalStatus = originals === group.length ? '원문 확보'
      : originals > 0 ? '일부 원문 확보'
      : group.every(item => item.availability === 'contents_unavailable') ? '원문 미확보'
      : group.some(item => item.url && item.availability !== 'contents_unavailable') ? '출처 링크 있음'
      : '원문 확보 미확인';
    const links = Array.from(new Map(
      group.filter(item => item.url).sort((a, b) => (b.referenceDate ?? '').localeCompare(a.referenceDate ?? ''))
        .map(item => [item.url!, { url: item.url!, label: [item.title, item.detail, item.referenceDate, item.statusLabel].filter(Boolean).join(' · ') }] as const)
    ).values());
    return { title, referenceDate, originalStatus, links };
  });
}

export function buildScreeningModel(session: Session): ScreeningModel {
  const { permitted, notice } = evidenceGate(session);
  const context = buildContext(session, permitted);
  const regulations = buildRegulations(session, permitted);

  const regulatory = reviewState.regulatoryEvaluations(session);
  const globalBindingConflict = Boolean(
    regulatory && (
      regulatory.state === 'binding_conflict'
      || (regulatory.evaluations.binding.status !== 'verified' && regulatory.evaluations.binding.status !== 'missing')
    ),
  );

  const ratios = regulatory
    ? (() => {
      const BCR = buildRatioSummaryItem('BCR', regulatory.evaluations.ratios.BCR, session, permitted, globalBindingConflict);
      const FAR = buildRatioSummaryItem('FAR', regulatory.evaluations.ratios.FAR, session, permitted, globalBindingConflict);
      const hasAnyValue = Boolean(
        BCR.publishedPercent || FAR.publishedPercent
        || BCR.registryFallback || FAR.registryFallback
        || BCR.status !== 'missing' || FAR.status !== 'missing',
      );
      return { BCR, FAR, hasAnyValue, hasBindingConflict: globalBindingConflict };
    })()
    : null;

  const documents = buildDocuments(session, permitted);
  const requirements = buildRequirements(session, permitted, ratios, regulations);

  return {
    permitted,
    gateNotice: notice,
    context,
    regulations,
    ratios,
    documents,
    requirements,
  };
}
