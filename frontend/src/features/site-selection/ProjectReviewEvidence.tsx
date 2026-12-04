import { useState } from 'react';
import { z } from 'zod';
import { CvModal } from '../../shared/ui/CvModal';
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

const financeAxes = [
  ['construction', '공사비·도급'], ['finance', '자금조달·재무'], ['pf', 'PF 공시'],
] as const;
type FinanceAxis = typeof financeAxes[number][0];
type FinanceAssessment = NonNullable<ProjectReview['assessment']>[string];

export function financeEvidenceRows(project: ProjectReview) {
  return financeAxes.map(([key,label]) => {
    const assessment = project.assessment?.[key];
    const dates = (assessment?.sources ?? []).map(source=>source.reference_date)
      .filter((date):date is string=>!!date && /^\d{4}-\d{2}-\d{2}$/.test(date)).sort();
    const latest = dates.at(-1) ?? null;
    const available = assessment && ['observed','verified','reference'].includes(assessment.status);
    const count = available ? assessment.count : null;
    const state = assessment ? ({verified:'확인 자료',observed:'기록 자료',reference:'참고 자료',
      queryable:'조회 가능',missing:'연결 자료 없음',unavailable:'조회 불가'} as const)[assessment.status] : '미확인';
    const summary = count != null ? count.toLocaleString('ko-KR')+'건' : state;
    return { key,label,assessment,latest,count,state,summary };
  });
}
function shortDate(value?: string | null) { return value ? value.replaceAll('-','.'): '—'; }
function sourcePublisher(url?: string) {
  const safe=evidenceUrl(url);
  if(!safe) return '원천 자료';
  try {
    const host=new URL(safe).hostname.replace(/^www\./,'');
    if(host==='kind.krx.co.kr') return '한국거래소(KIND)';
    if(host==='dart.fss.or.kr') return '금융감독원(DART)';
    if(host==='cleanup.seoul.go.kr') return '서울시 정비사업 정보몽땅';
    if(host==='opengov.seoul.go.kr') return '서울시 정보소통광장';
    if(host==='guro.go.kr') return '구로구';
    if(host==='prugio.com') return '푸르지오 공식 사이트';
    return host;
  } catch { return '원천 자료'; }
}
function EvidenceLink({ url, label='원문 보기' }: {url?: string; label?:string}) {
  const safe=evidenceUrl(url);
  return safe?<a href={safe} target="_blank" rel="noopener noreferrer">{label} ↗</a>:<span>원문 링크 미제공</span>;
}
function FinanceSources({ label, assessment, project, showHeading }: {label:string;assessment?:FinanceAssessment;project:ProjectReview;showHeading:boolean}) {
  const sources=assessment?.sources??[];
  return <section className="pf-evidence-detail-section">
    {showHeading&&<h3>{label} 근거</h3>}
    {assessment&&<p className="pf-evidence-subtle">{assessmentStatus[assessment.status]} · {reasonLabel(assessment.reason)}{assessmentCoverage[assessment.coverage]?' · '+assessmentCoverage[assessment.coverage]:''}</p>}
    {sources.length>0 ? <div className="pf-evidence-table-scroll"><table className="pf-evidence-table"><thead><tr><th>자료명·출처</th><th>기준일</th><th>연결 상태</th><th>원문</th></tr></thead><tbody>{sources.map((source,index)=><tr key={index}>
      <td><strong>{source.source_url&&project.finance.filter(row=>row.url===source.source_url).map(row=>row.label).filter((v,i,all)=>all.indexOf(v)===i).join(" · ") || "근거 문서"}</strong><small className="pf-evidence-source-name">{sourcePublisher(source.source_url)}</small></td><td>{shortDate(source.reference_date)}</td><td>{source.relationship ? ({verified:'검증',supported:'근거 연결',candidate:'후보',ambiguous:'복수 후보',conflicting:'충돌'} as Record<string,string>)[source.relationship]??'확인 필요':'—'}</td><td><EvidenceLink url={source.source_url}/></td>
    </tr>)}</tbody></table></div>:<p className="pf-evidence-subtle">{assessment?.status==='unavailable'?'자료를 조회하지 못했습니다.':'연결된 원천 목록이 없습니다.'}</p>}
  </section>;
}
function FinanceObservations({ project, detailed=false }: {project:ProjectReview;detailed?:boolean}) {
  return project.finance.length ? <div className="pf-evidence-table-scroll"><table className="pf-evidence-table pf-evidence-values">
    <caption>{detailed?'확인된 금융 수치 · 자료별 적용 범위':'주요 확인 수치'}</caption>
    <thead><tr><th>항목</th><th className="pf-evidence-number">금액·시점</th><th>산정 반영</th><th>기준일</th>{detailed&&<th>원문</th>}</tr></thead>
    <tbody>{project.finance.map((row,index)=><tr key={index}><th scope="row">{row.label}</th>
      <td className="pf-evidence-number">{display(row.value)}{row.unit&&' '+row.unit}</td>
      <td><span className={'pf-evidence-use'+(row.applied?' is-applied':'')}>{row.applied?'초기 입력':'참고'}</span>{detailed&&<small> · {status[row.status]}</small>}</td><td>{shortDate(row.date)}</td>{detailed&&<td><EvidenceLink url={row.url} label={sourcePublisher(row.url)}/></td>}
    </tr>)}</tbody>
  </table></div>:<p className="pf-evidence-subtle">연결된 상세 문서 수치가 없습니다.</p>;
}
export function FinanceProjectEvidence({ project, session, compact = false }: {
  project:ProjectReview; session?:Session|null; compact?:boolean;
}) {
  const [selected,setSelected]=useState<FinanceAxis|'all'|null>(null);
  const rows=financeEvidenceRows(project);
  const prices=saleRows.safeParse(session?.view.request.scenario.price_rows).data;
  return <section className={compact?'pf-evidence-compact':'pf-evidence-section cv-surface'} aria-label="사업지 금융 근거">
    <div className="pf-evidence-head"><div><h3>사업지 금융 근거</h3>{compact?<p>{rows.every(row=>row.state==='조회 불가')?'금융 근거 조회 불가':rows.map(row=>row.label+' '+row.summary).join(' · ')}</p>:<p>확인된 기록과 산정 입력을 구분합니다. 실제 수납·총사업비·차입 약정은 별도 확인이 필요합니다.</p>}</div>
      <button type="button" className="pf-evidence-action" onClick={()=>setSelected('all')}>상세 보기 ↗</button></div>
    {!compact&&<><div className="pf-evidence-table-scroll"><table className="pf-evidence-table" aria-label="금융 근거 확보 현황">
      <thead><tr><th>구분</th><th>자료 확보 현황</th><th>최근 기준일</th><th>상세</th></tr></thead>
      <tbody>{rows.map(row=><tr key={row.key}><th scope="row">{row.label}</th>
        <td><span className={'pf-evidence-state'+(row.count!==null&&row.count>0?' is-available':'')}>{row.count!==null?row.summary:row.state}</span>{row.count!==null&&<small> · {row.state}</small>}</td>
        <td>{shortDate(row.latest)}</td><td><button type="button" aria-label={row.label+' 근거 보기'} className="pf-evidence-link" onClick={()=>setSelected(row.key)}>근거 보기 ↗</button></td>
      </tr>)}</tbody>
    </table></div>{project.finance.length>0&&<details className="pf-evidence-values-disclosure"><summary>주요 확인 수치 {project.finance.length}개</summary><FinanceObservations project={project}/></details>}</>}
    <CvModal open={selected!==null} onClose={()=>setSelected(null)} title={selected==='all'||selected===null?'사업지 금융 근거':rows.find(row=>row.key===selected)?.label+' 근거'}>
      <div className="pf-evidence-modal">
        <p className="pf-evidence-subtle">문서에 기록된 수치와 산정에 반영한 조건은 서로 다를 수 있습니다. 원문에서 적용 범위를 확인하세요.</p>
        {(selected==='all'?rows:rows.filter(row=>row.key===selected)).map(row=><FinanceSources key={row.key} label={row.label} assessment={row.assessment} project={project} showHeading={selected==="all"}/>)}
        <FinanceObservations project={project} detailed/>
        {!!prices?.length&&<details><summary>최초 분양공고 · 주택형 및 층별 가격</summary><div className="pf-evidence-table-scroll"><table className="pf-evidence-table"><thead><tr><th>주택형</th><th>층</th><th>세대수</th><th>공고 가격 (원)</th></tr></thead><tbody>{prices.map(row=><tr key={row.row_id}><th scope="row">{row.type_id}</th><td>{row.floor}</td><td>{display(row.units)}</td><td>{display(row.price_krw)}</td></tr>)}</tbody></table></div></details>}
        <RegionalEvidence project={project} session={session} hideTechnical/>
      </div>
    </CvModal>
  </section>;
}

