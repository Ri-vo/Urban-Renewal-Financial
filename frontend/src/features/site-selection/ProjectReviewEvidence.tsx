import { useState } from 'react';
import { CvModal } from '../../shared/ui/CvModal';
import { appliedPlanQuantities, planFootprint, quantityRows } from '../spatial-studio/studio-model';
import { z } from 'zod';
import type { ProjectReview, Session } from '../../contracts';
import { evidenceUrl } from '../evidence/evidence-reader';
import { RegionalEvidence } from '../evidence/RegionalEvidence';
import { reasonLabel } from '../screening/evidence-copy';

const status = { observed: '기록', derived: '산출', estimate: '계획 추계' };
const saleRows = z.array(z.object({ row_id: z.string(), type_id: z.string(),
  floor: z.string(), units: z.number(), price_krw: z.number() }));
const display = (value: number | string) => /^\d+(?:\.\d+)?$/.test(String(value))
  ? Number(value).toLocaleString('ko-KR', { maximumFractionDigits: 4 }) : value;

const assessmentLabels: Record<string, string> = {
  catalog: '카탈로그', identity: '사업지 연결', spatial: '공간', planning: '개발 계획',
  approval: '인가·고시', legal: '법적 검토 자료', construction: '공사비·도급', finance: '금융', pf: 'PF 공시', market: '시장',
};
const assessmentStatus = { verified: '출처 범위에서 확인', observed: '기록 있음', reference: '참고 자료 있음',
  queryable: '지역 기준 조회 가능', missing: '연결 자료 없음', unavailable: '조회 불가' };
const assessmentCoverage: Record<string, string> = {
  partial: '일부 자료 조회 실패', catalog_row: '카탈로그 해당 행', record_scope: '문서 기록 범위', reviewed_project: '검토된 사업 연결',
  candidate_records: '후보 범위', reference_records: '참고 기록 범위', linked_records: '연결 자료 범위',
  coverage_checked_on_query: '시장 자료 범위는 분석 시 확인', unchecked: '범위 미조회',
  source_scoped_identity: '선택한 목록 행과 기관 사업 기록의 연결',
};

export function ProjectEvidenceStatus({ project, axes }: { project: ProjectReview; axes?: string[] }) {
  if (!project.assessment) return null;
  const assessments = Object.entries(project.assessment).filter(([key]) => !axes || axes.includes(key));
  // 12/07 · 출처 없이 상태·사유·범위가 같은 항목(예: 공사비·금융·PF 모두 '연결 자료 없음')은 한 줄로 묶는다.
  const signature = ([, row]: typeof assessments[number]) => row.sources.length ? null : [row.status, row.reason, row.coverage, row.count].join('|');
  const merged: { keys: string[]; row: typeof assessments[number][1] }[] = [];
  for (const entry of assessments) {
    const same = signature(entry) && merged.find(group => !group.row.sources.length && signature([group.keys[0], group.row]) === signature(entry));
    if (same) same.keys.push(entry[0]); else merged.push({ keys: [entry[0]], row: entry[1] });
  }
  return <dl className="cv-project-facts">{merged.map(({ keys, row }) => {
    const key = keys.join('-');
    const dates = [...new Set(row.sources.map(source => source.reference_date).filter(Boolean))].sort();
    return <div key={key} className={keys.length > 1 ? 'cv-project-facts-merged' : undefined}><dt>{keys.map(item => assessmentLabels[item] ?? item).join(' · ')}</dt>
      <dd><strong>{assessmentStatus[row.status]}</strong> · {reasonLabel(row.reason)}
        {row.count !== null && <> · {row.count.toLocaleString('ko-KR')}건</>}
        <p>{assessmentCoverage[row.coverage]}{dates.length > 0 && <> · 기준 {dates.join(', ')}</>}</p>
        {row.sources.length > 0 && <details><summary>출처와 판본</summary>
          <ul>{row.sources.map((source, index) => {
            const label = source.source_record_id ?? source.source_id ?? '원천 자료';
            const url = evidenceUrl(source.source_url);
            return <li key={index}>{url ? <a href={url} target="_blank" rel="noopener noreferrer">{label}</a> : label}
              {source.relationship && <> · 관계 {({ verified: '검증', supported: '근거 연결', candidate: '후보', ambiguous: '복수 후보', conflicting: '충돌' } as Record<string, string>)[source.relationship] ?? source.relationship}</>}
              {source.source_version && <> · {source.source_version}</>}
              {source.reference_date && <> · {source.reference_date}</>}</li>;
          })}</ul></details>}
      </dd></div>;
  })}</dl>;
}

