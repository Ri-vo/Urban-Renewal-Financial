export function calculationLabel(value: unknown) {
  if (!value || typeof value !== 'object') return '계산 기록을 확인할 수 없음';
  const binding = 'binding' in value ? value.binding : null;
  const version = binding && typeof binding === 'object' && 'forecast_version' in binding
    ? binding.forecast_version : null;
  const name = typeof version === 'number' ? `사업수지 전망 ${version}차` : '저장된 사업수지 계산';
  return 'status' in value && value.status === 'stale' ? name + ' · 이전 계산' : name;
}

export function accountLabel(account: string) {
  return ({
    payments: '사업비 지급', receipts: '수입 수납',
    interest_paid: '이자 지급', fees_paid: '금융 수수료',
    closing_cash: '월말 현금',
  } as Record<string, string>)[account] ?? (/[가-힣]/.test(account) ? account : '기타 항목');
}
