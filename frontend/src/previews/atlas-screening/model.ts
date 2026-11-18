// D4 synthetic design fixtures. No API calls, real-site coordinates or calculation engine.
import type { Source } from '../../features/site-selection/CandidateSelection';
export type Layout = 'a' | 'b';
export type Page = 'atlas' | 'screening' | 'research';
export const stateLabels = {
  normal: '정상 / 합성 예시', loading: '자료 조회 중', empty: '정상 0건', error: '원천 조회 실패',
  outside: '합성 시연 · 제공 범위 밖', rights: '좌표·권리 미확인', recorded: '과거 수집 자료 예시',
  stale: '구버전 자료', unsupported: '모델 미지원', missing: '필수 입력 부족',
} as const;
export type PreviewState = keyof typeof stateLabels;
export type Candidate = {
  id: string; name: string; district: string; type: string; area: number | null;
  referenceDate: string; retrievedAt: string; identity: string; document: string;
};
export const candidates: readonly Candidate[] = [
  {id:'MOCK-001',name:'상도 A 검토 후보',district:'서울 · 동작구',type:'재개발',area:24800,referenceDate:'2026-11-01',retrievedAt:'2026-11-02',identity:'공식 ID 미확인',document:'합성 문서 A / v1'},
  {id:'MOCK-002',name:'신길 B 검토 후보',district:'서울 · 영등포구',type:'재건축',area:18200,referenceDate:'2026-10-25',retrievedAt:'2026-10-26',identity:'공식 ID 확인 예시',document:'합성 문서 B / v2'},
  {id:'MOCK-003',name:'성수 C 검토 후보',district:'서울 · 성동구',type:'유형 미확인',area:null,referenceDate:'2026-10-20',retrievedAt:'2026-10-21',identity:'공식 ID 미확인',document:'문서 미확보'},
  {id:'MOCK-004',name:'유효 0 상태 표본',district:'합성 시험',type:'면적 0 명시',area:0,referenceDate:'2026-11-01',retrievedAt:'2026-11-02',identity:'공식 ID 미확인',document:'합성 면적 0 문서 / v1'},
];
// Boundary example reuses existing source field shape, without minting new wire enums.
export function sourceProjection(candidate: Candidate): NonNullable<Source['records']>[number] {
  return {site_id:candidate.id,version:'synthetic-d4-tsx-1',fields:{site_name:{value:candidate.name,evidence:{status:'synthetic',reference_date:candidate.referenceDate,retrieved_at:candidate.retrievedAt,spatial_scope:'합성 디자인 Fixture',unit:null}}}};
}
export function unavailable(state: PreviewState) { return ['loading','empty','error','outside'].includes(state); }
export function areaLabel(area: number | null, state: PreviewState) {
  return state === 'stale' ? '이전 값 숨김' : area === null ? '미확인 — 0 아님' : `${area.toLocaleString('en-US')} ㎡`;
}
export const messages: Record<PreviewState, string> = {
  normal:'합성 예시 자료를 표시합니다.',loading:'자료를 불러오는 중입니다.',empty:'조회는 정상 완료되었지만 확인할 후보가 없습니다.',
  error:'원천 조회 실패입니다. 후보가 0건이라는 의미가 아닙니다.',outside:'합성 상태 시연입니다. 실제 API의 0건·오류로 제공 범위 밖을 추정하지 않습니다.',
  rights:'실사업 좌표·표시권리 미확인. 목록과 문서 검토는 계속할 수 있습니다.',recorded:'과거 수집 표현의 합성 시연입니다. 실제 수집 기록이 아닙니다.',
  stale:'구버전 자료입니다. 이전 수치는 숨기고 출처를 다시 확인하세요.',unsupported:'지원 모델이 없습니다. 미산정은 0이 아닙니다.',missing:'필수 입력이 부족합니다. 미산정은 0이 아닙니다.',
};
export function axes(candidate: Candidate, state: PreviewState) {
  return [
    ['후보 목록','등록됨','합성 카탈로그 항목 · 투자 순위 아님'],
    ['공식 식별',candidate.identity,'식별 확인이 공식 경계·법적 적용을 뜻하지 않음'],
    ['공간 확인','미확인','실사업 좌표·공식 경계 미표시'],
    ['행정 판본',state==='stale'?'구버전':'기준일 확인',`${candidate.referenceDate} / ${candidate.document}`],
    ['법적 적용','Rule OFF','법적 상한 미확인 · 전문가 검토 필요'],
    ['금융 입력 적격','가정으로 분리','문서값을 승인된 금융 입력으로 자동 전환하지 않음'],
    ['시나리오 계산',state==='unsupported'?'모델 미지원':state==='missing'?'필수 입력 부족':state==='stale'?'이전 결과 무효':'미산정','계산 결과·실제 PF 적격성·투자 추천 없음'],
  ] as const;
}


// Presentation only: keep source identifiers/statuses intact for downstream consumers.
export function displayStatus(status: string): string {
  const labels: Record<string,string> = {
    'Rule OFF':'전문가 검토 필요',
    '공식 ID 미확인':'공식 사업 식별 미확인',
    '공식 ID 확인 예시':'공식 사업 식별 확인 예시',
  };
  return labels[status] ?? status;
}
