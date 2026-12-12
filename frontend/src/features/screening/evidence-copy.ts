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

export const spatialLayerLabels = {
  LT_C_UQ111: '용도지역',
  LT_C_UQ121: '경관지구',
  LT_C_UQ123: '고도지구',
  LT_C_UPISUQ161: '지구단위계획',
} as const;

export const spatialEvalStatusLabels = {
  confirmed_observation: '조회 범위에서 확인됨',
  verified_absence: '조회 범위 내 해당 규제 없음',
  partial_coverage: '일부 범위만 확인됨',
  missing_evidence: '확인 가능한 자료 없음',
  source_failure: '규제 자료 조회 실패',
  binding_conflict: '사업지 또는 자료 판본 불일치',
} as const;

export const spatialEvalTones = {
  confirmed_observation: 'recorded',
  verified_absence: 'limited',
  partial_coverage: 'limited',
  missing_evidence: 'neutral',
  source_failure: 'review',
  binding_conflict: 'review',
} as const;

export const ratioMetricLabels = {
  BCR: '건폐율',
  FAR: '용적률',
} as const;

export const ratioEvalStatusLabels = {
  observed: '고시 관측 확인',
  evidence_conflict: '고시 판본 충돌',
  binding_conflict: '결속 충돌',
  source_failure: '원천 실패',
  missing_evidence: '근거 누락',
} as const;

export const ratioEvalTones = {
  observed: 'recorded',
  evidence_conflict: 'review',
  binding_conflict: 'review',
  source_failure: 'review',
  missing_evidence: 'neutral',
} as const;

export const arithmeticStatusLabels = {
  matches_published: '산식 일치',
  differs_from_published: '산식 불일치',
  unresolved: '검산 보류',
} as const;

export const limitRelationLabels = {
  above_limit: '상한 초과',
  below_limit: '상한 미만',
  at_limit: '상한 일치',
} as const;

export const queryScopeLabels: Record<string, string> = {
  official_boundary: '공식 사업구역',
  reference_boundary: '참고 정비구역',
  reference_parcel: '대표 필지',
  reference_point: '대표 지점',
  partial_schedule_parcel: '확인된 일부 편입 필지',
};

export const queryCoverageLabels: Record<string, string> = {
  full: '조회 도형 전체 커버리지',
  partial: '부분 커버리지',
  unknown: '커버리지 미확인',
};

export const projectCoverageLabels: Record<string, string> = {
  partial: '사업 범위 부분 근거',
  unknown: '사업 전역 범위 미확인',
};

export const spatialRelationLabels: Record<string, string> = {
  contained: '포함',
  overlap: '걸침',
  touching: '경계 접함',
};

export const ratioFieldLabels: Record<string, string> = {
  building_coverage_ratio_pct: '건폐율',
  floor_area_ratio_pct: '용적률',
  legal_site_area_m2: '법정 대지면적',
  building_footprint_m2: '건축면적',
  far_counted_gfa_m2: '용적률 산정 연면적',
  recorded_gross_floor_area_m2: '총연면적',
  edition: '고시 판본',
  relationship: '사업 연결',
};

export const ratioDefinitionLabels: Record<string, string> = {
  footprint_over_site_area: '건축면적 / 대지면적',
  far_counted_floor_area_over_site_area: '용적률 산정 연면적 / 대지면적',
};

const regulatoryReasons: Record<string, string> = {
  regulatory_evidence_missing: '규제 보충 근거가 연결되지 않음',
  regulatory_binding_mismatch: '현재 사업지·스냅샷과 규제 평가 결속 불일치',
  binding_missing: '규제 근거 결속 정보 누락',
  evidence_digest_mismatch: '규제 근거 해시 불일치',
  catalog_id_mismatch: '선택한 카탈로그 ID 불일치',
  catalog_edition_mismatch: '카탈로그 판본 불일치',
  site_id_mismatch: '사업지(Site) ID 불일치',
  site_version_mismatch: '사업지(Site) 버전 불일치',
  source_version_mismatch: '원천 버전 불일치',
  source_snapshot_mismatch: '원천 스냅샷 불일치',
  official_project_id_mismatch: '공식 사업 식별자 불일치',
  reviewed_history_binding_invalid: '검토 고시 이력 결속 불일치',
  source_geo_not_configured: 'Source & Geo DB 미설정',
  planning_evidence_missing: '계획 공간 조회 근거 없음',
  location_missing: '위치·필지 근거 없음',
  project_identification_unavailable: '사업 식별 자료 조회 불가',
  parcel_inventory_unavailable: '필지 인벤토리 조회 불가',
  schedule_parcel_geometry_missing: '부분 조서 필지 도형 누락',
  parcel_selection_stale: '필지 판본이 최신과 다름',
  planning_edition_unavailable: '활성 계획 판본 조회 불가',
  planning_editions_disagree: '조회된 계획 판본이 서로 다름',
  outside_dataset_footprint: '계획 자료 기준 범위 밖',
  unresolved_geometry: '미해결 계획 도형 파티션 포함',
  feature_limit: '조회 건수 제한으로 일부 절단',
  query_coverage_unverified: '조회 도형 커버리지 미확인',
  project_extent_unverified: '사업 전역 범위 미확인',
  dated_notice_ratio_missing: '원문 확보 고시 비율 관측 없음',
  comparable_historical_editions_unverified: '비교 가능한 동일 범위·정의 역사 판본 없음',
  applicable_limit_unverified: '적용 상한 근거·판본 미확인',
  administrative_notices_unavailable: '고시 이력 조회 불가',
  building_registry_unavailable: 'BuildingHUB 보존 기록 조회 불가',
  parcel_identifier_missing: '필지번호(PNU) 없음',
  far_floor_area_missing: '용적률 산정 연면적 없음 (총연면적으로 대체 불가)',
  published_or_same_scope_area_missing: '동일 판본 면적 부족',
  source_edition_or_scope_unverified: '판본 또는 비교 범위 미확인',
  incompatible_scope_or_definition: '비교 범위 또는 정의 불일치',
  incompatible_scope: '상한 적용 범위 불일치',
  incompatible_edition: '상한 적용 대상 판본 불일치',
  incompatible_limit_definition: '상한 정의 불일치',
  far_unit_inconsistency: '용적률 산정 분류 미확인',
  conflicting_notice_edition: '동일 일자·판본 고시 간 내용 충돌',
  conflicting_notice_history: '고시 이력에 판본·수치 충돌 존재',
  project_identity_conflict: '사업 식별 자료 충돌',
};

export function regulatoryReasonLabel(code?: string | null): string {
  if (!code) return '미확인';
  if (code.startsWith('conflicting_notice_field:')) {
    const field = code.slice('conflicting_notice_field:'.length);
    return `고시 필드 충돌 (${ratioFieldLabels[field] ?? field})`;
  }
  return regulatoryReasons[code] ?? reasonLabel(code);
}
