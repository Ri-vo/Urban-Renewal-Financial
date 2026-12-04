import type { RestoreVerification } from '../../contracts';

type Item = RestoreVerification['items'][number];

const targets: Record<Item['target'], string> = {
  opening_debt: '개시 차입 잔액', loan_limit: 'PF 약정 한도', interest_rate: 'PF 금리', maturity: 'PF 만기', price_row: '분양가 행',
};

const reasons: Record<string, string> = {
  pf_evidence_changed: '저장 당시 근거와 현재 관측이 다릅니다',
  pf_evidence_database_unavailable: 'PF 근거 저장소를 조회할 수 없습니다',
  pf_observation_not_found: '저장한 PF 관측을 찾을 수 없습니다',
  market_snapshot_unavailable: '시장 자료를 조회할 수 없습니다',
  market_evidence_changed: '시장 자료 판본이 바뀌었습니다',
  market_approval_changed: '승인 가격·표본이 바뀌었습니다',
  market_sample_changed: '저장 조건으로 다시 뽑은 표본이 다릅니다',
  market_adoption_fields_unverified: '근거 기록에 확인할 수 없는 항목이 있습니다',
  market_scenario_changed: '개발안(scenario)이 바뀌어 근거를 남기지 않았습니다',
  market_site_binding_unverified: '사업지 연결을 다시 확인하지 못했습니다',
  market_site_changed: '시장 자료의 사업지가 다릅니다',
  finance_target_row_unverified: '대상 행 또는 가격이 근거와 다릅니다',
  market_observation_reverification_unsupported: '지도 기반 시장 관측은 복원 시 다시 확인할 수 없습니다',
  market_adoption_method_unverifiable: '확인할 수 없는 채택 방식입니다',
  market_adoption_row_mismatch: '근거의 행 식별이 맞지 않습니다',
};

export function restoreItemLabel(item: Item) {
  return item.kind === 'market_price' ? `${targets.price_row} ${item.row_id ?? '미확인'}` : targets[item.target];
}

export function restoreReasonLabel(reason: string | null) {
  return reason ? reasons[reason] ?? `근거 재확인 실패 (${reason})` : '다시 확인함';
}

export function unverifiedRestoreItems(verification: RestoreVerification | undefined) {
  return verification?.items.filter(item => item.state === 'unverified') ?? [];
}

/** 복원 직후 안내 문구. 미확인 근거가 있으면 값만 가정으로 남겼다는 사실을 함께 알린다. */
export function restoreMessage(verification: RestoreVerification | undefined) {
  const total = verification?.items.length ?? 0;
  const failed = unverifiedRestoreItems(verification).length;
  if (!total) return '입력·메모 복원 완료 · 현재 입력으로 다시 계산하세요.';
  if (!failed) return `입력·메모 복원 완료 · 저장된 근거 ${total}건을 다시 확인했습니다. 현재 입력으로 다시 계산하세요.`;
  return `입력·메모 복원 완료 · 저장된 근거 ${total}건 중 ${failed}건은 다시 확인하지 못해 값만 미확인 가정으로 남겼습니다. 현재 입력으로 다시 계산하세요.`;
}

export function RestoreVerificationNotice({ verification }: { verification: RestoreVerification | undefined }) {
  if (!verification?.items.length) return null;
  const failed = unverifiedRestoreItems(verification);
  return <details className={failed.length ? 'peak-notice peak-error' : 'peak-notice'} open={failed.length > 0}>
    <summary>저장본 복원 시 근거 재확인 · 미확인 {failed.length}건 / 전체 {verification.items.length}건</summary>
    <ul>{verification.items.map(item => <li key={item.kind + item.target + (item.row_id ?? '')}>
      {restoreItemLabel(item)} · {item.state === 'verified' ? '확인' : '미확인'} · {restoreReasonLabel(item.reason)}
    </li>)}</ul>
    {failed.length > 0 && <p>미확인 항목은 값은 그대로 두고 출처를 떼어 사용자 가정으로 표시합니다. 근거가 필요하면 다시 채택하세요.</p>}
  </details>;
}
