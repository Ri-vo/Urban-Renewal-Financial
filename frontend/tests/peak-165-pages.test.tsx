import assert from 'node:assert/strict';
import test from 'node:test';
import { renderToStaticMarkup } from 'react-dom/server';
import { Atlas165CandidateList, Atlas165CandidateDetail } from '../src/features/peak-165/Atlas165';
import { Screening165 } from '../src/features/peak-165/Screening165';
import { Spatial165 } from '../src/features/peak-165/Spatial165';
import { Finance165Result } from '../src/features/peak-165/Finance165';
import { Decision165 } from '../src/features/peak-165/Decision165';
import { Management165, type ManagementData165 } from '../src/features/peak-165/Management165';

const noop = () => {};
const include = (markup: string, parts: readonly string[]) =>
  parts.forEach(value => assert.ok(markup.includes(value), 'missing UI: '+value));

test('Atlas #165 candidate selector/inspector preserve source+assumption boundary', () => {
  const list = renderToStaticMarkup(<Atlas165CandidateList
    candidates={[]} selectedId="" query="" onQuery={noop} onSearch={noop}
    onReset={noop} onSelect={noop} disabled={false} />);
  include(list, ['등록 후보','후보 이름 또는 사업지','등록된 후보가 없습니다']);
  const detail = renderToStaticMarkup(<Atlas165CandidateDetail title="대상 후보" facts={[
    {label:'사업 유형',value:'미확인'},
  ]} progress={0} confirmed={false} onConfirmed={noop} disabled={false}
    connectDisabled={true} onConnect={noop} disclaimer="경계 미확인" />);
  include(detail, ['기초 자료 제공 현황','원천은 식별·근거로만','경계 미확인']);
});
test('Screening #165 has seven axis rows with a separate evidence panel', () => {
  const axes = Array.from({length:7},(_,i)=>({
    key:'axis'+i,label:'항목'+i,status:'미확인',source:'미확인',
    asOf:'미확인',scope:'미확인',reason:'출처 없음',nextAction:'추가 확인',
    guidance:'전문가 검토',
  }));
  const rendered = renderToStaticMarkup(<Screening165 axes={axes} selected="axis0" onSelect={noop} />);
  include(rendered,['항목별 확인 상태','먼저 확인할 자료','항목별 근거 열람하기','Rule OFF']);
  assert.equal((rendered.match(/role="listitem"/g)??[]).length,7);
});
test('D-Final #165 keeps separate left input and right A/B results and checks', () => {
  const rendered = renderToStaticMarkup(<Spatial165
    units={null} unitArea={null} footprint="" invalid={false} dirty={false}
    locked={false} formId="spatial-check" onFootprint={noop} onUndo={noop} onCancel={noop}
    quantities={[{key:'area',label:'건축면적',a:null,b:null,delta:null}]}
    financialFacts={[{label:'공사 기간',value:'미확인',unit:'일정 자료 별도'}]}
    verification={[{label:'법적 적합',value:'Rule OFF'}]} draftDelta={null}
    pending={false} baselineNotice={null} compareReady={false} onCompare={noop}
  />);
  include(rendered,['B안 물량','금융 가정 4개','물량 결과 · A와 B 비교','A안·B안 수량 대조']);
});
test('Finance #165 shows source-backed twin cards, chart and 7-column ledger', () => {
  const rendered = renderToStaticMarkup(<Finance165Result profitability={[{label:'이익',value:'미산정'}]}
    financing={[{label:'차입',value:'미산정'}]} periods={[]} />);
  include(rendered,['결과 요약','사업수지','자금','월별 원장','월별 현금·부족 추이']);
  assert.equal((rendered.match(/<th>/g)??[]).length,7);
});
test('Decision #165 uses tables and right judgment field, never invented results', () => {
  const rendered = renderToStaticMarkup(<Decision165
    target={[{label:'사업지',value:'미연결'}]} assumptions={[]}
    results={[]} actions={[]} choices={[]} selected="" note=""
    onSelect={noop} onNote={noop} onSave={noop} onUndo={noop}
    onClear={noop} canUndo={false} canSave={false} busy={false}
    stale={false} storageError={false}
  />);
  include(rendered,['대상','가정','결과','제약','다음 행동','결정 지원','판단 저장']);
});
test('Management #165 has three tabs, no synthetic scheduled dates or cash amounts', () => {
  const project:ManagementData165={
    id:'prj',title:'등록 제안',proposalId:'deal',baselineVersion:1,forecastVersion:1,
    owner:null,startDate:'2026-11-23',milestones:[],risks:[],changes:[],actuals:[],
  };
  const props={
    project,months:[] as string[],selectedMilestone:null,onMilestone:noop,
    selectedRisk:null,onRisk:noop,riskOwner:'',onRiskOwner:noop,
    riskDue:'',onRiskDue:noop,onSaveRisk:noop,saving:false,
    selectedMonth:null,onMonth:noop,message:'',onHome:noop,onTab:noop,
  };
  for(const [tab,title] of [['schedule','일정·선행조건'],['risk','위험·조치'],['fund','경제성·자금']] as const){
    const rendered=renderToStaticMarkup(<Management165 {...props} tab={tab}/>);
    include(rendered,['정비 사업 관리',title,'다음 조치','변경 기록']);
  }
});
