// Read-only presentation fixtures; not a second registry, storage API or product wire model.
export type Proposal={key:string;name:string;site:string|null;decision:'검토 계속'|'보류'|'미선택';memo:string;archived:boolean};
export const initialProposals:readonly Proposal[]=[
 {key:'preview-1',name:'한강 북측 제안',site:null,decision:'검토 계속',memo:'공식 식별을 확인한 뒤 검토',archived:false},
 {key:'preview-2',name:'중앙역 제안',site:'중앙역 사업지 예시',decision:'보류',memo:'원가 범위 추가 확인',archived:false},
 {key:'preview-3',name:'중앙역 제안',site:'중앙역 사업지 예시',decision:'미선택',memo:'독립 대안 · 다른 메모',archived:false},
];
export const conditions={normal:'정상 합성 예시',save_error:'저장 실패 예시',stale:'이전 결과 무효',restore:'입력만 복원한 예시',source_error:'자료 조회 실패',empty:'조건 일치 제안 0건'} as const;
export type Condition=keyof typeof conditions;
export function registerProposal(rows:readonly Proposal[],name:string,key:string):Proposal[]{return [...rows,{key,name:name.trim(),site:null,decision:'미선택',memo:'',archived:false}]}
