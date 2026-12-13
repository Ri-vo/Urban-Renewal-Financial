import type { ProjectReview, Session } from '../../contracts';
import { evidenceUrl } from './evidence-reader';

const display = (value: number | string) => /^\d+(?:\.\d+)?$/.test(String(value))
  ? Number(value).toLocaleString('ko-KR', { maximumFractionDigits: 4 }) : value;

const regionalLabels: Record<string, string> = {
  area_m2: '면적', bcr_percent: '건폐율', far_percent: '용적률', households: '공급 세대수',
};
const regionalSemantics: Record<string, string> = {
  redevelopment_zone_area: '정비구역 면적', zone_or_site_area_unspecified: '구역·대지 범위 미확인',
  source_area_definition_unverified: '면적 정의 미확인', reference_far: '기준 용적률',
  new_build_far: '신축 용적률', project_implementation_households: '사업시행 세대수',
  planned_supply_total: '건립 계획 총합', planned_supply: '공급계획',
  source_households_definition_unverified: '세대수 정의 미확인',
};
const regionalStates: Record<string, string> = {
  observed: '공개 관측', explicit_zero: '원문 0 · 의미 미확인', missing: '결측',
  not_provided: '원천 미제공', ambiguous: '해석 보류', schema_missing: '원천 열 미확인',
};

export function RegionalEvidence({ project, session, compact = false, records = false, hideSource = false }: { project: ProjectReview; session?: Session | null; compact?: boolean; records?: boolean; hideSource?: boolean }) {
  const evidence = project.regional_evidence;
  if (!evidence) return null;
  const supply = evidence.assumptions.total_units;
  const far = evidence.assumptions.assumed_far_percent;
  const sourceUrl = evidenceUrl(evidence.source.source_url);
  if (records) return <section className="peak-reader-group" aria-label="사업 계획 기록">
    <div className="peak-reader-group-head">
      <strong>사업 계획 기록</strong>
      {!hideSource && <span className="peak-reader-muted">
        {sourceUrl && <a href={sourceUrl} target="_blank" rel="noopener noreferrer">원천 자료 ↗</a>}
        {sourceUrl && evidence.source.reference_date && ' · '}
        {evidence.source.reference_date?.replaceAll('-', '.')}
      </span>}
    </div>
    <table className="cv-table peak-reader-compact-table" aria-label="사업 계획 기록">
      <thead><tr><th scope="col">항목</th><th scope="col">기록 값</th></tr></thead>
      <tbody>{Object.entries(evidence.fields).map(([key, value]) => <tr key={key}>
        <th scope="row">{key === 'households' && (value.semantic === 'planned_supply_total' || value.semantic === 'planned_supply') ? '공급 예정 세대수' : regionalLabels[key] ?? key}</th>
        <td>{value.value == null ? '—' : <>
          <strong>{display(value.value)}{value.unit === 'm2' ? '㎡' : value.unit === 'percent' ? '%' : value.unit === 'households' ? '세대' : ''}</strong>
          {value.semantic && !['planned_supply_total', 'planned_supply'].includes(value.semantic) && <span className="peak-reader-muted"> · {regionalSemantics[value.semantic] ?? value.semantic}</span>}
          {value.status !== 'observed' && <span className="peak-reader-muted"> · {regionalStates[value.status] ?? value.status}</span>}
        </>}</td>
      </tr>)}</tbody>
    </table>
  </section>;
  if (compact) return <section className="pf-finance-reference-group" aria-label="사업 계획 기록"><div className="pf-finance-reference-head"><strong>사업 계획 기록</strong><span className="muted">{sourceUrl ? <a href={sourceUrl} target="_blank" rel="noopener noreferrer">원천 자료</a> : '원천 자료 —'}{' · '}{evidence.source.reference_date ?? '—'}</span></div>
    <dl className="pf-finance-reference-grid">{Object.entries(evidence.fields).map(([key, value]) => <div key={key}><dt>{regionalLabels[key] ?? key}</dt><dd>{value.value == null ? '—' : <>{display(value.value)} {value.unit === 'm2' ? '㎡' : value.unit === 'percent' ? '%' : value.unit === 'households' ? '세대' : ''}{value.semantic && <> · {regionalSemantics[value.semantic] ?? value.semantic}</>}{value.status !== 'observed' && <> · {regionalStates[value.status] ?? value.status}</>}</>}</dd></div>)}</dl></section>;
  const plan = session?.view.request.plan;
  const refs = Array.isArray(plan?.evidence_ids) && plan.evidence_status === 'assumed' ? plan.evidence_ids : [];
  return <details open><summary>지역 사업 관측과 출처</summary>
    <p>{sourceUrl ? <a href={sourceUrl}
      target="_blank" rel="noopener noreferrer">원천 자료</a> : '원천 링크 미제공'}
      {' · '}{evidence.source.reference_date ?? '기준일 미제공'} · 기록 {evidence.source.source_record} · {evidence.source.edition}</p>
    {supply && refs.includes(supply.evidence_id) && <p>공급 {supply.value.toLocaleString('ko-KR')}세대 · 사용자 선택 가정</p>}
    {far && refs.includes(far.evidence_id) && <p>신축 용적률 {far.value}% · 사용자 선택 가정</p>}
    <dl>{Object.entries(evidence.fields).map(([key, value]) => <div key={key}>
      <dt>{regionalLabels[key] ?? key}</dt>
      <dd>{value.value == null ? '—' : display(value.value)} {value.unit === 'm2' ? '㎡' :
        value.unit === 'percent' ? '%' : value.unit === 'households' ? '세대' : ''}
        {' · '}{regionalStates[value.status] ?? value.status}
        {value.semantic && <> · {regionalSemantics[value.semantic] ?? value.semantic}</>}
        {value.raw != null && <> · 원문 {String(value.raw)}</>}
        {(typeof value.source_column === 'number' || typeof value.source_column === 'string') &&
          <> · 원천 열 {value.source_column}</>}</dd>
    </div>)}</dl>
  </details>;
}
