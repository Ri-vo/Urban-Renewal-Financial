// 정비 사업 관리 화면의 표시 모델.
// 모든 값은 시연용 합성 예시다. 백엔드 계약(관리 사업 전환·저장·변경 영향)이 확정되면
// 이 파일의 fixture를 API 응답으로 바꾸고, 아래 순수 함수는 그대로 재사용한다.

export interface ManagedProject {
  id: string;
  name: string;
  baselineVersion: string;
  registeredAt: string;
  owner: string;
  originProposal: string;
  pendingChanges: number;
}

/** 사이드바 사업관리 하위 목록과 업무 홈 '관리 중인 사업'의 데이터 자리. */
export const managedProjects: ManagedProject[] = [
  { id: 'managed-demo-1', name: '1구역 재개발', baselineVersion: '기준계획 v1', registeredAt: '2026-11-24',
    owner: '사업개발팀 PM', originProposal: '1구역 재개발 제안 1', pendingChanges: 4 },
];

/** 간트 표시 범위: 2026-11부터 14개월. index 0 = 2026-11. */
export const timelineStart = { year: 2026, month: 11 };
export const timelineMonths = 14;
/** 오늘 위치(월 단위, 소수 허용). 2026-12 중순. */
export const todayIndex = 1.25;

export function monthLabel(index: number) {
  const zero = timelineStart.month - 1 + index;
  return `${timelineStart.year + Math.floor(zero / 12)}-${String((zero % 12) + 1).padStart(2, '0')}`;
}
export function monthAxis() {
  return Array.from({ length: timelineMonths }, (_, index) => {
    const label = monthLabel(index);
    return { index, year: Number(label.slice(0, 4)), label: `${Number(label.slice(5))}월` };
  });
}

export type ScheduleStatus = '정상' | '지연 확정' | '예상 변경' | '변경 · CH-01' | '검토 필요' | '영향 미확인';
export interface ScheduleRow {
  name: string;
  basis: string;
  owner: string;
  status: ScheduleStatus;
  baseline: [number, number];
  /** null = 현재 예상일 미확정 */
  forecast: [number, number] | null;
  actual?: string;
  changed?: boolean;
  milestone?: { label: string };
  precondition?: string;
  links?: string;
  evidence?: EvidenceKey;
}

export const schedule: ScheduleRow[] = [
  { name: '사업시행인가', basis: '법정 절차', owner: '인허가팀', status: '지연 확정', baseline: [1, 1], forecast: [2, 2], evidence: 'permit' },
  { name: '시공사 계약·설계', basis: '사업 내부 계획', owner: '공사팀', status: '정상', baseline: [2, 4], forecast: [2, 4] },
  { name: '관리처분인가', basis: '법정 절차', owner: '인허가팀', status: '예상 변경', baseline: [4, 4], forecast: [5, 5], evidence: 'permit' },
  { name: '본PF 최초 인출', basis: '금융·계약 조건', owner: '금융팀', status: '변경 · CH-01', baseline: [4, 4], forecast: [7, 7], changed: true,
    links: '착공 · 브릿지 대출 만기 · 자금 전망(2027-03~06)', evidence: 'ch01' },
  { name: '이주·철거', basis: '사업 내부 계획', owner: '사업개발팀', status: '정상', baseline: [5, 10], forecast: [6, 11] },
  { name: '착공', basis: '금융·계약 조건', owner: '공사팀', status: '검토 필요', baseline: [6, 6], forecast: null,
    precondition: '본PF 최초 인출 · 관리처분인가', links: '본PF 최초 인출 · 관리처분인가 · 공사비 1회차 지급', evidence: 'pf' },
  { name: '브릿지 대출 만기', basis: '금융·계약 조건', owner: '금융팀', status: '검토 필요', baseline: [6, 6], forecast: [6, 6],
    milestone: { label: '만기 5/31' }, links: '본PF 최초 인출 · 브릿지 잔액', evidence: 'bridge' },
  { name: '일반분양', basis: '사업 내부 계획', owner: '사업개발팀', status: '영향 미확인', baseline: [11, 11], forecast: [12, 12] },
];