function parseJsonNote(note: unknown): Record<string, unknown> | null {
  if (typeof note !== 'string' || !note.trim().startsWith('{')) return null;
  try {
    const parsed = JSON.parse(note);
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed as Record<string, unknown> : null;
  } catch {
    return null;
  }
}

function isExcludedEvidenceRow(
  row: {
    status?: string;
    url?: string;
    value?: string | number;
    unit?: string;
    classification?: string | null;
    is_latest_valid?: boolean | null;
  },
  project?: ProjectReview,
): boolean {
  if (row.status === 'estimate') return true;
  if (
    row.classification === 'prior' ||
    row.classification === 'termination' ||
    row.classification === 'superseded' ||
    row.is_latest_valid === false
  ) {
    return true;
  }
  const obsMatch = (project?.observations ?? []).find(obs =>
    obs.source_url === row.url &&
    obs.unit === row.unit &&
    String(obs.value).trim() === String(row.value).trim(),
  );
  return Boolean(
    obsMatch &&
    (obsMatch.classification === 'prior' ||
      obsMatch.classification === 'termination' ||
      obsMatch.classification === 'superseded' ||
      obsMatch.is_latest_valid === false),
  );
}

const CONSTRUCTION_COST_FIELDS = new Set(['construction_contract', 'construction_cost_amendment']);
const USER_INPUT_CONSTRUCTION_REFS = new Set(['user-input-construction', 'user-confirmed-construction', 'catalog-only']);
const USER_INPUT_SALE_REFS = new Set(['user-input-general-sale', 'user-market-assumption', 'catalog-only']);

function documentIdentityMatches(
  row: { version?: string; url?: string },
  noteObj: Record<string, unknown> | null,
): boolean {
  const edition = typeof noteObj?.edition === 'string' && noteObj.edition ? noteObj.edition : null;
  const version = typeof noteObj?.version === 'string' && noteObj.version ? noteObj.version : null;
  const docId = typeof noteObj?.document_id === 'string' && noteObj.document_id ? noteObj.document_id : null;
  const candidates = [edition, version, docId].filter((v): v is string => Boolean(v));
  if (candidates.length === 0) return true;
  if (candidates.some(id => row.version === id)) return true;
  if (docId) {
    const tokens = docId.split(/\s*\+\s*/).map(t => t.trim()).filter(t => t.length >= 6);
    if (tokens.some(token => Boolean(row.url && row.url.includes(token)))) return true;
  }
  return false;
}

