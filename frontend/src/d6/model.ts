// P16/P27 synthetic presentation projection. No legal rule activation or new API enum.
export const states={normal:'문서 관측·적용 미확인','404':'원문 위치 조회 실패',denied:'원문 접근 권한 없음',unknown:'원문 확보 여부 미확인',conflict:'판본·수치 충돌',stale:'이전 판단 근거',retired:'철회·변경 이력 예시',zero:'문서 관측값 0',legal_null:'법적 입력 미확보',adjacent:'공간 인접·적용 미확인'} as const;
export type ReaderState=keyof typeof states;
export type Context='Inspector'|'Screening'|'Brief';
export const contextLabels:Record<Context,string>={Inspector:'사업지 검토',Screening:'사전 검토',Brief:'검토 기록'};
export const returnLabels:Record<Context,string>={Inspector:'사업지 검토로 돌아가기',Screening:'사전 검토로 돌아가기',Brief:'검토 기록으로 돌아가기'};
export const entryLabels:Record<Context,string>={Inspector:'이 근거 확인',Screening:'적용 근거 확인',Brief:'당시 근거 보기'};
const info:Record<ReaderState,readonly[string,string,string]>={
 normal:['적용 조건 추가 확인 필요','관할·효력판본·법정 대지·예외·독립 검산이 연결되지 않았습니다.','필요한 적용 조건 확인'],
 '404':['원문 위치를 찾지 못했습니다','조회 실패는 법률이나 문서가 없다는 뜻이 아닙니다.','원 기관의 첨부 위치 확인'],
 denied:['원문 접근 권한이 없습니다','접근 제한은 사업 부적합 판정이 아닙니다.','열람 권한·제공 경로 확인'],
 unknown:['원문 확보 여부 미확인','첨부 존재 여부를 확정하지 않습니다.','문서명·기관·배포 위치 확인'],
 conflict:['판본별 수치가 상충합니다','최신 날짜나 평균으로 적용판본을 선택하지 않습니다.','효력일·변경범위·경과조치 확인'],
 stale:['당시 근거와 현재 근거를 구분하세요','과거 문서값과 계산 결과를 현재 결론으로 복원하지 않습니다.','현재 근거 다시 확인'],
 retired:['철회·변경 이력 확인이 필요합니다','후행 운영 상태의 합성 예시입니다. 과거 판단은 현행 유효값이 아닙니다.','현재 적용판본·철회 이력 확인'],
 zero:['문서 관측값 0과 법적 미확인을 구분하세요','명시된 문서값 0은 법적 적용값의 대체값이 아닙니다.','0의 출처·적용 범위 확인'],
 legal_null:['법적 판단에 필요한 입력이 없습니다','법적 상한은 미확인입니다. 임의의 0이나 적합 판정을 생성하지 않습니다.','법정 대지·판본·예외 입력 확보'],
 adjacent:['인접과 법적 적용은 다릅니다','공간 인접만으로 필지 중첩이나 해당 규정 적용을 확인할 수 없습니다.','공식 경계·필지 근거 확인'],
};
export function readerProjection(state:ReaderState){const [title,reason,next]=info[state];return {title,reason,next,documentValue:state==='stale'||state==='retired'?'과거 수치 숨김':state==='zero'?'0%':state==='conflict'?'예시 v1: 50% / v2: 60%':'50%',legalValue:null,ruleActive:false as const};}