/** 선택한 일정과 함께 강조할 연결 일정. */
const scheduleLinks: Record<number, number[]> = { 0: [2], 2: [0, 5], 3: [5, 6], 5: [3, 2], 6: [3] };
export function linkedSchedule(selected: number) {
  return scheduleLinks[selected] ?? [];
}

export function periodLabel([start, end]: [number, number]) {
  return start === end ? monthLabel(start) : `${monthLabel(start)} ~ ${monthLabel(end)}`;
}

export type Tone = 'brown' | 'sand' | 'muted' | 'error' | 'neutral';
export function scheduleTone(status: ScheduleStatus): Tone {
  if (status.includes('변경')) return 'brown';
  if (/검토|미확인|지연/.test(status)) return 'sand';
  return 'muted';
}

/** 간트 한 행의 위치(%)와 꼬리표. */
export function ganttGeometry(row: ScheduleRow) {
  const unit = 100 / timelineMonths;
  const pct = (months: number) => `${(months * unit).toFixed(4)}%`;
  const [bStart, bEnd] = row.baseline;
  const shift = row.forecast ? row.forecast[0] - bStart : 0;
  const tag = row.milestone ? row.milestone.label : !row.forecast ? '미확정' : shift > 0 ? `+${shift}개월` : '';
  const tagEnd = row.forecast ? row.forecast[1] : bEnd + 1;
  return {
    baseline: { left: pct(bStart), width: pct(bEnd - bStart + 1) },
    forecast: row.forecast && !row.milestone ? { left: pct(row.forecast[0]), width: pct(row.forecast[1] - row.forecast[0] + 1) } : null,
    unconfirmed: row.forecast ? null : { left: pct(bStart), width: pct(2) },
    gap: row.forecast && row.forecast[0] > bEnd + 1 ? { left: pct(bEnd + 1), width: pct(row.forecast[0] - bEnd - 1) } : null,
    milestone: row.milestone ? { left: `calc(${pct(bStart + 0.5)} - 8px)` } : null,
    tag: tag ? { text: tag, left: pct(tagEnd + 1), tone: (row.milestone ? 'error' : !row.forecast || row.changed ? 'brown' : 'neutral') as Tone } : null,
    today: pct(todayIndex),
  };
}

export type RiskStatus = '담당 미지정' | '조치 중' | '모니터링' | '영향 확인 중';
export interface Risk {
  id: string;
  title: string;
  source: '시스템 제시' | '직접 등록';
  cause: string;
  fund: string;
  impact: string;
  owner: string | null;
  due: string | null;
  status: RiskStatus;
  schedule: number;
  evidence?: EvidenceKey;
}
export const risks: Risk[] = [
  { id: 'R-01', title: '브릿지 만기 전 본PF 인출 미확정', source: '시스템 제시', cause: '본PF 최초 인출 2027-03 → 2027-06', fund: '브릿지 대출 300억 · 만기 2027-05-31',
    impact: '만기 연장 또는 추가 자금 필요', owner: null, due: null, status: '담당 미지정', schedule: 3, evidence: 'bridge' },
  { id: 'R-02', title: '착공 선행조건 미충족 가능', source: '시스템 제시', cause: '본PF 인출 · 관리처분인가 지연', fund: '공사비 1회차 지급 2027-04',
    impact: '착공일 검토 필요', owner: '공사팀', due: '2026-12-20', status: '조치 중', schedule: 5, evidence: 'pf' },
  { id: 'R-03', title: '조합원 분양가 협의 지연', source: '직접 등록', cause: '관리처분 계획 준비', fund: '분양수입 가정',
    impact: '관리처분인가 일정', owner: '사업개발팀', due: '2027-01-15', status: '모니터링', schedule: 2, evidence: 'permit' },
  { id: 'R-04', title: '철근 자재 납품 지연', source: '직접 등록', cause: '시공사 통보', fund: '연결 자금 없음',
    impact: '설치·검사 영향 · 준공 영향은 여유기간 확인 후 판정', owner: '공사팀', due: '2027-02-28', status: '영향 확인 중', schedule: 1 },
];
export const riskOwners = ['금융팀', '사업개발팀', '공사팀', '인허가팀'] as const;
export interface Assignment { owner: string; due: string }

