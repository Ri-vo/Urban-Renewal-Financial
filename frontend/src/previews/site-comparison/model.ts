// P19/P29 synthetic UI projection. Restricted values/URLs are absent, including in evidence dialogs.
export type SiteKey='a'|'b'|'c';
export const sites=[{key:'a',name:'서울권 후보',type:'재개발',identity:'공식 식별 확인 예시'},{key:'b',name:'인천권 후보',type:'유형 미확인',identity:'공식 식별 미확인'},{key:'c',name:'부산권 후보',type:'재건축',identity:'공식 식별 확인 예시'}] as const;
export const states={normal:'정상·일부 셀 비교불가',definition:'면적 정의 불일치',date:'기준일 불일치',rights:'표시·비교 권리 미확인',coverage:'자료 범위 불일치',zero:'명시 0·값 미확인',source_error:'일부 원천 조회 실패',outside:'일부 자료 범위 밖',empty:'조건 일치 0건',stale:'일부 이전 수치 무효',all_blocked:'정량 셀 전체 제한',map_error:'지도 사용 불가'} as const;
export type State=keyof typeof states;
export type Cell={value:number|null;reason:string;next:string;source:string|null;asOf:string|null};
export function areaCell(key:SiteKey,state:State,invalid:ReadonlySet<SiteKey>=new Set()):Cell{
 const blocked=(reason:string,next:string):Cell=>({value:null,reason,next,source:null,asOf:null});
 if(invalid.has(key)||(state==='stale'&&key==='a'))return blocked('이전 수치 무효 · 입력/자료 변경','현재 자료 재확인');
 if(state==='all_blocked')return blocked('정의·시점·권리 확인 필요','비교 조건 확인');
 if(key==='b')return blocked(state==='source_error'?'자료 조회 실패 · 정상 0건 아님':state==='outside'?'자료 범위 밖':state==='zero'?'값 미확인 · 0 아님':'면적 정의·표시/비교 권리 미확인',state==='source_error'?'자료 재조회 필요':'정의·범위·권리 확인');
 if(key==='c'&&['definition','date','rights','coverage'].includes(state))return blocked(({definition:'면적 정의 불일치',date:'기준일 불일치',rights:'표시·비교 권리 미확인',coverage:'자료 범위 불일치'} as Record<string,string>)[state],'해당 셀의 비교 조건 확인');
 return {value:key==='a'?(state==='zero'?0:12000):15000,reason:'동등 정의·시점·범위·비교 권리를 확인한 합성 예시',next:'출처·정의 확인',source:`합성 공개 자료 ${key==='a'?'가':'다'}`,asOf:'2026-09-30'};
}
export const areaText=(c:Cell)=>c.value===null?'비교불가':`${c.value.toLocaleString('en-US')} ㎡`;
