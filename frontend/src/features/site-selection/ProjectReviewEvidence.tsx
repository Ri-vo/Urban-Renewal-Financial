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
  if (page === 'screening') {
    const documents = new Map(project.spatial.filter(row => row.applied).map(row => [row.version, row]));
    return <section className="cv-surface cv-screening-band" aria-labelledby="screening-project-materials">
      <h3 id="screening-project-materials" className="cv-h2 cv-screening-inset">사업지 검토 자료</h3>
      <div className="cv-screening-grid">
        <div className="cv-screening-inset">
          <h4>열람 가능</h4>
          {documents.size ? <ul>{[...documents.values()].map(row => {
            const url = evidenceUrl(row.url);
            const title = row.version.includes('최초 입주자모집공고') ? '최초 분양공고'
              : project.key === 'gocheok4' ? '인가 물량' : '정비계획 총세대수·임대 세대수';
            return <li key={row.version}>
              <strong>{title}</strong>
              <span>{url ? <a href={url} target="_blank" rel="noopener noreferrer">{row.version}</a> : row.version} · {row.date}</span>
            </li>;
          })}</ul> : <p>연결된 초기 개발안 자료 미확인</p>}
        </div>
        <div className="cv-screening-inset">
          <h4>추가 확인 필요</h4>
          <ul>
            <li>공식 필지 소속 · 현재 인가 내용 · 금융 약정</li>
            <li>{project.key === 'gocheok4' ? '후속 변경 · 실제 계약 및 수납' : '일반분양 배분 · 현행 설계'}</li>
          </ul>
        </div>
        <div className="cv-screening-inset cv-screening-legal">
          <h4>법적 적용 미판정</h4>
          <span className="cv-badge cv-b-sand">전문가 검토 필요</span>
          <p className="cv-tech">자동 법적 판정 꺼짐 · 법적 상한 미확인</p>
        </div>
      </div>
    </section>;
  }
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
