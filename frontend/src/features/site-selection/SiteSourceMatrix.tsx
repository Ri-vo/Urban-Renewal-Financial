import { useState } from 'react';
import type { SiteSource } from '../../contracts';
import { matrixCandidates, matrixQuantitativeCell, matrixSelection } from './source-matrix';
import { evidenceRightsRestricted } from '../evidence/evidence-reader';
import { reasonLabel } from '../screening/evidence-copy';

const assessmentRows = [
  ['identity', '공식 사업 식별'], ['spatial', '공간 범위'], ['approval', '인가판본 근거'],
  ['legal', '법적 검토 근거'], ['finance', '금융 입력 근거'], ['planning', '가정 시나리오의 개발 입력'],
] as const;
const assessmentLabels = {
  verified: '출처 범위 확인', observed: '기록 있음', reference: '참고 자료',
  queryable: '조회 가능', missing: '연결 자료 없음', unavailable: '자료 조회 불가',
} as const;

const factRows = [
  { field: 'district', label: '관할' },
  { field: 'project_type', label: '사업유형' },
  { field: 'stage', label: '추진단계' },
];

function name(row: NonNullable<SiteSource['records']>[number]) {
  const value = row.fields.site_name?.value;
  return typeof value === 'string' && value ? value : '이름 미확인 후보';
}

type SiteSourceMatrixProps = {
  source: SiteSource;
  busy: boolean;
  inspectableIds: ReadonlySet<string>;
  onInspect: (id: string, opener: HTMLButtonElement) => void;
  projectEvidence?: Readonly<Record<string, SiteSource>>;
};

export function SiteSourceMatrix({ source, busy, inspectableIds, onInspect, projectEvidence }: SiteSourceMatrixProps) {
  const [ids, setIds] = useState<string[]>([]);
  const choices = matrixCandidates(source);
  const rows = matrixSelection(source, ids);
  return <details className="peak-inset cv-atlas-comparison">
    <summary>
      <strong>사업지 간 비교</strong>
      <span>{choices.length < 2 ? '비교 가능한 후보가 부족합니다. 서로 다른 사업지 2개 이상이 필요합니다.'
        : `비교 가능 후보 ${choices.length}개 · 선택 ${ids.length}개`}</span>
      <span className="cv-comparison-action">비교 설정</span>
    </summary>
    <section className="source-matrix" aria-label="사업지 간 자료 준비도 비교">
    <h3>사업지 간 비교 · 사실·자료 준비도</h3>
    <p>서로 다른 후보 2~3개를 선택하세요. 같은 사업지의 금융 기준안과 수정안 비교는 별도입니다. 현재 조회된 자료 범위 안에서만 선택합니다.</p>
    {choices.length >= 2 && <fieldset disabled={busy}><legend>비교할 후보 선택</legend>
      {choices.map(row => <label key={row.site_id}><input type="checkbox" checked={ids.includes(row.site_id)}
        disabled={ids.length === 3 && !ids.includes(row.site_id)} onChange={event => setIds(previous => event.target.checked
          ? [...previous, row.site_id] : previous.filter(id => id !== row.site_id))} />{name(row)}</label>)}
    </fieldset>}
    {!rows.length ? <p role="status">{choices.length < 2 ? '현재 원천에 서로 다른 후보가 2개 미만입니다. 비교 가능한 후보 자료를 추가 확보해야 합니다.' : '후보 2~3개를 선택하면 비교표를 표시합니다.'}</p> : <>
      <SiteSourceMatrixTable source={source} rows={rows} busy={busy} inspectableIds={inspectableIds} onInspect={onInspect} projectEvidence={projectEvidence} />
      <p>이 표는 조회한 후보 목록을 비교합니다. 공식 사업 경계와 인가 내용은 사업별 원문에서 확인하세요.</p>
    </>}
    </section>
  </details>;
}

export function SiteSourceMatrixTable({ source, rows, busy, inspectableIds, onInspect, projectEvidence }: SiteSourceMatrixProps & {
  rows: NonNullable<SiteSource['records']>;
}) {
  const projects = rows.map(row => {
    const candidate = projectEvidence?.[row.site_id];
    const project = candidate?.project_review;
    const binding = project?.assessment_binding;
    const selected = candidate?.records?.length === 1 ? candidate.records[0] : undefined;
    if (!candidate || !selected || !binding || !project || candidate.mode !== 'recorded' ||
        !['ready', 'partial', 'missing_fields'].includes(candidate.state) ||
        Object.values(candidate.freshness).includes('stale') ||
        [row, selected, candidate, source].some(item => evidenceRightsRestricted(item.usage_rights)) ||
        selected.site_id !== row.site_id || selected.version !== row.version ||
        binding.site_id !== row.site_id || binding.site_version !== row.version ||
        binding.catalog_id !== project.catalog_id || project.basic_information?.catalog_edition !== binding.catalog_edition ||
        binding.source_snapshot !== candidate.snapshot_id || binding.source_version !== candidate.source_version) return null;
    return project;
  });
  const edition = projects[0]?.basic_information?.catalog_edition;
  const comparableSupply = !!edition && projects.every(project => project?.basic_information?.catalog_edition === edition);
  return <div style={{ overflowX: 'auto' }}><table><caption>서로 다른 사업지의 자료 준비도 · 투자 순위 없음</caption>
    <thead><tr><th scope="col">확인 항목</th>{rows.map(row => <th scope="col" key={row.site_id}>{name(row)}</th>)}</tr></thead>
    <tbody>
      <tr><th scope="row">후보 목록</th>{rows.map(row => <td key={row.site_id}>조회한 자료에 포함됨</td>)}</tr>
      {factRows.map(({ field, label }) => <tr key={field}><th scope="row">{label}</th>
        {rows.map(row => {
          const value = row.fields[field]?.value;
          const text = typeof value === 'string' ? value.trim() : '';
          return <td key={row.site_id}>{text || '미확인'}</td>;
        })}
      </tr>)}
      {assessmentRows.map(([key, label]) => <tr key={key}><th scope="row">{label}</th>{rows.map((row, index) => {
        const assessment = projects[index]?.assessment?.[key];
        return <td key={row.site_id}>{assessment ? <>{assessmentLabels[assessment.status]} · {reasonLabel(assessment.reason)}</>
          : '사업별 근거 미연결'}</td>;
      })}</tr>)}
      <tr><th scope="row">카탈로그 공급 예정 세대수</th>{rows.map((row, index) => {
        const project = projects[index];
        const value = project?.basic_information?.fields['공급 예정 세대수'];
        if (comparableSupply) return <td key={row.site_id}>{value && /^\d+$/.test(value) && Number(value) > 0
          ? `${Number(value).toLocaleString('ko-KR')}세대 · ${project?.catalog_date}`
          : value && /^0+$/.test(value) ? '0 표기 · 실제 수량 미확인' : '미확인'}</td>;
        const cell = matrixQuantitativeCell(source, row.site_id); return <td key={row.site_id}>
        <strong>비교불가</strong><p>{cell.reason}</p><p><strong>다음 확인:</strong> {cell.next}</p>
        <details><summary>{name(row)} 정량 셀 확인 조건</summary><p>제한된 값·원문·직접 주소는 제공하지 않습니다.</p></details>
      </td>; })}</tr>
      <tr><th scope="row">다음 행동</th>{rows.map(row => <td key={row.site_id}><button type="button" disabled={busy || !inspectableIds.has(row.site_id)}
        onClick={event => onInspect(row.site_id, event.currentTarget)}>{name(row)} 상세 보기</button></td>)}</tr>
    </tbody>
  </table></div>;
}
