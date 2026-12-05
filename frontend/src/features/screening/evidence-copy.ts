// 화면 표시 전용 · API의 영어 코드·문장을 한국어로 풀어 쓴다
// 원천 값·상태·판정은 바꾸지 않는다 · 목록에 없는 영어 문장은 원문 대신 안내 문구로 대체한다

const reasonLabels: Record<string, string> = {
  catalog_row_observed: '선택한 카탈로그 행의 기록',
  regional_source_observation: '지역 원천의 공개 관측',
  reviewed_project_link: '기록된 사업 연결 확인',
  verified_registry_identity: '공식 기관 기록의 사업 식별 확인',
  project_identity_conflict: '사업 식별 자료가 서로 다름',
  legal_context_available: '관련 인가·고시 기록으로 전문가 검토 가능',
  partial_scenario_available: '현재 입력으로 수량 또는 분양 항목 일부 산출',
  project_candidates_available: '사업 연결 후보 있음',
  project_crosswalk_unavailable: '사업 연결 자료 조회 불가',
  project_crosswalk_missing: '공식 사업 연결 자료 없음',
  dated_spatial_evidence: '공간 관측·참고 자료 있음',
  catalog_supply_observed: '카탈로그 공급 예정 총량 기록',
  catalog_supply_zero_unresolved: '카탈로그 0 표기 · 실제 공급 없음은 미확인',
  dated_planning_evidence: '개발 계획 기록 있음',
  dated_approval_evidence: '인가·변경 고시 기록 있음',
  dated_finance_evidence: '금융 관측·참고 자료 있음',
  dated_construction_evidence: '계약 또는 공사비 기록 있음',
  dated_pf_evidence: '연결된 PF 참조 공시 있음',
  catalog_geography_available: '카탈로그 지역으로 시장 조회 가능',
  market_geography_missing: '시장 조회에 필요한 지역 없음',
  evidence_lookup_unavailable: '근거 조회 불가',
  no_linked_evidence: '조회 범위에 연결된 근거 없음',
  catalogued_snapshot: '조회한 판본 기준 목록',
  filter_empty: '조회 결과 0건',
  empty: '조회 결과 0건',
  auth_error: '원천 인증 오류',
  timeout: '조회 시간 초과',
  source_failure: '원천 장애',
  stale: '기준일 확인 필요',
  version_changed: '자료 판본 바뀜',
  unsupported: '제공 범위 밖',
  malformed_response: '원천 응답 형식 오류',
  disabled: '원천 조회 꺼짐',
  official_crosswalk_unverified: '공식 사업 연결 미확인',
  identity_source_not_current: '식별 근거가 최신이 아님',
  identity_binding_mismatch: '현재 선택과 근거 불일치',
  identity_evidence_incomplete: '식별 근거 부족',
  verified_selected_site: '선택 사업지 확인됨',
  official_boundary_unverified: '공식 경계 미확인',
  version_unverified: '적용 판본 미확인',
  needs_expert: '전문가 검토 필요',
  scoped_metrics_available: '일부 지표 산출 가능',
  scenario_only: '가정 시나리오 계산',
  scenario_only_declared_scope: '가정 시나리오 계산',
  not_calculable: '현재 입력으로 계산 불가',
  not_calculated: '계산 전',
  calculating: '계산 중',
  error: '계산 오류',
  current: '현재 조건 계산',
  ready: '정상',
  partial: '일부만 조회',
  missing_fields: '일부 항목 누락',
  missing_financial_inputs: '필수 금융 입력 누락',
};

// 사업수지 항목에서 stale·error는 원천이 아니라 계산 상태를 뜻한다
const calculationLabels: Record<string, string> = { stale: '현재 조건 계산 없음', error: '계산 오류' };

export const reasonLabel = (code?: string | null, axis?: string) =>
  !code ? '미확인'
    : (axis === 'finance_input' || axis === 'scenario') && calculationLabels[code] ? calculationLabels[code]
    : reasonLabels[code] ?? (/[가-힣]/.test(code) ? code : '분류되지 않은 상태');

