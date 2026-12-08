import type { CatalogRecord } from './catalog-contract';
import type { ProjectReview } from '../../contracts';
import { evidenceUrl } from '../evidence/evidence-reader';

export function atlasSourceUrl(value: unknown) {
  const href = evidenceUrl(value);
  if (!href) return null;
  const url = new URL(href);
  url.searchParams.sort();
  return url.href;
}

export function readableAtlasSource(value: unknown) {
  if (typeof value !== 'string') return null;
  const label = value.trim();
  return !label || /^(?:gocheok-control|seoul|kind|molit|pf|dart|vworld):/i.test(label) ||
    /^(?:gocheok-control|S\d+)$/i.test(label) || /^OA-\d+$/i.test(label) || /^\d{8,}(?:[A-Z]\d*)?$/i.test(label) ||
    /^[a-f0-9]{32,}$/i.test(label) ? null : label;
}

export const relationshipLabel = (value?: string) => ({
  candidate: '연결 후보', ambiguous: '복수 후보', conflicting: '연결 충돌',
  verified: '확인된 기록', supported: '근거 연결',
}[value ?? ''] ?? '참고 기록');

const quantities: Record<string, { label: string; group: 'supply' | 'area' }> = {
  total_units: { label: '총세대수', group: 'supply' },
  general_sale_units: { label: '일반분양', group: 'supply' },
  rental_units: { label: '임대', group: 'supply' },
  member_units_including_reserved: { label: '조합원·보류지', group: 'supply' },
  site_area_m2: { label: '대지면적', group: 'area' },
  building_footprint_m2: { label: '건축면적', group: 'area' },
  gross_floor_area_m2: { label: '총연면적', group: 'area' },
  recorded_zone_area_m2: { label: '구역면적', group: 'area' },
  zone_area_m2: { label: '구역면적', group: 'area' },
};

const legacyQuantities = Object.fromEntries(Object.values(quantities).map(item => [item.label, item]));
const regionalSemantics: Record<string, string> = {
  redevelopment_zone_area: '정비구역 면적',
  zone_or_site_area_unspecified: '구역·대지 범위 미확인',
  source_area_definition_unverified: '면적 정의 미확인',
  project_implementation_households: '사업시행 세대수',
  planned_supply_total: '건립 계획 총합',
  planned_supply: '공급계획',
  source_households_definition_unverified: '세대수 정의 미확인',
  reference_far: '기준 용적률',
  new_build_far: '신축 용적률',
};

const historyLabels: Record<string, string> = {
  prior: '이전 기록', superseded: '후속 기록으로 대체', termination: '종료 기록',
};
function historical(classification?: string | null, latest?: boolean | null) {
  return historyLabels[classification ?? ''] ?? (latest === false ? '이전 기록' : null);
}

export function atlasNumber(value: string | number) {
  const parts = /^(-?\d+)(\.\d+)?$/.exec(String(value));
  return parts ? parts[1].replace(/\B(?=(\d{3})+$)/g, ',') + (parts[2] ?? '') : String(value);
}

type Quantity = {
  label: string; group: 'supply' | 'area'; value: string | number; unit: string;
  date: string | null; url: string | null; edition: string; hash: string | null;
  scope?: string | null; areaBasis?: string | null; record?: string;
  classification?: string | null; latest?: boolean | null; history?: string | null; note: string;
};

const scopeLabels: Record<string, string> = {
  project: '사업지 전체', reference_parcel: '참고 필지', reference_point: '참고 위치',
  ...regionalSemantics,
};

function quantityScope(row: Quantity) {
  return [...new Set([row.scope, row.areaBasis].flatMap(value => {
    if (!value) return [];
    const label = scopeLabels[value] ?? (/[가-힣]/.test(value) ? value : null);
    return label ? [label] : [];
  }))].join(' · ');
}