export function isFinanceEvidenceApplied(
  row: ProjectReview['finance'][number],
  session?: Session | null,
  project?: ProjectReview,
): boolean {
  if (!session) return Boolean(row.applied);
  const resolvedProject = project ?? session.view.source.project_review;
  if (isExcludedEvidenceRow(row, resolvedProject)) return false;

  const req = session.view.request as Record<string, any>;
  const p33 = req.p33_construction_total as {
    value?: string | number; source_ref?: string; as_of?: string; status?: string; note?: string;
  } | null | undefined;
  const baseConstruction = req.budget?.base_evidence?.construction as {
    status?: string; source_ref?: string; as_of?: string; note?: string;
  } | undefined;
  const benchMeta = req.construction_benchmark as {
    cost?: unknown;
    duration?: { classification?: string; source_ref?: string; as_of?: string; adopted_months?: number; document_id?: string };
  } | undefined;

  if (CONSTRUCTION_COST_FIELDS.has(row.field ?? '')) {
    if (row.unit === '원') {
      if (!p33 || req.scenario?.construction_rate_krw_m2 != null) return false;
      if (!p33.source_ref || USER_INPUT_CONSTRUCTION_REFS.has(p33.source_ref) || p33.status === 'unknown') {
        return false;
      }
      const noteObj = parseJsonNote(p33.note ?? baseConstruction?.note);
      if (noteObj?.field && row.field && String(noteObj.field) !== row.field) return false;
      return (
        Number(row.value) === Number(p33.value) &&
        row.url === p33.source_ref &&
        (!p33.as_of || row.date === p33.as_of) &&
        documentIdentityMatches(row, noteObj)
      );
    }
    if (row.unit === '원/평' || row.unit === '원/㎡') {
      if (p33 || req.scenario?.construction_rate_krw_m2 == null || benchMeta?.cost) return false;
      const srcRef = baseConstruction?.source_ref;
      if (!srcRef || USER_INPUT_CONSTRUCTION_REFS.has(srcRef) || srcRef.startsWith('urf-r3-consolidated-lookup-rules-v1:')) {
        return false;
      }
      const noteObj = parseJsonNote(baseConstruction?.note);
      if (noteObj?.field && row.field && String(noteObj.field) !== row.field) return false;
      const num = Number(row.value);
      const converted = row.unit === '원/평' && Number.isFinite(num) ? num * 0.3025 : num;
      const rate = Number(req.scenario.construction_rate_krw_m2);
      return (
        srcRef === row.url &&
        (!baseConstruction?.as_of || row.date === baseConstruction.as_of) &&
        documentIdentityMatches(row, noteObj) &&
        (noteObj?.original_value == null || String(row.value).trim() === String(noteObj.original_value).trim()) &&
        Number.isFinite(converted) &&
        Number.isFinite(rate) &&
        Math.abs(converted - rate) <= 0.01
      );
    }
    return false;
  }

  if (row.field === 'construction_period_months') {
    const dur = benchMeta?.duration;
    if (!dur || dur.classification !== 'direct_contract_evidence') return false;
    return (
      (row.unit === '개월' || row.unit === 'months') &&
      dur.source_ref === row.url &&
      (!dur.as_of || row.date === dur.as_of) &&
      (!dur.document_id || row.version === dur.document_id) &&
      Number(row.value) === Number(dur.adopted_months)
    );
  }

  if (row.field === 'general_sale_nominal_total' || (row.status === 'derived' && row.unit === '원' && row.applied)) {
    const baseGs = req.budget?.base_evidence?.general_sale as { status?: string; source_ref?: string; as_of?: string } | undefined;
    const rows = req.scenario?.price_rows as Array<{ units?: number | null; price_krw?: number | null }> | undefined;
    if (!baseGs || (baseGs.status !== 'observed' && baseGs.status !== 'derived')) return false;
    if (!baseGs.source_ref || USER_INPUT_SALE_REFS.has(baseGs.source_ref)) return false;
    if (req.p32_price_adoptions && Object.keys(req.p32_price_adoptions).length > 0) return false;
    if (!Array.isArray(rows) || rows.length === 0) return false;
    if (baseGs.source_ref !== row.url || (baseGs.as_of && row.date !== baseGs.as_of)) return false;
    if (rows.some(r => typeof r.units !== 'number' || typeof r.price_krw !== 'number')) return false;
    const totalAmount = rows.reduce((sum, r) => sum + (r.units as number) * (r.price_krw as number), 0);
    const totalSaleUnits = rows.reduce((sum, r) => sum + (r.units as number), 0);
    const planSaleUnits = req.plan?.allocations?.general_sale;
    return (
      totalAmount === Number(row.value) &&
      (planSaleUnits == null || totalSaleUnits === Number(planSaleUnits))
    );
  }
  return false;
}

export function isSpatialEvidenceApplied(row: ProjectReview['spatial'][number], session?: Session | null): boolean {
  if (!session) return Boolean(row.applied);
  if (isExcludedEvidenceRow(row, session.view.source.project_review)) return false;
  if (!row.field) return false;
  const plan = session.view.request.plan as Record<string, any>;
  const evidenceIds = Array.isArray(plan.evidence_ids) ? (plan.evidence_ids as unknown[]).filter(v => typeof v === 'string') : [];
  const sourceLinked = evidenceIds.length === 0 || evidenceIds.includes(row.version) || (row.sha256 ? evidenceIds.includes(row.sha256) : false);
  if (!sourceLinked) return false;

  if (row.field === 'gross_floor_area_m2') {
    const gfa = plan.areas?.observed_total_gfa_m2;
    return (
      plan.construction_basis === 'total_gfa_m2' &&
      plan.construction_basis_area_m2 == null &&
      gfa != null &&
      Number(gfa) === Number(row.value)
    );
  }
  if (row.field === 'site_area_m2') return plan.areas?.legal_site_area_m2 != null && Number(plan.areas.legal_site_area_m2) === Number(row.value);
  if (row.field === 'building_footprint_m2') return plan.areas?.building_footprint_m2 != null && Number(plan.areas.building_footprint_m2) === Number(row.value);
  if (row.field === 'total_units') return plan.total_units != null && Number(plan.total_units) === Number(row.value);
  if (row.field === 'general_sale_units') return plan.allocations?.general_sale != null && Number(plan.allocations.general_sale) === Number(row.value);
  if (row.field === 'rental_units') return plan.allocations?.rental != null && Number(plan.allocations.rental) === Number(row.value);
  if (row.field === 'member_units_including_reserved') return plan.allocations?.member_including_reserved != null && Number(plan.allocations.member_including_reserved) === Number(row.value);
  return false;
}

