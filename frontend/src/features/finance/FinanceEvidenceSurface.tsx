import { useState, type ReactNode } from 'react';
import type { ProjectReview, Session } from '../../contracts';
import { CvModal } from '../../shared/ui/CvModal';
import { evidenceUrl } from '../evidence/evidence-reader';
import { financeRows, financeStatus, financeValue, initialSaleEvidence, saleGroups, type FinanceRow } from './finance-evidence-model';

const title = '최초 분양공고 · 주택형 및 층별 가격';
const money = (value: number | null) => value === null ? '미확인' : value.toLocaleString('ko-KR');
const range = (value: number) => (value / 100_000_000).toLocaleString('ko-KR', { maximumFractionDigits: 3 });
export function InitialSaleDetails({ project, session }: { project: ProjectReview; session?: Session | null }) {
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState<string | null>(null);
  const { notice, original, rows } = initialSaleEvidence(project, session);
  const groups = saleGroups(rows);
  const selected = groups.some(group => group.type === filter) ? filter : null;
  const url = evidenceUrl(notice?.url);
  const total = notice ? financeValue(notice) : null;
  if (!rows.length && !notice) return null;
  return <>
    <div className="pf-evidence-sale-trigger"><span>{title}</span><button type="button" aria-haspopup="dialog"
      onClick={() => { setFilter(null); setOpen(true); }}>상세 보기 <span aria-hidden="true">›</span></button></div>
    <CvModal open={open} onClose={() => setOpen(false)} title={title} className="pf-initial-sale">
      <div className="pf-sale-meta"><span>{notice?.date.replaceAll('-', '.') ?? '기준일 미제공'} 최초 입주자모집공고 기준</span>
        {url ? <a href={url} target="_blank" rel="noopener noreferrer">공고 원문 보기 ↗</a> : <span>공고 원문 링크 미제공</span>}</div>
      <div className="pf-sale-total"><div><span>최초 공고 분양대금 합계</span><strong>{total?.value ?? '미확인'} <small>{total?.unit}</small></strong></div>
        <p>공고 가격 기준 산출액<br />실제 분양대금 수납액과 다름</p></div>
      {!original && <p role="status">공고 원본 가격행은 제공되지 않았습니다. 아래는 현재 검토 입력이며 공고 원본과 다를 수 있습니다.</p>}
      <div className="pf-sale-filter"><div role="group" aria-label="주택형 필터">
        <button type="button" aria-pressed={selected === null} onClick={() => setFilter(null)}>전체</button>
        {groups.map(group => <button type="button" key={group.type} aria-pressed={selected === group.type} onClick={() => setFilter(group.type)}>{group.type}</button>)}
      </div><span>{original ? '공고 가격' : '현재 입력 가격'} 단위: 원</span></div>
      <div className="pf-sale-scroll" tabIndex={0} role="region" aria-label="주택형별 공급가격">
        <table><caption className="sr-only">{original ? '최초 공고' : '현재 입력'} 주택형 및 층별 공급가격</caption>
          <colgroup><col style={{width:'22%'}} /><col style={{width:'30%'}} /><col style={{width:'10%'}} /><col style={{width:'38%'}} /></colgroup>
          <thead><tr><th scope="col">주택형</th><th scope="col">층</th><th scope="col">세대수</th><th scope="col">{original ? '공고 가격' : '현재 입력 가격'} (원)</th></tr></thead>
          {groups.filter(group => selected === null || group.type === selected).map(group => <tbody key={group.type}>
            <tr className="pf-sale-group"><th colSpan={4} scope="rowgroup"><span>{group.type}</span><span>{money(group.units)}세대 · {group.min === null || group.max === null ? '가격 미확인' : `${range(group.min)}~${range(group.max)}억원`}</span></th></tr>
            {group.prices.map((row, index) => <tr key={row.row_id + ':' + index}><td></td><th scope="row">{row.floor}</th><td>{money(row.units)}</td><td>{money(row.price_krw)}</td></tr>)}
          </tbody>)}
        </table>
        {!rows.length && <p>연결된 가격행이 없습니다.</p>}
      </div>
      <div className="pf-sale-footer"><span>최초 입주자모집공고 · 주택형 및 층별 공급가격</span><button type="button" onClick={() => setOpen(false)}>닫기</button></div>
    </CvModal>
  </>;
}

export function financeEvidenceEmpty(project: ProjectReview, session?: Session | null) {
  const sale = initialSaleEvidence(project, session);
  return !financeRows(project.finance).length && !sale.rows.length && !sale.notice;
}