/** 담당·기한을 지정하면 '담당 미지정' 위험은 '조치 중'이 된다. */
export function riskView(risk: Risk, assignment?: Assignment) {
  const status: RiskStatus = assignment ? '조치 중' : risk.status;
  return {
    ...risk,
    status,
    owner: assignment?.owner ?? risk.owner,
    due: assignment?.due ?? risk.due,
    needsAssignment: !assignment && !risk.owner,
    tone: (status === '담당 미지정' ? 'sand' : status === '조치 중' ? 'brown' : 'muted') as Tone,
  };
}

export interface ForecastRow { item: string; baseline: string; actual: string; before: string; after: string; delta: string }
/** 기준계획·확인 실적·최신 전망. before = CH-01 반영 전, after = 재계산 후. 단위 억원. */
export const forecast: ForecastRow[] = [
  { item: '사업손익', baseline: '403억', actual: '해당 없음', before: '403억', after: '376억', delta: '−27억' },
  { item: '최초 부족월', baseline: '2027-02', actual: '해당 없음', before: '2027-02', after: '2027-02', delta: '변화 없음' },
  { item: '최초 부족액', baseline: '11억', actual: '해당 없음', before: '11억', after: '11억', delta: '변화 없음' },
  { item: '최대 차입잔액', baseline: '406억 · 2027-09', actual: '해당 없음', before: '406억 · 2027-09', after: '448억 · 2027-05', delta: '+42억 · 4개월 앞당김' },
  { item: 'PF 한도 초과 부족액', baseline: '0억', actual: '해당 없음', before: '0억', after: '미산정', delta: '본PF 약정 조건 미확정' },
];
export function deltaTone(delta: string): Tone {
  if (delta === '변화 없음') return 'muted';
  return delta.includes('미확정') ? 'sand' : 'brown';
}

export const costs = [
  { label: '승인 사업비', value: '1,841억', note: '기준계획 v1' },
  { label: '계약 확정액', value: '1,120억', note: '시공·설계 계약' },
  { label: '실지급액', value: '212억', note: '2026-11 말 확인' },
  { label: '남은 예상비용', value: '1,656억', note: '최신 전망' },
  { label: '완료 예상 총사업비', value: '1,868억', note: '+27억 · 금융비 증가' },
];

export type MonthState = '' | 'missing' | 'changed' | 'peak';
export interface MonthRow { month: string; payment: string; receipt: string; pf: string; bridge: string; balance: string; state: MonthState }
const base: MonthRow[] = [
  { month: '2026-11', payment: '38', receipt: '확인된 0원', pf: '0', bridge: '300', balance: '+128', state: '' },
  { month: '2026-12', payment: '미입력', receipt: '확인된 0원', pf: '0', bridge: '300', balance: '미산정', state: 'missing' },
  { month: '2027-01', payment: '45', receipt: '0', pf: '0', bridge: '300', balance: '+41', state: '' },
  { month: '2027-02', payment: '52', receipt: '0', pf: '0', bridge: '300', balance: '−11', state: '' },
];
export const monthsBefore: MonthRow[] = [...base,
  { month: '2027-03', payment: '60', receipt: '0', pf: '400', bridge: '300', balance: '+329', state: '' },
  { month: '2027-04', payment: '64', receipt: '0', pf: '0', bridge: '300', balance: '+265', state: '' },
  { month: '2027-05', payment: '66', receipt: '0', pf: '0', bridge: '만기 · 상환 300', balance: '−101', state: '' },
  { month: '2027-06', payment: '70', receipt: '0', pf: '0', bridge: '0', balance: '−171', state: '' },
];
export const monthsAfter: MonthRow[] = [...base,
  { month: '2027-03', payment: '60', receipt: '0', pf: '400 → 0', bridge: '300', balance: '−71', state: 'changed' },
  { month: '2027-04', payment: '64', receipt: '0', pf: '0', bridge: '300', balance: '−135', state: 'changed' },
  { month: '2027-05', payment: '66', receipt: '0', pf: '0', bridge: '만기 · 상환 300', balance: '−448', state: 'peak' },
  { month: '2027-06', payment: '70', receipt: '0', pf: '0 → 520', bridge: '0', balance: '+2', state: 'changed' },
];
export const monthTag: Record<MonthState, string> = { '': '', missing: '실적 미입력', changed: '차이', peak: '최대 차입' };