export function ProjectReviewEvidence({ project, page, session }: {
  project: ProjectReview; page: 'screening' | 'finance'; session?: Session | null;
}) {
  const identityUrl = !project.identity_conflict && evidenceUrl(project.identity_url ?? project.registry_identity?.source_url);
  if (page === 'screening') return <section className="cv-surface peak-stack" aria-label="사업지 검토 자료">
    <h3 className="cv-h2">사업지 검토 자료</h3>
    <p>{identityUrl ? <a href={identityUrl} target="_blank" rel="noopener noreferrer">공식 사업지 기록</a>
      : project.identity_conflict ? '공식 사업 식별 자료 충돌' : '공식 사업지 기록 미확인'} · 카탈로그 기준일 {project.catalog_date ?? '미제공'}</p>
    <p>공식 필지 소속, 현재 인가 내용과 금융 약정은 별도 확인이 필요합니다.</p>
    <RegionalEvidence project={project} session={session} />
    <ProjectEvidenceStatus project={project} />
  </section>;
  const rows = project.finance;
  const prices = saleRows.safeParse(session?.view.request.scenario.price_rows).data;
  return <section className="cv-surface cv-atlas-detail peak-stack" aria-label="사업지 금융 근거">
    <h3 className="cv-h2">사업지 금융 근거</h3>
    <p>공고 가격, 계약 공시와 계획 추계는 해당 문서의 범위를 표시합니다. 실제 수납, 총사업비와 차입 약정은 미확인입니다.</p>
    <ProjectEvidenceStatus project={project} axes={['finance', 'construction', 'pf']} />
    <RegionalEvidence project={project} session={session} />
    {rows.length === 0 && <p>연결된 상세 문서 수치가 없습니다.</p>}
    <dl className="cv-project-facts">{rows.map(row => <div key={row.label}>
      <dt>{row.label}</dt><dd><strong>{display(row.value)}{row.unit && ' ' + row.unit}</strong>
        <span>{status[row.status]} · {isFinanceEvidenceApplied(row, session, project) ? (session ? '현재 적용' : '초기 입력') : '참고'} · {evidenceUrl(row.url) ? <a href={evidenceUrl(row.url)!} target="_blank" rel="noopener noreferrer">{row.version}</a> : row.version} · {row.date}</span></dd>
    </div>)}</dl>
    {!!prices?.length && <details><summary>최초 분양공고 · 주택형 및 층별 가격</summary>
      <table className="cv-table"><thead><tr><th>주택형</th><th>층</th><th>세대수</th><th>공고 가격 (원)</th></tr></thead>
        <tbody>{prices.map(row => <tr key={row.row_id}><th scope="row">{row.type_id}</th>
          <td>{row.floor}</td><td>{row.units}</td><td>{display(row.price_krw)}</td></tr>)}</tbody>
      </table>
    </details>}
  </section>;
}

const primaryPlanValues = z.object({
  total_units: z.int().nonnegative().nullish(),
  allocations: z.object({ general_sale: z.int().nonnegative().nullish() }).nullish(),
  areas: z.object({ observed_total_gfa_m2: z.string().nullish() }).nullish(),
  construction_basis_area_m2: z.union([z.string(), z.number()]).nullish(),
});

