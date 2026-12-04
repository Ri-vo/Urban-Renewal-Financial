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
  return <dl className="cv-project-facts">{assessments.map(([key, row]) => {
    const dates = [...new Set(row.sources.map(source => source.reference_date).filter(Boolean))].sort();
    return <div key={key}><dt>{assessmentLabels[key] ?? key}</dt>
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

export function ProjectReviewEvidence({ project, page, session }: {
  project: ProjectReview; page: 'screening' | 'spatial' | 'finance'; session?: Session | null;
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
  const rows = project[page];
  const prices = page === 'finance' ? saleRows.safeParse(session?.view.request.scenario.price_rows).data : undefined;
  return <section className="cv-surface cv-atlas-detail peak-stack" aria-label={page === 'spatial' ? '개발안 출처' : '사업지 금융 근거'}>
    <h3 className="cv-h2">{page === 'spatial' ? '개발안 출처' : '사업지 금융 근거'}</h3>
    <p>{page === 'spatial' ? '초기 개발안에 연결된 값과 인허가 문서의 참고 수치를 확인할 수 있습니다.'
      : '공고 가격, 계약 공시와 계획 추계는 해당 문서의 범위를 표시합니다. 실제 수납, 총사업비와 차입 약정은 미확인입니다.'}</p>
    {page === 'spatial' && project.basic_information?.fields['공급 예정 세대수'] != null &&
      <p>카탈로그 참고값 · 공급 예정 {project.basic_information.fields['공급 예정 세대수']}세대 · {project.catalog_date}
        {evidenceUrl(project.basic_information.source_url) && <> · <a href={project.basic_information.source_url}
          target="_blank" rel="noopener noreferrer">카탈로그 원천</a></>}</p>}
    {page === 'spatial' && project.vicinity && <p>카탈로그 지번 참고 · {project.vicinity}</p>}
    <ProjectEvidenceStatus project={project} axes={page === 'spatial' ? ['spatial', 'planning'] : ['finance', 'construction', 'pf']} />
    <RegionalEvidence project={project} session={session} />
    {rows.length === 0 && <p>연결된 상세 문서 수치가 없습니다.</p>}
    <dl className="cv-project-facts">{rows.map(row => <div key={row.label}>
      <dt>{row.label}</dt><dd><strong>{display(row.value)}{row.unit && ' ' + row.unit}</strong>
        <span>{status[row.status]} · {row.applied ? '초기 입력' : '참고'} · {evidenceUrl(row.url) ? <a href={evidenceUrl(row.url)!} target="_blank" rel="noopener noreferrer">{row.version}</a> : row.version} · {row.date}</span></dd>
    </div>)}</dl>
    {!!prices?.length && <details><summary>최초 분양공고 · 주택형 및 층별 가격</summary>
      <table className="cv-table"><thead><tr><th>주택형</th><th>층</th><th>세대수</th><th>공고 가격 (원)</th></tr></thead>
        <tbody>{prices.map(row => <tr key={row.row_id}><th scope="row">{row.type_id}</th>
          <td>{row.floor}</td><td>{row.units}</td><td>{display(row.price_krw)}</td></tr>)}</tbody>
      </table>
    </details>}
  </section>;
}