const sentences: Record<string, string> = {
  // 적용 범위
  'Dated source catalog; current participation opportunity not assessed': '기준일이 있는 원천 목록 · 지금 참여할 수 있는지는 판단하지 않음',
  'Official project, jurisdiction and scope are unconfirmed for this selection': '선택한 후보의 공식 사업·관할·범위 미확인',
  'No verified project polygon, full PNU set or legal site area': '검증된 사업 경계·전체 필지 목록·법정 대지 면적 없음',
  'Address/date/partial-area agreement does not establish controlling edition': '주소·날짜·일부 면적이 맞아도 적용 판본은 정해지지 않음',
  'Actual legal suitability not assessed; Rule OFF; legal threshold null': '실제 법적 적합성은 판단하지 않음 · 자동 법적 판정 꺼짐 · 법적 상한 없음',
  'Explicit scenario budget and modeled horizon only': '입력한 가정 예산과 모델 기간 안에서만',
  'Same-Site version-bound scenario; no actual PF approval': '같은 사업지·판본의 가정 시나리오 · 실제 PF 승인 아님',
  'Verified official project, jurisdiction and scope of the selected record': '선택 자료의 공식 사업·관할·범위 확인됨',
  'Verified edition of the selected record': '선택 자료의 판본 확인됨',
  // 다음 할 일
  'Change or clear search filters; this is a successful zero-result response': '검색 조건을 바꾸거나 지우세요 · 정상 조회의 결과 0건입니다',
  'Restore source authorization, then retry; explicitly select a dated Recorded source if permitted': '원천 인증을 복구한 뒤 다시 조회하세요 · 허용되면 기준일이 있는 기록 자료를 직접 고르세요',
  'Inspect original source dates and refresh the snapshot; do not claim current coverage': '원천 기준일을 확인하고 자료를 새로 받으세요 · 현재 범위로 보지 마세요',
  'Refresh the changed source snapshot and reselect the current version': '바뀐 원천 자료를 새로 받고 현재 판본을 다시 고르세요',
  'Inspect provider support and coverage limitations; do not infer zero candidates': '제공 범위와 한계를 확인하세요 · 후보가 없다고 보지 마세요',
  'Inspect source/date; retry or explicitly select a dated fallback': '출처와 기준일을 확인하고 다시 조회하거나 기준일이 있는 대체 자료를 고르세요',
  'Refresh the snapshot before relying on the recorded zero-result response': '기록된 0건 결과를 쓰기 전에 자료를 새로 받으세요',
  'Review candidate evidence, dates and coverage before choosing the next task': '다음 작업을 고르기 전에 후보 근거·기준일·범위를 확인하세요',
  'Review the dated Recorded evidence and its coverage before choosing the next task': '다음 작업을 고르기 전에 기준일이 있는 기록 자료와 범위를 확인하세요',
  'Verify the official project crosswalk for the selected source record': '선택 자료와 공식 사업의 연결을 확인하세요',
  'Inspect dated official boundary; separate assumptions may continue': '기준일이 있는 공식 경계를 확인하세요 · 가정 검토는 따로 계속할 수 있습니다',
  'Obtain the applicable approval/amendment and authoritative linkage': '적용할 인가·변경 고시와 공식 연결 근거를 확보하세요',
  'Confirm legal definitions, edition, exceptions and independent reference': '법적 정의·판본·예외와 독립 검토 근거를 확인하세요',
  'Use only for Site references in Pipeline': '사업 목록의 사업지 참조에만 쓰세요',
  'Keep unlinked editions separate': '연결되지 않은 판본은 따로 두세요',
  'Compare only compatible current runs within the declared scope': '선언한 범위 안에서 조건이 같은 현재 계산끼리만 비교하세요',
  'Review model support and product policy for this structure; additional data alone cannot enable it': '이 구조의 모델 지원 범위와 정책을 확인하세요 · 자료를 더해도 계산되지 않습니다',
  'Recalculate current Site/Plan/Scenario and source versions; keep prior decisions separate from current results': '현재 사업지·개발안·가정과 원천 판본으로 다시 계산하세요 · 이전 판단은 현재 결과와 따로 둡니다',
  'Restart the calculation for the current inputs when ready': '준비되면 현재 입력으로 다시 계산하세요',
  'Refresh the changed source or screening snapshot and recalculate the current inputs': '바뀐 원천·점검 자료를 새로 받고 현재 입력으로 다시 계산하세요',
  'Keep numeric output hidden; send the reproducible failure to development and retry after verification': '숫자 결과는 숨깁니다 · 재현되는 오류를 개발팀에 전달하고 확인 후 다시 시도하세요',
  'Wait for the current version-bound calculation; do not reuse a previous run': '현재 조건의 계산이 끝날 때까지 기다리세요 · 이전 계산은 쓰지 마세요',
  'Review declared assumptions and modeled scope; distribution eligibility requires separate model/policy review, not this calculation': '선언한 가정과 모델 범위를 확인하세요 · 배분 가능 여부는 이 계산이 아니라 별도 검토가 필요합니다',
  'Supply missing required finance values or explicit semantic declarations, then recalculate; unresolved values are not zero': '빠진 필수 금융 값이나 명시 선언을 채운 뒤 다시 계산하세요 · 비어 있는 값은 0이 아닙니다',
  'Recheck the changed input, evidence and rule snapshot; request a new evaluation.': '바뀐 입력·근거·규칙을 다시 확인하고 새로 평가하세요',
};

/** API 문장을 한국어로 · 이미 한국어면 끝의 마침표만 뗀다 */
export function plainText(value?: string | null, fallback = '세부 설명은 원천 자료에서 확인하세요') {
  if (!value) return '미확인';
  if (sentences[value]) return sentences[value];
  if (/[가-힣]/.test(value) && !/[A-Za-z]{3,}/.test(value)) return value.replace(/\.$/, '');
  return fallback;
}

const modeLabels: Record<string, string> = { mock: '합성 자료', recorded: '기록 자료', live: '실시간 조회', fixture: '시험 자료' };
export const modeLabel = (mode?: string | null) => (mode && modeLabels[mode]) || '자료 방식 미확인';

export const rightsLabel = (value?: string | null) =>
  !value || value === 'unverified' ? '사용권 미확인' : value === 'verified' ? '사용권 확인' : '사용권 확인 필요';

/** x1-claim-boundary-1 → 확인 항목 규칙 1판 */
export const claimVersionLabel = (version?: string | null) => {
  const n = version?.match(/-(\d+)$/)?.[1];
  return n ? `확인 항목 규칙 ${n}판` : '판본 미확인';
};

const observationLabels: Record<string, string> = {
  observed: '자료에 나온 값', assumed: '입력한 가정', derived: '계산 결과', unknown: '미확인', partial: '일부 항목만 확인',
  observed_guideline_statement: '지침 문구 관측', source_internal_inconsistency_do_not_silently_correct: '원천 내부 불일치 · 임의 보정 안 함',
};
export const observationLabel = (status?: string | null) => (status && observationLabels[status]) || '상태 미분류';

/** 표시 가능한 출처명만 제공하며, 알 수 없는 식별자는 원문 링크와 판본으로 확인한다. */
export const sourceName = (id?: string | null) => id === 'OA-22856' ? '서울시 정비사업 목록' : '출처명 미확인';
