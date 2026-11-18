export type Axis = 'catalog' | 'identity' | 'spatial' | 'administrative' | 'legal' | 'finance_input' | 'scenario';
export type Verification = 'verified' | 'limited' | 'unknown';
export type Origin = 'observed' | 'derived' | 'assumed' | 'unknown';
export type Freshness = 'current' | 'stale' | 'unknown';
export type Availability = 'available' | 'unsupported' | 'not_calculable' | 'source_error' | 'successful_empty';
export type Rights = 'permitted' | 'unverified' | 'restricted';
export type Rule = 'not_applicable' | 'off' | 'needs_expert' | 'on';
export type Quantity = { kind: 'known'; value: number; unit: string } | { kind: 'unknown'; reason: string };

export interface Claim {
  axis: Axis;
  verification: Verification;
  origin: Origin;
  freshness: Freshness;
  availability: Availability;
  rights: Rights;
  rule: Rule;
  quantity?: Quantity;
  source: string;
  sourceUrl?: string;
  asOf?: string;
  collectedAt?: string;
  coverage: string;
  edition?: string;
  reason: string;
  nextAction: string;
}

export const axisLabels: Record<Axis, string> = {
  catalog: '후보 목록', identity: '공식 식별', spatial: '공간 경계',
  administrative: '행정 판본', legal: '법적 적용성',
  finance_input: '재무 입력', scenario: '시나리오 계산'
};

export const claimExamples: Claim[] = [
  { axis: 'catalog', verification: 'limited', origin: 'observed', freshness: 'current', availability: 'available', rights: 'permitted', rule: 'not_applicable', source: '전국 도시정비사업 연간 목록 · 예시', asOf: '2026-05-18', collectedAt: '2026-11-10', coverage: '원본 목록 수록 행만', reason: '목록 등재만 확인. 참여 가능 여부는 미확인', nextAction: '원본 행 확인' },
  { axis: 'identity', verification: 'unknown', origin: 'unknown', freshness: 'unknown', availability: 'available', rights: 'unverified', rule: 'not_applicable', source: '공식 교차확인 자료 없음', coverage: '공식 사업지 번호 미확인', reason: '사업명 일치만으로 공식 ID를 확정할 수 없음', nextAction: '관할 원문과 ID 대조' },
  { axis: 'spatial', verification: 'unknown', origin: 'unknown', freshness: 'unknown', availability: 'unsupported', rights: 'unverified', rule: 'not_applicable', source: '공식 경계 자료 없음', coverage: '지도 표시는 보류', reason: '경계 판본과 표시 권리를 확인하지 못함', nextAction: '공식 경계·권리 확인' },
  { axis: 'administrative', verification: 'unknown', origin: 'unknown', freshness: 'unknown', availability: 'available', rights: 'unverified', rule: 'not_applicable', source: '허가 관측 기록 · 예시', coverage: '사업–허가 공식 연결 미검증', reason: '같은 지번·면적·날짜는 승인판본의 증거가 아님', nextAction: '관할 고시 판본 확인' },
  { axis: 'legal', verification: 'unknown', origin: 'unknown', freshness: 'unknown', availability: 'unsupported', rights: 'unverified', rule: 'off', source: '적용 Rule 미활성', coverage: '법적 수치 판정 불가', reason: '적용 사업·시점·면적·예외의 독립 확인 필요', nextAction: '법률 전문가 검토' },
  { axis: 'finance_input', verification: 'limited', origin: 'assumed', freshness: 'current', availability: 'available', rights: 'permitted', quantity: {kind:'known',value:0,unit:'원'}, rule: 'not_applicable', source: '사용자 입력 · 합성 Fixture', asOf: '2026-11-10', coverage: '선택한 가정 시나리오', reason: '0원은 입력된 유효 값. 실측 공사비가 아님', nextAction: '실측 원가로 교체' },
  { axis: 'scenario', verification: 'limited', origin: 'assumed', freshness: 'stale', availability: 'not_calculable', rights: 'permitted', quantity: {kind:'unknown',reason:'필수 비용 누락'}, rule: 'not_applicable', source: '모델 실행 · 합성 Fixture', asOf: '2026-11-09', coverage: '현재 입력판본과 불일치', reason: '필수 비용 누락 및 이전 판본 결과. Delta 표시 불가', nextAction: '비용 입력 후 재계산' }
];

export function describeClaim(claim: Claim): string[] {
  const parts: string[] = [];
  if (claim.availability === 'source_error') parts.push('원천 장애');
  if (claim.availability === 'successful_empty') parts.push('정상 조회 · 결과 0건');
  if (claim.availability === 'unsupported') parts.push('미지원');
  if (claim.availability === 'not_calculable') parts.push('미산정');
  if (claim.freshness === 'stale') parts.push('이전 판본');
  if (claim.rule === 'off') parts.push('법적 Rule OFF');
  if (claim.rule === 'needs_expert') parts.push('전문가 검토 필요');
  if (claim.rights === 'unverified') parts.push('이용권 미확인');
  if (claim.rights === 'restricted') parts.push('이용 제한');
  if (!parts.length) parts.push(claim.verification === 'verified' ? '근거 확인' : claim.verification === 'limited' ? '범위 제한' : '미확인');
  return parts;
}

export function mayShowNumber(claim: Claim): boolean {
  return claim.quantity?.kind === 'known' && claim.freshness !== 'stale' && (claim.availability === 'available' || (claim.availability === 'successful_empty' && claim.quantity.value === 0));
}

export function formatQuantity(quantity: Quantity | undefined): string {
  if (!quantity || quantity.kind === 'unknown') return '값 미확인';
  return `${new Intl.NumberFormat('ko-KR').format(quantity.value)} ${quantity.unit}`;
}
