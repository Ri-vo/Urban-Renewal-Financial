import { z } from 'zod';
import type { ProjectReview, Session } from '../../contracts';
import { evidenceUrl } from '../evidence/evidence-reader';

const status = { observed: '기록', derived: '산출', estimate: '계획 추계' };
const saleRows = z.array(z.object({ row_id: z.string(), type_id: z.string(),
  floor: z.string(), units: z.number(), price_krw: z.number() }));
const display = (value: number | string) => /^\d+(?:\.\d+)?$/.test(String(value))
  ? Number(value).toLocaleString('ko-KR', { maximumFractionDigits: 4 }) : value;

export function ProjectReviewEvidence({ project, page, session }: {
  project: ProjectReview; page: 'screening' | 'spatial' | 'finance'; session?: Session | null;
}) {
  const identityUrl = evidenceUrl(project.identity_url);
  if (page === 'screening') return <section className="cv-surface peak-stack" aria-label="사업지 검토 자료">
    <h3 className="cv-h2">사업지 검토 자료</h3>
    <p>{identityUrl ? <a href={identityUrl} target="_blank" rel="noopener noreferrer">공식 사업지 기록</a> : '공식 사업지 기록'} · 전국 카탈로그 기준일 {project.catalog_date}</p>
    <p>부분 자료로 검토 중입니다. 공식 필지 소속, 현재 인가 내용과 금융 약정은 별도 확인이 필요합니다.</p>
    <p>{project.key === 'gocheok4' ? '인가 물량과 최초 분양공고를 열람할 수 있습니다. 후속 변경과 실제 계약·수납은 확인이 필요합니다.'
      : '정비계획의 총세대수와 임대 세대수를 개발안에 연결했습니다. 일반분양 배분, 현행 설계와 금융 약정은 미확인입니다.'}</p>
  </section>;
  const rows = project[page];
  const prices = page === 'finance' ? saleRows.safeParse(session?.view.request.scenario.price_rows).data : undefined;
  return <section className="cv-surface cv-atlas-detail peak-stack" aria-label={page === 'spatial' ? '개발안 출처' : '사업지 금융 근거'}>
    <h3 className="cv-h2">{page === 'spatial' ? '개발안 출처' : '사업지 금융 근거'}</h3>
    <p>{page === 'spatial' ? '초기 개발안에 연결된 값과 인허가 문서의 참고 수치를 확인할 수 있습니다.'
      : '공고 가격, 계약 공시와 계획 추계는 해당 문서의 범위를 표시합니다. 실제 수납, 총사업비와 차입 약정은 미확인입니다.'}</p>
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
