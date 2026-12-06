// D11 design fixture only. F13, F14, F15, and F17 are removed; F10 is an assumption-based simulation.
export type View = 'project' | 'association' | 'contractor' | 'stage';
export type Fixture = 'baseline' | 'stale' | 'unknown' | 'zero' | 'restricted' | 'source_error';
export type Support = 'reuse' | 'conditional' | 'read_only';
export type Evidence = 'assumed' | 'observed' | 'unknown';
export type Value = {kind:'known'; amount:number; unit:string} | {kind:'unknown'};

export interface Field {
  id:string; view:View; label:string; subject:string; support:Support;
  value?:Value; evidence:Evidence; source:string; edition:string; asOf:string;
  coverage:string; rights:'permitted'|'unverified'|'restricted'; note:string;
}

export const viewMeta:Record<View,{label:string;question:string;next:string;intro:string}> = {
  project:{label:'프로젝트 수지',question:'이 Plan의 지원 계정에서 어떤 현금 흐름을 검토할 수 있나?',next:'지원 계정과 가정을 확인',intro:'사업시행자 관점 · 가정 Run의 일부 계정만'},
  association:{label:'조합·권리',question:'어떤 권리값이 원문으로 확인됐고 가정 기반 추정 분담금은 얼마인가?',next:'원문 판본·열람권 및 시뮬레이션 가정 확인',intro:'조합 원문과 가정 기반 추정 시뮬레이션 분리 · 법적 권리 확정 아님'},
  contractor:{label:'시공사 관점',question:'발주자 비용과 도급자 매출을 구분했나?',next:'계약 범위 확인',intro:'동일 계약의 주체별 표기 · 계약금액과 판본 확인'},
  stage:{label:'정비 단계',question:'현재 확인된 사업 단계와 계획 판본은 무엇인가?',next:'고시·계획 원문 대조',intro:'고시 판본별 사업 단계와 정비 전후 건축계획 확인'},
};

const assumed={evidence:'assumed',source:'합성 Fixture · 사용자 가정',edition:'Plan v3 / Run r3',asOf:'2026-11-10',coverage:'선택한 시나리오의 지원 계정',rights:'permitted'} as const;
const noSource={evidence:'unknown',source:'공식 원문 미연결',edition:'판본 미확인',asOf:'미확인',coverage:'확인 가능한 값 없음',rights:'unverified'} as const;
export const fields:Field[]=[
  {id:'F01',view:'project',label:'Site / Plan / Run 결속',subject:'프로젝트',support:'reuse',...assumed,note:'Site s-demo · Plan v3 · Scenario v2 · Run r3; 다른 판본 합산 금지'},
  {id:'F02',view:'stage',label:'사업유형·참여주체·사업 단계',subject:'행정·사업',support:'conditional',...noSource,note:'사업유형과 주체·단계는 각각의 원문 판본 필요'},
  {id:'F03',view:'project',label:'계획 물량',subject:'프로젝트',support:'conditional',value:{kind:'known',amount:120,unit:'세대'},...assumed,note:'합성 Plan의 세대 수; 인가 세대 수 아님'},
  {id:'F04',view:'project',label:'명시된 일반분양 수입',subject:'프로젝트 수입',support:'reuse',value:{kind:'known',amount:312,unit:'억 원'},...assumed,note:'명시한 수입 계정만. 조합원별 권리·분담금이 아님'},
  {id:'F05',view:'project',label:'직접공사비 가정',subject:'시행자 비용',support:'reuse',value:{kind:'known',amount:186,unit:'억 원'},...assumed,note:'계약상 도급액·시공사 내부 실행원가와 다름'},
  {id:'F06',view:'project',label:'월말 미충당 부족',subject:'프로젝트 금융',support:'reuse',value:{kind:'known',amount:0,unit:'억 원'},...assumed,note:'유효한 0 가정 Run; PF 승인·월중 유동성 판정 아님'},
  {id:'F07',view:'association',label:'종전자산 평가총액',subject:'조합 원문',support:'read_only',value:{kind:'unknown'},...noSource,note:'확인된 감정평가 원문이 있을 때에만 읽기 전용'},
  {id:'F08',view:'association',label:'종후자산 추산/평가',subject:'조합 원문',support:'read_only',value:{kind:'unknown'},...noSource,note:'종전과 범위·시점이 다른 값은 직접 비교 금지'},
  {id:'F09',view:'association',label:'비례율',subject:'조합 원문',support:'read_only',value:{kind:'unknown'},...noSource,note:'공식 원문에 명시된 값만 열람; 신규 산식 없음'},
  {id:'F10',view:'association',label:'추정 권리가액·분담금 시뮬레이션',subject:'가정 시뮬레이션',support:'conditional',value:{kind:'known',amount:180000000,unit:'원'},...assumed,note:'C1·Finance·시장 참고값과 사용자 가정 기반 추정; 실제 소유권·확정 분담금 아님'},
  {id:'F11',view:'association',label:'조합 수입·사업비 총액',subject:'조합 회계',support:'conditional',value:{kind:'unknown'},...noSource,note:'프로젝트 수지와 계정 범위·귀속·기간이 다름'},
  {id:'F12',view:'contractor',label:'도급 계약금액 / 공사비',subject:'발주자 ↔ 도급자',support:'read_only',value:{kind:'unknown'},...noSource,note:'같은 계약의 비용/매출 관점; 프로젝트 매출에 더하지 않음'},
  {id:'F16',view:'stage',label:'인가·고시 이력',subject:'행정 기록',support:'reuse',...noSource,note:'고시 판본별 원문 확보 상태'},
];

export const projectEvidenceFields: Field[] = [
  {id:'F18',view:'stage',label:'정비 전후 건축 정보',subject:'현황·건축계획',support:'read_only',...noSource,note:'기존 기록과 승인 계획의 판본별 범위'},
];

export function byView(view:View){return fields.filter(f=>f.view===view)}

export function presentation(field:Field,fixture:Fixture):{text:string;status:string;note:string} {
  if(field.rights==='restricted'||(fixture==='restricted'&&field.support==='read_only')) return {text:'열람 제한',status:'이용 제한',note:'접근권·재배포권 확인 전 값 숨김'};
  if(fixture==='source_error'&&field.support==='read_only') return {text:'표시 보류',status:'원천 장애',note:'원천 응답 실패는 값 0이 아님'};
  if(fixture==='stale'&&(field.view==='project'||field.id==='F10')&&(field.support==='reuse'||field.support==='conditional')) return {text:'표시 보류',status:'이전 판본',note:'Plan v4와 Run r3 불일치. 재계산 전 이전 숫자 숨김'};
  if(fixture==='unknown') return {text:'값 미확인',status:'미확인',note:'결측을 0으로 대입하지 않음'};
  if(field.value?.kind==='known'){
    const amount=fixture==='zero'&&field.id==='F04'?0:field.value.amount;
    return {text:`${new Intl.NumberFormat('ko-KR').format(amount)} ${field.value.unit}`,status:field.evidence==='assumed'?'범위 제한':'근거 확인',note:amount===0?'명시된 유효 0 · 결과의 범위 확인 필요':field.note};
  }
  if(field.value?.kind==='unknown') return {text:'값 미확인',status:'미확인',note:field.note};
  return {text:field.id==='F01'?'Site s-demo · Plan v3 · Run r3':'판본 확인 필요',status:field.evidence==='unknown'?'미확인':'범위 제한',note:field.note};
}
