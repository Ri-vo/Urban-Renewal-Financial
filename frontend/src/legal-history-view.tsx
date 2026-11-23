import type { SiteSource } from './contracts';

type History = NonNullable<NonNullable<SiteSource['legal_notice_evidence']>['history']>;

const accessLabels = {
  original_obtained: '원문 확보',
  official_nonpublic: '공식 비공개 · 원문 미확보',
  original_not_obtained: '원문 미확보',
  disclosure_unverified: '공개 여부 미확인',
};
const dateLabels = { publication: '공표', administrative_event: '추진경과 기록', production: '문서 생산' };
const operationLabels = {
  housing_approval: '주택인허가 기본개요',
  housing_building: '주택인허가 동별개요',
  building_permit: '별도 건축허가 기본개요',
  permit_building: '별도 건축허가 동별개요',
};
const comparisonFields = [
  ['site_area_m2', '대지면적', '㎡'],
  ['building_footprint_m2', '건축면적', '㎡'],
  ['gross_floor_area_m2', '총연면적', '㎡'],
  ['building_coverage_ratio_pct', '건폐율', '%p'],
  ['floor_area_ratio_pct', '용적률', '%p'],
] as const;
const snapshotReasons: Record<string, string> = {
  missing_capture: '전후 조회 자료 부족',
  incompatible_query_scope: '조회 대상 또는 범위 불일치',
  incomplete_collection: '페이지 누락 또는 수집 범위 불완전',
  capture_order_unverified: '수집 순서 미확인',
  ambiguous_record_identity: '동일 레코드 식별 불가',
  invalid_capture: '저장 응답 검증 실패',
};
const hubFields: Record<string, string> = { crtnDay: 'crtnDay (생성일자)', archArea: '건축면적',
  platArea: '대지면적', totArea: '총연면적', vlRatEstmTotArea: '용적률 산정 연면적' };