export function monthExplanation(row: MonthRow, index: number, recalculated: boolean) {
  if (!recalculated && index >= 4) return 'CH-01 반영 전 계산입니다 · 재계산하면 PF 인출이 2027-06으로 옮겨진 흐름으로 바뀝니다';
  if (row.state === 'changed') return '본PF 최초 인출 예상일 변경(CH-01)으로 PF 인출 시점이 바뀌었습니다';
  if (row.state === 'peak') return '브릿지 만기 상환과 공사비 지급이 겹쳐 잔액이 가장 낮습니다';
  if (row.state === 'missing') return '12월 사업비 실지급이 아직 입력되지 않아 잔액을 산정하지 않았습니다';
  return '기준계획과 같은 흐름입니다';
}

export type EvidenceKey = 'ch01' | 'pf' | 'bridge' | 'permit' | 'actual';
export const evidence: Record<EvidenceKey, { title: string; source: string; date: string; version: string; reason: string; record: string; links: string }> = {
  ch01: { title: 'CH-01 · 본PF 최초 인출 예상일 변경', source: '대주 회신 공문 (합성)', date: '2026-12-08', version: '기준계획 v1 이후 최신 전망',
    reason: '대주 심사 일정 지연으로 최초 인출 예상월 2027-03 → 2027-06', record: '2026-12-08 15:20 · 금융팀 기록', links: '착공 · 브릿지 대출 만기 · 자금 전망 2027-03~06 · 위험 R-01' },
  pf: { title: '본PF 약정 조건 · 착공 선행조건', source: '본PF 약정서 초안 (합성)', date: '2026-10-30', version: '초안 v2 · 미확정',
    reason: '최초 인출은 관리처분인가와 착공 신고 이후 가능', record: '2026-11-24 · 기준계획 등록 시 연결', links: '착공 · 본PF 최초 인출 · 위험 R-02' },
  bridge: { title: '브릿지 대출 약정 · 만기 조건', source: '브릿지 대출 약정서 (합성)', date: '2026-05-31', version: '확정',
    reason: '만기 2027-05-31, 본PF 인출금으로 상환 예정', record: '2026-11-24 · 기준계획 등록 시 연결', links: '브릿지 대출 만기 · 위험 R-01 · 자금 2027-05' },
  permit: { title: '사업시행인가 · 관리처분인가 일정', source: '구청 협의 기록 (합성)', date: '2026-11-10', version: '협의 회차 3',
    reason: '보완 요청으로 인가 예상월 1개월 지연', record: '2026-11-12 · 인허가팀 기록', links: '사업시행인가 · 관리처분인가 · 위험 R-03' },
  actual: { title: '2026-12 사업비 실지급', source: '미입력', date: '—', version: '—',
    reason: '실적이 입력되지 않아 확인된 0원과 구분해 미산정으로 둡니다', record: '—', links: '경제성·자금 2026-12' },
};

export const decisionAtRegistration = {
  date: '2026-11-19', title: '검토 계속 → 관리 사업 등록',
  rows: [['기준판본', '기준계획 v1'], ['계산', '#A-03 · 최대 차입 406억'], ['개발안', 'B안 v1 · 138세대'], ['금융', '기본 조건 · PF 5.8%'],
    ['메모', '공사비 상승 시 PF 한도 초과 · 시공사 공사비 확정 조건으로 재검토']] as [string, string][],
};