export function DevelopmentPlanEvidence({ project, session, siteName, loading, canEditFootprint }: {
  project: ProjectReview; session: Session; siteName: string; loading: boolean; canEditFootprint: boolean;
}) {
  const [open, setOpen] = useState(false);
  const { request, source_state: sourceState } = session.view;
  const plan = request.plan;
  const catalog = project.basic_information;
  const catalogRaw = catalog?.fields['공급 예정 세대수'];
  const catalogUnits = catalogRaw != null && /^\d+$/.test(catalogRaw) ? catalogRaw : null;
  const catalogDate = catalog?.reference_date ?? project.catalog_date;
  const catalogUrl = evidenceUrl(catalog?.source_url);
  const values = primaryPlanValues.safeParse(plan).data;
  const total = values?.total_units;
  const footprint = planFootprint(request);
  const computed = appliedPlanQuantities(null, session, false);
  const current = {
    total_units: total ?? catalogUnits,
    general_sale_units: values?.allocations?.general_sale,
    building_footprint_m2: footprint,
    total_gfa_m2: values?.areas?.observed_total_gfa_m2,
    construction_basis_area_m2: values?.construction_basis_area_m2,
  };
  const missing = quantityRows.filter(([key]) => key in current &&
    current[key as keyof typeof current] == null && computed.find(row => row.key === key)?.b == null);
  const sourceEditions = [...new Set([catalog?.catalog_edition, plan.source_version].filter(Boolean))];
  const approvals = project.external_evidence?.approvals ?? [];
  const notices = project.notices ?? [];
  const hasApproval = approvals.length > 0 || notices.length > 0;
  const approvalFailed = project.external_evidence?.approval_state === 'unavailable';
  const sourceFailed = ['auth_error', 'timeout', 'malformed_response', 'source_failure'].includes(sourceState);
  const officialSupply = total != null && !project.identity_conflict ? project.spatial.find(row =>
    row.applied && row.status === 'observed' && row.unit === '세대' && Number(row.value) === total &&
    /^(총\s*세대수|전체\s*세대수|공급\s*세대수|공급 예정 세대수|건립\s*세대수)$/.test(row.label)) : undefined;
  const catalogApplied = catalogUnits !== null && plan.source_version === catalog?.catalog_edition && Number(catalogUnits) === total;
  const assumedSupply = total != null && plan.evidence_status === 'assumed' && !catalogApplied && !officialSupply;
  const supply = assumedSupply || officialSupply ? total : catalogUnits ?? total;
  const supplyStatus = assumedSupply ? '사용자 가정' : officialSupply ? '공식 문서 근거'
    : catalogUnits !== null ? '참고 수치' : '현재 개발안';
  const material = assumedSupply ? '현재 개발안 입력' : officialSupply ? '연결된 공식 문서'
    : catalogUnits !== null ? '사업지 카탈로그' : undefined;
  const materialDate = assumedSupply ? undefined : officialSupply?.date ?? catalogDate;
  const approvalLabel = project.identity_conflict ? '사업지 식별 자료가 서로 달라 확인이 필요합니다.'
    : hasApproval ? '연결된 문서가 있습니다. 현재 인허가 내용은 원문에서 확인해 주세요.'
    : approvalFailed ? '인허가 자료를 조회하지 못했습니다.'
    : '현재 연결된 자료로는 인허가 확정 여부를 확인할 수 없습니다.';
  const footprintAssumed = footprint !== null && plan.evidence_status === 'assumed' &&
    !(Array.isArray(plan.evidence_ids) && plan.evidence_ids.some(id => typeof id === 'string' && id.startsWith('planning-footprint|')));

  return <div className="cv-spatial-disclosure">
    <button type="button" className="cv-link-button" aria-haspopup="dialog" onClick={() => setOpen(true)}>개발안 근거</button>
    <CvModal open={open} onClose={() => setOpen(false)} title="개발안 근거" className="cv-plan-evidence">
      <p className="cv-plan-meta">{siteName} · 현재 개발안</p>
      {loading ? <p role="status">개발안 근거를 확인하고 있습니다.</p> : <>
        {sourceFailed && <p role="status">자료를 조회하지 못했습니다. 기존에 확인한 기록은 아래에서 볼 수 있습니다.</p>}
        {supply != null ? <section className="cv-plan-section" aria-label="공급 물량">
          <h3>공급 예정 세대수</h3>
          <p className="cv-plan-supply"><strong>{display(supply)}세대</strong><span>{supplyStatus}</span></p>
          {material && <p className="cv-plan-meta">{material}{!assumedSupply &&
            <> · {materialDate ? materialDate.replaceAll('-', '.') + ' 기준' : '기준일 미제공'}</>}</p>}
          <p>{assumedSupply ? '현재 검토에 입력한 가정입니다.' : officialSupply ? '문서에 기록된 시점의 수치입니다.'
            : catalogUnits === '0' ? '카탈로그에 0으로 기록되어 있으며 실제 공급 여부는 확인되지 않았습니다.'
            : catalogUnits !== null ? '개발안 검토에 참고할 수 있는 수치입니다.' : '현재 개발안에 기록된 수치입니다.'} {approvalLabel}</p>
        </section> : <p>{sourceFailed ? '공급 예정 세대수의 근거를 확인하지 못했습니다.'
          : '현재 연결된 자료에 공급 예정 세대수가 없습니다.'}</p>}
        {footprintAssumed && <p>건축면적 {display(footprint)}㎡ · 사용자 가정</p>}
        {!sourceFailed && missing.length > 0 && <section className="cv-plan-section">
          <h3>아직 확인되지 않은 물량</h3>
          <ul className="cv-plan-missing">{missing.map(([key, label]) => <li key={key}>{label}</li>)}</ul>
          {canEditFootprint && missing.some(([key]) => key === 'building_footprint_m2') &&
            <p className="cv-plan-meta">건축면적은 수정안 편집에서 가정값을 입력할 수 있습니다.</p>}
        </section>}
        <details className="cv-plan-details">
          <summary>자료 출처 자세히 보기</summary>
          <div className="cv-plan-section">
            <dl className="cv-plan-facts">
              {catalog && <>
                <dt>자료명</dt><dd>{catalogUrl ? <a href={catalogUrl} target="_blank" rel="noopener noreferrer">사업지 카탈로그 원문</a> : '사업지 카탈로그'}</dd>
                <dt>기준일</dt><dd>{catalogDate ? catalogDate.replaceAll('-', '.') : '미제공'}</dd>
                <dt>자료 성격</dt><dd>사업지 목록 · 개발안 검토용 참고 자료</dd>
                {catalogUnits !== null && (assumedSupply || officialSupply) &&
                  <><dt>공급 예정 세대수</dt><dd>{display(catalogUnits)}세대 · 참고 수치</dd></>}
                <dt>원천 기록</dt><dd>{project.catalog_id}</dd>
              </>}
              <dt>개발안 판본</dt><dd>{plan.version}</dd>
              <dt>자료 판본</dt><dd>{sourceEditions.join(' · ')}</dd>
              <dt>인허가 근거</dt><dd>{approvalLabel}</dd>
              {officialSupply && <>
                <dt>공식 자료명</dt><dd>{evidenceUrl(officialSupply.url) ?
                  <a href={officialSupply.url} target="_blank" rel="noopener noreferrer">{officialSupply.version}</a> : officialSupply.version}</dd>
                <dt>공식 자료 기준일</dt><dd>{officialSupply.date.replaceAll('-', '.')}</dd>
              </>}
            </dl>
            {project.vicinity && <p>카탈로그 지번 참고 · {project.vicinity}</p>}
            {hasApproval && <ul>{[...approvals, ...notices].map((item, index) => {
              const url = evidenceUrl(item.source_url);
              return <li key={index}>{url ? <a href={url} target="_blank" rel="noopener noreferrer">{item.document_id}</a> : item.document_id}
                {' · '}{item.edition} · {item.reference_date ?? '기준일 미제공'}</li>;
            })}</ul>}
            <ProjectEvidenceStatus project={project} axes={['spatial', 'planning']} />
            <RegionalEvidence project={project} session={session} />
            {project.spatial.length > 0 && <dl className="cv-project-facts">{project.spatial.map(row => <div key={row.label}>
              <dt>{row.label}</dt><dd><strong>{display(row.value)} {row.unit}</strong>
                <span>{status[row.status]} · {isSpatialEvidenceApplied(row, session) ? (session ? '현재 적용' : '초기 입력') : '참고'} · {evidenceUrl(row.url) ?
                  <a href={row.url} target="_blank" rel="noopener noreferrer">{row.version}</a> : row.version} · {row.date}</span></dd>
            </div>)}</dl>}
          </div>
        </details>
      </>}
    </CvModal>
  </div>;
}