export function isCatalogSupplySource(
  item: NonNullable<ProjectReview['assessment']>[string]['sources'][number],
  snapshot: CatalogRecord['source_snapshot'],
  overviewUrl: string,
) {
  const edition = snapshot.edition_id ?? `molit:15160169:${snapshot.sha256}`;
  return item.source_record_id === '공급 예정 세대수' && item.source_version === edition &&
    (item.source_sha256 === snapshot.sha256 || (!item.source_sha256 && edition === `molit:15160169:${snapshot.sha256}`)) &&
    atlasSourceUrl(item.source_url) === atlasSourceUrl(overviewUrl) && !!atlasSourceUrl(overviewUrl) &&
    item.reference_date === snapshot.reference_date && !item.parcel_edition &&
    (!item.relationship || item.relationship === 'observed');
}

export function atlasQuantities(project: ProjectReview, additional: ProjectReview[], supply?: {
  value: number; date?: string | null; url: string | null; edition?: string | null; hash?: string | null;
  catalogId: string; regionalRecordId?: string;
}) {
  const rows: Quantity[] = [];
  for (const item of project.observations ?? []) {
    if (item.verification !== 'reviewed' || !['observed', 'approved_plan', 'published_plan'].includes(item.kind) ||
        !['development_plan', 'post_development_buildings'].includes(item.field)) continue;
    const known = legacyQuantities[item.label];
    const area = item.unit === '㎡' && item.label.includes('면적');
    if (!known && !area) continue;
    rows.push({ ...known, group: known?.group ?? 'area', label: item.label, value: item.value, unit: item.unit,
      date: item.reference_date, url: evidenceUrl(item.source_url), edition: item.edition, hash: item.source_sha256,
      scope: item.scope, areaBasis: item.area_basis, record: item.document_id,
      classification: item.classification, latest: item.is_latest_valid, history: historical(item.classification, item.is_latest_valid),
      note: [
        item.kind === 'approved_plan' ? '인가 계획' : item.kind === 'published_plan' ? '공고 계획' : '기록 수치',
        readableAtlasSource(item.limitation_detail),
      ].filter(Boolean).join(' · ') });
  }
  for (const item of project.spatial) {
    const known = quantities[item.field ?? ''] ?? legacyQuantities[item.label];
    if (!known || item.status !== 'observed') continue;
    const row: Quantity = { ...known, value: item.value, unit: item.unit, date: item.date, url: evidenceUrl(item.url),
      edition: item.version, hash: item.sha256, areaBasis: item.area_basis,
      classification: item.classification, latest: item.is_latest_valid, history: historical(item.classification, item.is_latest_valid),
      note: '문서 기록' };
    // The spatial projection drops observation scope. Require one unambiguous source match.
    const matches = rows.filter(existing => existing.label === row.label && existing.unit === row.unit &&
      Number(existing.value) === Number(row.value) && existing.url && atlasSourceUrl(existing.url) === atlasSourceUrl(row.url) &&
      existing.date === row.date && existing.edition === row.edition && Boolean(row.hash && existing.hash === row.hash) &&
      (existing.classification ?? null) === (row.classification ?? null) && (existing.latest ?? null) === (row.latest ?? null) &&
      (!row.areaBasis || (existing.areaBasis ?? existing.scope) === row.areaBasis));
    if (matches.length === 1) continue;
    rows.push(row);
  }
  for (const item of [project, ...additional]) {
    const evidence = item.regional_evidence;
    if (!evidence) continue;
    for (const [key, field] of Object.entries(evidence.fields)) {
      if (!['households', 'area_m2', 'bcr_percent', 'far_percent'].includes(key) || field.value == null ||
          !['observed','explicit_zero','ambiguous'].includes(field.status)) continue;
      const label = regionalSemantics[field.semantic ?? ''] ??
        ({ households: '공급 세대수', area_m2: '면적', bcr_percent: '건폐율', far_percent: '용적률' }[key] ?? '기록 수치');
      const unit = ({ m2: '㎡', households: '세대', percent: '%' } as Record<string, string>)[field.unit ?? ''];
      if (!unit || !/^-?\d+(\.\d+)?$/.test(field.value)) continue;
      const hash = typeof evidence.source.source_sha256 === 'string' ? evidence.source.source_sha256 : null;
      const classification = typeof field.classification === 'string' ? field.classification : null;
      const latest = typeof field.is_latest_valid === 'boolean' ? field.is_latest_valid : null;
      // A regional value may repeat the overview only when both came from the same regional record.
      if (key === 'households' && supply?.regionalRecordId && evidence.catalog_id === supply.catalogId &&
          evidence.record_id === supply.regionalRecordId && field.status !== 'ambiguous' &&
          ['planned_supply', 'planned_supply_total'].includes(field.semantic ?? '') &&
          field.semantic === project.regional_evidence?.fields.households?.semantic && !classification && latest !== false &&
          Number(field.value) === supply.value && supply.url && atlasSourceUrl(evidence.source.source_url) === supply.url &&
          evidence.source.reference_date === supply.date && evidence.source.edition === supply.edition && hash && hash === supply.hash) continue;
      rows.push({ label, group: key === 'households' ? 'supply' : 'area', value: field.value, unit,
        date: evidence.source.reference_date, url: evidenceUrl(evidence.source.source_url), edition: evidence.source.edition,
        hash, record: evidence.record_id, scope: field.semantic, classification, latest,
        history: historical(classification, latest), note: field.status === 'ambiguous' ? '의미 확인 필요' : '지역 자료 기록' });
    }
  }
  const seen = new Set<string>();
  const unique = rows.filter(row => {
    if (!/^-?\d+(\.\d+)?$/.test(String(row.value))) return false;
    const key = JSON.stringify([row.label, row.value, row.unit, atlasSourceUrl(row.url), row.edition, row.date, row.hash,
      row.record, row.scope, row.areaBasis, row.classification, row.latest, row.note]);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  return unique.map(row => {
    const scope = quantityScope(row);
    const ambiguous = unique.some(other => other.group === row.group && other.label === row.label &&
      ((other.scope ?? null) !== (row.scope ?? null) || (other.areaBasis ?? null) !== (row.areaBasis ?? null)));
    if (!ambiguous || (scope && [row.label, row.note].some(text => text.includes(scope)))) return row;
    return { ...row, note: [row.note, scope || '관측 범위 미확인'].filter(Boolean).join(' · ') };
  }).sort((a, b) => Number(Boolean(a.history)) - Number(Boolean(b.history)) || (b.date ?? '').localeCompare(a.date ?? ''));
}

type DocumentGroup = 'approval' | 'construction' | 'finance';
type DocumentRecord = {
  group: DocumentGroup; id: string; edition: string; hash?: string | null; date?: string | null; url: string | null;
  kind: string; scope?: string | null; title: string; notes: string[]; links?: string[];
};

export function atlasDocuments(project: ProjectReview) {
  const documents = new Map<string, DocumentRecord>();
  const add = (row: DocumentRecord) => {
    const key = JSON.stringify([row.group, row.id, atlasSourceUrl(row.url), row.edition, row.hash ?? null, row.date ?? null, row.kind, row.scope ?? null]);
    const same = documents.get(key);
    if (same) {
      same.notes = [...new Set([...same.notes, ...row.notes])];
      same.links = [...new Set([...(same.links ?? []), ...(row.links ?? [])])];
    } else documents.set(key, { ...row });
  };
  for (const item of project.notices ?? []) {
    add({ group: 'approval', id: item.document_id, edition: item.edition, date: item.published_on ?? item.reference_date,
      hash: item.source_sha256, url: evidenceUrl(item.source_url), kind: '고시',
      title: readableAtlasSource(item.document_id) ?? '인허가 고시',
      notes: [item.authority, item.status === 'original_obtained' ? '원문 확보' : '내용 미확인'] });
  }
  for (const item of project.external_evidence?.approvals ?? []) {
    const url = evidenceUrl(item.source_url);
    const date = item.publication_date ?? item.reference_date;
    const isReferenceProjection = item.edition.startsWith('review:administrative_context:') &&
      (item.status === 'observed_notice_reference' || item.event_type === 'nonpublic_amendment_metadata') &&
      Boolean(project.official_project_id && item.official_project_id === project.official_project_id) &&
      !['candidate', 'ambiguous', 'conflicting'].includes(item.relationship ?? '');
    // The retained administrative packet can cite the same document through an attachment URL.
    // Require a reviewed projection and the same document identifier, date and content hash.
    const match = isReferenceProjection ? [...documents.values()].find(doc =>
      doc.group === 'approval' && doc.kind === '고시' && doc.id === item.document_id &&
      doc.date === date && Boolean(doc.hash && doc.hash === item.source_sha256) &&
      (item.status === 'observed_notice_reference' || atlasSourceUrl(doc.url) === atlasSourceUrl(url))) : undefined;
    const links = (item.source_refs ?? []).flatMap(ref => {
      const href = evidenceUrl(ref.source_url);
      return ref.method === 'GET' && href && atlasSourceUrl(href) !== atlasSourceUrl(url) ? [href] : [];
    });
    if (match) {
      add({ ...match, notes: item.event_type === 'nonpublic_amendment_metadata'
        ? ['후속 변경 기록 · 내용 미확인'] : [],
        links: [...links, ...(url && atlasSourceUrl(url) !== atlasSourceUrl(match.url) ? [url] : [])] });
      continue;
    }
    add({ group: 'approval', id: item.document_id, edition: item.edition, date, hash: item.source_sha256, url,
      kind: item.event_type ?? item.status, scope: JSON.stringify([item.relationship, item.official_project_id]),
      title: readableAtlasSource(item.document_id) ?? '인허가 참고 기록', notes: [
        item.authority ?? '', '공식 인가 내용 별도 확인', relationshipLabel(item.relationship),
      ], links });

  }
  for (const item of project.external_evidence?.contracts ?? []) {
    const observation = item.observation;
    const backlog = observation.scope === 'issuer_reported_order_book_not_full_project_budget';
    const amounts = ({ disclosed_amount_krw: '공시액', attributable_amount_krw: '시공사 귀속액',
      derived_total_amount_krw: '역산 전체 계약액(참고)', basic_contract_krw: '기본도급액',
      completed_construction_amount_krw: '완성공사액', remaining_contract_krw: '계약잔액' });
    add({ group: 'construction', id: item.receipt_no ?? item.record_id, edition: item.edition, date: item.publication_date,
      hash: item.source_sha256, url: evidenceUrl(observation.source_url ?? observation.public_disclosure_url),
      kind: backlog ? '수주상황 공시' : '시공·도급 공시', scope: JSON.stringify([observation.scope, observation.contract_scope, item.relationship]),
      title: [readableAtlasSource(observation.disclosure_title ?? observation.report_name) ??
        (backlog ? '수주상황 공시' : '시공·도급 공시'), readableAtlasSource(item.issuer)].filter(Boolean).join(' · '),
      notes: [backlog ? '시공사 수주상황 범위' : '', item.status === 'derived_report_only' ? '공시 요약' : relationshipLabel(item.relationship),
        typeof observation.classification === 'string' ? historical(observation.classification) ?? '' : '',
        ...Object.entries(amounts).flatMap(([key, label]) => typeof observation[key] === 'string' || typeof observation[key] === 'number'
          ? [label + ' ' + atlasNumber(observation[key]) + '원'] : []),
        observation.vat_basis ? 'VAT ' + vatLabel(observation.vat_basis) : '',
        typeof observation.participation_ratio === 'number' || typeof observation.participation_ratio === 'string'
          ? '참여 비율 ' + observation.participation_ratio : ''],
    });
  }
  for (const item of project.observations ?? []) {
    if (!['construction_contract', 'construction_cost_amendment'].includes(item.field)) continue;
    const kind = item.field === 'construction_cost_amendment' ? '도급 계약 변경 기록' : '도급 계약 기록';
    add({ group: 'construction', id: item.document_id, edition: item.edition, date: item.published_on ?? item.reference_date,
      hash: item.source_sha256, url: evidenceUrl(item.source_url), kind, scope: item.scope,
      title: kind, notes: [item.label + ' ' + atlasNumber(item.value) + ' ' + item.unit,
        item.vat_basis ? 'VAT ' + vatLabel(item.vat_basis) : '', item.participation_pct != null ? '시공사 지분 ' + item.participation_pct + '%' : '',
        historical(item.classification, item.is_latest_valid) ?? '', item.limitation_detail ?? '',
        item.decision_date ? '의결일 ' + item.decision_date : ''] });
  }
  for (const item of project.identification?.relationships ?? []) {
    if (!item.dataset.startsWith('pf:') || item.status === 'missing') continue;
    const obs = asRecord(item.observation);
    const provenance = asRecord(item.provenance);
    const url = evidenceUrl(provenance.source_url ?? obs.source_url ?? item.source_url);
    const date = [obs.as_of_date, obs.publication_date, provenance.reference_date, item.reference_date].find(value => typeof value === 'string') as string | undefined;
    const title = [obs.disclosure_title, obs.report_name, obs.report_nm, provenance.report_name, item.title].map(readableAtlasSource).find(Boolean);
    const kind = readableAtlasSource(obs.document_type) ?? 'PF 관련 공시';
    add({ group: 'finance', id: typeof item.receipt_no === 'string' ? item.receipt_no : item.record_id, edition: item.edition,
      kind, scope: JSON.stringify([item.dataset, item.status]), date, url, title: title ?? kind,
      notes: [relationshipLabel(item.status), '금융 약정 별도 확인'] });
  }
  for (const source of project.assessment?.finance?.sources ?? []) {
    const url = evidenceUrl(source.source_url);
    if (!url && !readableAtlasSource(source.source_record_id)) continue;
    if ((project.external_evidence?.contracts ?? []).some(item =>
      item.record_id === source.source_record_id && item.edition === source.source_version &&
      item.publication_date === source.reference_date && item.source_sha256 === source.source_sha256 &&
      atlasSourceUrl(item.observation.source_url) === atlasSourceUrl(url))) continue;
    const label = readableAtlasSource(source.source_record_id) ?? '금융 참고 자료';
    if ([...documents.values()].some(doc => doc.id === source.source_record_id &&
      doc.edition === source.source_version && doc.date === source.reference_date && atlasSourceUrl(doc.url) === atlasSourceUrl(url) &&
      (doc.hash ?? null) === (source.source_sha256 ?? null))) continue;
    add({ group: 'finance', id: source.source_record_id ?? source.source_id ?? '', edition: source.source_version ?? '',
      hash: source.source_sha256, kind: '금융 참고', scope: source.relationship, date: source.reference_date, url, title: label,
      notes: [relationshipLabel(source.relationship), '금융 약정 별도 확인'] });
  }
  const schedule = project.published_sale_schedule;
  if (schedule) {
    const url = evidenceUrl(schedule.source_ref);
    if (url) add({ group: 'finance', id: '최초 분양공고', edition: '', kind: '분양공고', date: schedule.reference_date,
      url, title: '최초 분양공고', notes: ['공고 일정 · 실제 수납 별도 확인'] });
  }
  return [...documents.values()].sort((a,b) => (b.date ?? '').localeCompare(a.date ?? ''));
}

function vatLabel(value: unknown) {
  return value === 'included' ? '포함' : value === 'excluded' ? '별도' : '미확인';
}

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? value as Record<string, unknown> : {};
}
