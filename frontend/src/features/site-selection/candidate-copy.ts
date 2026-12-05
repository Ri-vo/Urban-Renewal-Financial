// Presentation only. Provider states, eligibility and numerical values are unchanged.
export function sourceProblem(state: string): string {
  const messages: Record<string, string> = {
    empty: '조회 결과가 없습니다. 금액과 면적은 별도로 확인해야 합니다.',
    auth_error: '자료 조회 인증에 문제가 있습니다. 인증 상태를 확인한 뒤 다시 조회하세요. 후보 건수는 확인할 수 없습니다.',
    timeout: '자료 조회 시간이 초과되었습니다. 다시 조회하세요. 후보 건수는 확인할 수 없습니다.',
    source_failure: '자료를 불러오지 못했습니다. 다시 조회하세요. 후보 건수는 확인할 수 없습니다.',
    stale: '자료 기준일을 확인해야 합니다. 이전 후보와 수치는 숨겼습니다. 다시 조회하세요.',
    version_changed: '자료 버전이 변경되었습니다. 다시 조회한 뒤 현재 자료를 선택하세요.',
    unsupported: '이 자료의 제공 범위를 확인해야 합니다. 후보가 없다는 의미는 아닙니다.',
  };
  return messages[state] ?? '자료 상태를 확인할 수 없습니다. 다시 조회하세요. 후보 건수는 확인할 수 없습니다.';
}

/** 근거 게이트가 닫혔을 때의 안내. 이용 제한과 원천 상태(0건·인증·시간초과·장애·stale·판본·제공 범위)를 나눠 쓴다. */
export function evidenceProblem(reason: string, sourceIssue: string | null): string {
  if (reason === 'rights_restricted') return '이용 제한으로 원문을 표시할 수 없습니다';
  if (reason === 'selected_site_unavailable') return '선택 사업지의 연결된 근거가 없습니다.';
  return sourceIssue ? sourceProblem(sourceIssue) : '현재 사업지의 자료를 불러올 수 없습니다. 검토 화면에서 자료 상태를 확인하세요.';
}

export function claimGuidance(axis: string, state: string, reason: string): string | null {
  if (state === 'limited' && axis === 'catalog' && reason === 'catalogued_snapshot')
    return '조회한 판본의 후보만 확인했습니다. 자료 기준일과 제공 범위를 확인하세요.';
  if (state === 'limited' && reason === 'scenario_only' && axis === 'finance_input')
    return '입력한 가정과 모델 기간으로 계산한 값입니다. 비용 범위와 누락 입력을 확인하세요.';
  if (state === 'limited' && reason === 'scenario_only' && axis === 'scenario')
    return '가정 시나리오의 계산입니다. 동일 사업지와 판본의 현재 계산끼리 비교하세요.';
  if (state !== 'unknown' && state !== 'not_tested' && state !== 'blocked') return null;
  if (axis === 'legal_applicability' && reason === 'needs_expert')
    return '법적 허용값은 미확인입니다. 위의 대지·고시·조례 자료와 전문가 검토가 필요합니다.';
  if (axis === 'spatial' && reason === 'official_boundary_unverified')
    return '공식 사업지 경계가 확인되지 않았습니다. 경계·필지·법정 대지 근거를 확인하세요.';
  if (axis === 'official_identity' || axis === 'administrative_edition') {
    const identity: Record<string, string> = {
      official_crosswalk_unverified: '공식 사업과의 연결이 확인되지 않았습니다. 사업번호와 연결 근거를 확인하세요.',
      version_unverified: '적용할 인가판본이 확인되지 않았습니다. 인가·변경 고시와 효력일을 확인하세요.',
      identity_source_not_current: '사업 식별 근거의 현재성을 확인해야 합니다. 자료 기준일과 판본을 다시 확인하세요.',
      identity_binding_mismatch: '근거가 현재 선택과 일치하지 않습니다. 현재 사업지와 판본의 연결을 확인하세요.',
      identity_evidence_incomplete: '사업 식별 근거가 충분하지 않습니다. 공식 사업번호·관할·범위·판본을 확인하세요.',
    };
    if (identity[reason]) return identity[reason];
  }
  if (axis === 'finance_input' || axis === 'scenario') {
    const calculation: Record<string, string> = {
      not_calculated: '계산 결과가 없습니다. 필수 입력과 가정을 확인한 뒤 계산하세요.',
      not_calculable: '현재 입력으로 계산할 수 없습니다. 금융 화면의 누락 항목과 지원 범위를 확인하세요.',
      stale: '현재 조건의 유효한 계산 결과가 없습니다. 입력·자료를 확인한 뒤 계산하세요.',
      calculating: '현재 조건으로 계산 중입니다. 이전 결과를 사용하지 말고 완료를 기다려 주세요.',
      error: '계산 결과를 확인할 수 없습니다. 금융 화면의 오류와 다음 행동을 확인하세요.',
    };
    if (calculation[reason]) return calculation[reason];
  }
  if (axis === 'catalog' && ['filter_empty', 'auth_error', 'timeout', 'source_failure', 'stale', 'version_changed', 'unsupported'].includes(reason))
    return sourceProblem(reason === 'filter_empty' ? 'empty' : reason);
  return '확인되지 않은 제한이 있습니다. 사유·기준일·범위에서 상세 근거를 확인하세요.';
}