export function ProjectReviewEvidence({ project, page, session, compact = false }: {
  project: ProjectReview; page: 'screening' | 'spatial' | 'finance'; session?: Session | null; compact?:boolean;
}) {
  if(page==='finance') return <FinanceProjectEvidence project={project} session={session} compact={compact}/>;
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

  return <section className="cv-surface cv-atlas-detail peak-stack" aria-label="개발안 출처">
    <h3 className="cv-h2">개발안 출처</h3>
    <p>초기 개발안에 연결된 값과 인허가 문서의 참고 수치를 확인할 수 있습니다.</p>
    {page === 'spatial' && project.basic_information?.fields['공급 예정 세대수'] != null &&
      <p>카탈로그 공급 예정 {project.basic_information.fields['공급 예정 세대수']}세대 · {project.catalog_date}
        {evidenceUrl(project.basic_information.source_url) && <> · <a href={project.basic_information.source_url}
          target="_blank" rel="noopener noreferrer">카탈로그 원천</a></>}</p>}
    {page === 'spatial' && project.vicinity && <p>카탈로그 지번 참고 · {project.vicinity}</p>}
    <ProjectEvidenceStatus project={project} axes={['spatial', 'planning']} />
    <RegionalEvidence project={project} session={session} />
    {rows.length === 0 && <p>연결된 상세 문서 수치가 없습니다.</p>}
    <dl className="cv-project-facts">{rows.map(row => <div key={row.label}>
      <dt>{row.label}</dt><dd><strong>{display(row.value)}{row.unit && ' ' + row.unit}</strong>
        <span>{status[row.status]} · {row.applied ? '초기 입력' : '참고'} · {evidenceUrl(row.url) ? <a href={evidenceUrl(row.url)!} target="_blank" rel="noopener noreferrer">{row.version}</a> : row.version} · {row.date}</span></dd>
    </div>)}</dl>
  </section>;
}