export function FinanceEvidenceSurface({ project, session, isApplied, sources }: {
  project: ProjectReview; session?: Session | null; isApplied: (row: FinanceRow) => boolean; sources: ReactNode;
}) {
  const [sourceOpen, setSourceOpen] = useState(false);
  const rows = financeRows(project.finance);
  const applied = (row: FinanceRow) => isApplied(row) ? (session ? '현재 적용' : '초기 입력') : '참고';
  // 12/10 · 연결된 수치·공고 가격이 없으면 한 줄로 줄인다. 원천 조회 현황은 그대로 열 수 있다.
  if (financeEvidenceEmpty(project, session)) return <section className="cv-surface pf-evidence pf-evidence-empty" aria-label="사업지 금융 근거">
    <div className="pf-evidence-head"><p><strong>사업지 금융 근거</strong> · 연결된 상세 문서 수치가 없습니다.</p><button type="button" aria-expanded={sourceOpen} aria-label={sourceOpen ? "원천 자료 접기" : "원천 자료 보기"} title={sourceOpen ? "원천 자료 접기" : "원천 자료 보기"}
      onClick={() => setSourceOpen(value => !value)}><svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true" style={{verticalAlign:"middle", transform:sourceOpen ? "rotate(180deg)" : undefined}}><path d="m4 6 4 4 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg></button></div>
    <div hidden={!sourceOpen} className="pf-evidence-sources"><h4>원천 자료 및 조회 현황</h4>
      <p>아래 건수는 기존 조회의 기록 건수이며 고유 문서 수와 다를 수 있습니다.</p>{sources}
    </div>
  </section>;
  return <section className="cv-surface pf-evidence" aria-label="사업지 금융 근거">
    <div className="pf-evidence-head"><h3 className="cv-h2">사업지 금융 근거</h3><button type="button" aria-expanded={sourceOpen} aria-label={sourceOpen ? "원천 자료 접기" : "원천 자료 보기"} title={sourceOpen ? "원천 자료 접기" : "원천 자료 보기"}
      onClick={() => setSourceOpen(value => !value)}><svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true" style={{verticalAlign:"middle", transform:sourceOpen ? "rotate(180deg)" : undefined}}><path d="m4 6 4 4 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg></button></div>
    <p className="pf-evidence-intro">공고 가격, 계약 공시와 계획 추계는 해당 문서의 범위를 표시합니다. 실제 수납, 총사업비와 차입 약정은 미확인입니다.</p>
    {rows.length ? <dl className="pf-evidence-metrics">{rows.map((row, index) => {
      const value = financeValue(row);
      return <div key={index}><dt>{row.label}</dt><dd><strong>{value.value}</strong> <small>{value.unit}</small>
        <span>{financeStatus[row.status]} · {applied(row)}</span></dd></div>;
    })}</dl> : <p>연결된 상세 문서 수치가 없습니다.</p>}
    <h4 className="pf-evidence-table-title">산정 근거 및 적용 현황</h4>
    <div className="pf-evidence-table-scroll"><table className="pf-evidence-table"><thead><tr><th scope="col">금융 항목</th><th scope="col">출처</th><th scope="col">기준일</th><th scope="col">적용 상태</th><th scope="col">상세 보기</th></tr></thead>
      <tbody>{rows.map((row, index) => <tr key={index}><th scope="row">{row.label}</th><td>{evidenceUrl(row.url) ? <a href={evidenceUrl(row.url)!} target="_blank" rel="noopener noreferrer">{row.version}</a> : row.version}</td>
        <td>{row.date}</td><td>{financeStatus[row.status]} · {applied(row)}</td><td><button type="button" onClick={() => setSourceOpen(true)}>상세 보기 <span aria-hidden="true">›</span></button></td></tr>)}</tbody>
    </table></div>
    <div hidden={!sourceOpen} className="pf-evidence-sources"><h4>원천 자료 및 조회 현황</h4>
      <p>아래 건수는 기존 조회의 기록 건수이며 고유 문서 수와 다를 수 있습니다.</p>{sources}
      <dl className="cv-project-facts">{project.finance.map((row, index) => <div key={index}><dt>{row.label}</dt><dd>
        <strong>{/^-?\d+(?:\.\d+)?$/.test(String(row.value)) ? Number(row.value).toLocaleString('ko-KR', { maximumFractionDigits: 4 }) : row.value} {row.unit}</strong><span>{financeStatus[row.status]} · {applied(row)} · {row.version} · {row.date}</span>
        {evidenceUrl(row.url) && <a href={evidenceUrl(row.url)!} target="_blank" rel="noopener noreferrer">원문 보기 ↗</a>}
        {row.sha256 && <span>SHA-256 {row.sha256}</span>}{row.field && <span>항목 식별자 {row.field}</span>}
        {row.classification && <span>분류 {row.classification}</span>}{row.is_latest_valid === false && <span>최신 유효 기록 아님</span>}
      </dd></div>)}</dl>
    </div>
    <InitialSaleDetails key={project.catalog_id} project={project} session={session} />
  </section>;
}