function dateInSeoul(value: string) {
  return new Intl.DateTimeFormat('ko-KR', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Seoul' })
    .format(new Date(value));
}

export function WondaeNoticeReference() {
  return <details>
    <summary>원대2가 정비계획 고시 참고</summary>
    <p>대구광역시 고시 제2023-215호 · <time dateTime="2023-10-30">2023-10-30</time> 기준.
      후속 변경과 현재 적용 판본은 미확인입니다.</p>
    <ul>
      <li>A1 계획 상한은 건폐율 19%, 용적률 253%입니다. 용적률 운영표의 기준 250%와 지역 설계자 참여 인센티브 3%p를 구분합니다.</li>
      <li>A2 계획 상한은 건폐율 63%, 용적률 404%입니다. A1 용적률 운영 기준과 직접 대조할 적용 근거는 미확인입니다.</li>
    </ul>
    <p><a href="https://eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=626458" target="_blank" rel="noopener noreferrer">
      토지이음 원문 · PDF p. 4 · 마. 건축물 계획 (새 탭)
    </a></p>
  </details>;
}

export function LegalHistoryDetails({ history }: { history: History }) {
  const { buildinghub: hub } = history;
  return <>
    <h4>판본 간 계산 차이</h4>
    <ul>{history.edition_comparisons.map(pair => <li key={pair.after}>
      <strong>{pair.before} → {pair.after}</strong>
      <p>{comparisonFields.map(([key, label, unit]) => {
        const value = pair.delta[key];
        return value == null ? `${label} 미확인` : `${label} ${value} ${unit}`;
      }).join(' · ')}</p>
      <p>{pair.attributed_approval ? `${pair.attributed_approval} 1차 변경 구간 · ${pair.attribution_locator}`
        : '공개 판본 사이의 순차이 · 각 변경인가의 변화량 미확인'}</p>
    </li>)}</ul>
    <h4>고시가 명시한 변경</h4>
    <ul>{history.explicit_changes.map(change => <li key={change.edition}>
      {change.edition} · PDF p. {change.pdf_page} · §{change.section} · {change.description}
    </li>)}</ul>
    <h4>행정 이력</h4>
    <ol>{history.events.map(event => <li key={event.id ?? event.date}>
      <time dateTime={event.date}>{event.date}</time> · {dateLabels[event.date_kind]} · {event.id ?? '문서번호 미확인'} · {event.kind}
      {' · '}<a href={event.official_url} target="_blank" rel="noopener noreferrer">{event.locator} (새 탭)</a>
      {' · '}{accessLabels[event.document_status]}
      {event.document_status === 'official_nonpublic' && ' · 변경 내용·효력 발생일 미확인'}
    </li>)}</ol>
    <h4>건폐율·용적률 산술 확인</h4>
    <div className="evidence-table"><table aria-label="건폐율·용적률 산술 확인">
      <thead><tr><th scope="col">고시·항목</th><th scope="col">공표 승인값</th><th scope="col">독립 재계산</th>
        <th scope="col">대지면적 / 산식 분자</th><th scope="col">계획상 한도</th></tr></thead>
      <tbody>{history.ratios.map(row => {
        const numerator = row.metric === 'BCR' ? row.building_footprint : row.far_floor_area;
        return <tr key={row.edition + row.metric}>
          <th scope="row">{row.edition} · {row.metric === 'BCR' ? '건폐율' : '용적률'}</th>
          <td>{row.approved_value == null ? '미확인' : row.approved_value + '%'}</td>
          <td>{row.calculated_percent == null
            ? (row.reason === 'far_floor_area_missing' ? '용적률 산정 연면적 미확보' : '산식 근거 미확인')
            : `${row.calculated_percent}% · ${row.arithmetic_status === 'matches_published' ? '공표 자릿수와 일치' : '공표값과 차이'}`}</td>
          <td>{row.legal_site_area ?? '미확인'} / {numerator ?? '미확인'} ㎡</td>
          <td>{row.plan_limit == null ? '적용 근거 미확인' : row.plan_limit + '%'}</td>
        </tr>;
      })}</tbody>
    </table></div>
    <h4>BuildingHUB 관리 식별과 판본</h4>
    {hub.identity_verification && <div>
      <p>공식 사업 {hub.identity_verification.relationships.project_id} · 주택 인허가 관리번호 {hub.identity_verification.population.parent_id}</p>
      <p>공급자 조회 동 {hub.identity_verification.population.building_ids?.length ?? '미확인'}개 · 공식 사업 연결 {hub.identity_verification.relationships.project_identity}
        {' · '}사업 범위 {hub.identity_verification.relationships.scope} · 인가 판본 {hub.identity_verification.relationships.approval_version}
        {' · '}법적 적용 판본 {hub.identity_verification.relationships.controlling_version}</p>
      <p>공식 승인대장과 관리번호 연결, 승인 대상 동 전체 목록, 변경 판본 및 효력일 근거가 필요합니다.</p>
    </div>}
    <h4>BuildingHUB 저장 조회 비교</h4>
    <p>조회 범위는 구로구 고척동 148-1입니다. 관측된 행의 추가·제거·필드 차이는 공급자 응답 기준입니다. 공식 변경인가와의 연결은 미확인입니다.</p>
    {hub.comparisons.length === 0 && <p>전후 조회 자료를 확보해야 비교할 수 있습니다.</p>}
    {hub.comparisons.map(comparison => <details key={comparison.operation}>
      <summary>{operationLabels[comparison.operation]} · {comparison.counts?.join(' → ') ??
        snapshotReasons[comparison.reason ?? ''] ?? '비교 미확정'}</summary>
      <ul>{comparison.captures.map((pages, index) => <li key={index}>
        {index === 0 ? '이전' : '이후'} · {comparison.collection_complete[index] ? '수집 완료' : '수집 미완료'}
        {pages.length > 0 && <> · {dateInSeoul(pages[0].retrieved_at)} (KST) · {pages.length}페이지</>}
      </li>)}</ul>
      {comparison.state === 'observed' && comparison.raw_date_coverage?.includes(false) &&
        <p>이전 원시 날짜는 일부 미보존 상태입니다. 양쪽에서 확인된 표준 날짜를 비교했습니다.</p>}
      {comparison.state === 'observed' && <>
        <p>추가 {comparison.added?.length ?? 0}건 {comparison.added?.join(', ')} · 제거 {comparison.removed?.length ?? 0}건 {comparison.removed?.join(', ')}
          {' · '}필드 변경 {comparison.modified?.length ?? 0}건</p>
        {comparison.modified?.length ? <ul>{comparison.modified.flatMap(row =>
          Object.entries(row.fields).map(([field, [before, after]]) => <li key={row.record_id + field}>
            {row.record_id} · {hubFields[field] ?? field} · {before ?? '미확인'} → {after ?? '미확인'}
          </li>))}</ul> : null}
      </>}
      <details><summary>수집 시각·쿼리·응답 해시</summary><pre>{JSON.stringify(comparison.captures, null, 2)}</pre></details>
    </details>)}
    {hub.reconciliation.candidate_gross_delta_m2 != null && <p>
      BuildingHUB 주택 동 합계 {hub.reconciliation.buildinghub_m2?.totArea} ㎡와
      {' '}{hub.reconciliation.notice_edition} 총연면적 {hub.reconciliation.notice_gross_floor_area_m2} ㎡의 후보 차이
      {' '}{hub.reconciliation.candidate_gross_delta_m2} ㎡. 집계 범위와 인가 판본 일치 여부는 미확인입니다.
      BuildingHUB 용적률 산정 연면적 {hub.reconciliation.buildinghub_m2?.vlRatEstmTotArea ?? '미확인'} ㎡.
    </p>}
    <h4>추가 확인 자료</h4>
    <ul>
      <li>중간 인가 원문과 변경 전후 건축개요, 도시개발과-8442 원문·첨부표 및 효력일 근거</li>
      <li>고시별 용적률 산정 면적·법정 대지 범위와 적용 계획 한도·예외 근거</li>
      <li>공식 인가번호와 BuildingHUB 기록 키·판본을 연결하는 기관 발행 승인 이력</li>
    </ul>
  </>;
}
