import { useEffect, useState } from 'react';
import { z } from 'zod';
import { useWorkspace } from '../../shared/design/WorkspaceShell';
import { Management165, type ManagementTab165, type ManagementData165 } from '../peak-165/Management165';

const textOrNull = z.string().nullable();
const milestone = z.object({
  id:z.string(),name:z.string(),category:z.string(),baseline_date:textOrNull,forecast_date:textOrNull,
  actual_date:textOrNull,owner:textOrNull,status:z.string(),evidence:textOrNull,
  predecessors:z.array(z.string()),
}).passthrough();
const risk = z.object({
  id:z.string(),cause:z.string(),impact:z.string(),status:z.string(),
  milestone_id:textOrNull,change_id:textOrNull,finance_ref:textOrNull,owner:textOrNull,
  due_date:textOrNull,mitigation_action:textOrNull,action_status:z.string(),
  resolution_evidence:textOrNull,
}).passthrough();
const actual = z.object({ month:z.string(),values:z.record(z.string(),
  z.object({status:z.enum(['missing','confirmed','unsupported']),value:z.number().nullable()})) });
const projectSchema = z.object({
  id:z.string(),baseline_version:z.number().int().positive(),forecast_version:z.number().int().positive(),
  registration:z.object({
    proposal_id:z.string(),management_start_date:z.string(),owner:textOrNull.optional(),
    site:z.record(z.string(),z.unknown()),
  }).passthrough(),
  milestones:z.record(z.string(),milestone),
  risks:z.record(z.string(),risk),
  actuals:z.record(z.string(),actual),
  calculations:z.record(z.string(),z.unknown()).optional(),
}).passthrough();
const historySchema = z.array(z.object({
  id:z.string(),entity:z.string(),field:z.string(),reason:z.string(),timestamp:z.string(),
}).passthrough());
type Project = z.infer<typeof projectSchema>;
type History = z.infer<typeof historySchema>;
type State =
  | { status:'loading'|'unconfigured'|'error'; project:null; changes:History }
  | { status:'ready'; project:Project; changes:History };

async function read(url:string,signal:AbortSignal):Promise<unknown> {
  const result=await fetch(url,{signal,headers:{Accept:'application/json'}});
  if (result.status===503) throw new Error('management_unconfigured');
  if (!result.ok) throw new Error('management_http_'+result.status);
  return result.json() as Promise<unknown>;
}
function projectTitle(project:Project) {
  const site=project.registration.site;
  for(const key of ['display_name','site_name','name']) {
    const value=site[key];
    if(typeof value==='string'&&value.trim()) return value;
  }
  return '등록 제안 · '+project.registration.proposal_id;
}
function monthsFor(project:Project) {
  const dates = Object.values(project.milestones)
    .flatMap(item=>[item.baseline_date,item.forecast_date,item.actual_date])
    .filter((v):v is string=>!!v&&/^\d{4}-\d{2}-\d{2}$/.test(v)).sort();
  if (!dates.length) return [] as string[];
  const first=dates[0].slice(0,7);
  const end=dates[dates.length-1].slice(0,7);
  const cursor=new Date(first+'-01T00:00:00Z');
  const months:string[]=[];
  while(months.length<24) {
    const month=cursor.toISOString().slice(0,7); months.push(month);
    if(month===end) break;
    cursor.setUTCMonth(cursor.getUTCMonth()+1);
  }
  return months;
}
function toView(project:Project, changes:History):ManagementData165 {
  return {
    id:project.id,title:projectTitle(project),proposalId:project.registration.proposal_id,
    baselineVersion:project.baseline_version,forecastVersion:project.forecast_version,
    owner:project.registration.owner??null,startDate:project.registration.management_start_date,
    milestones:Object.values(project.milestones).map(item=>({
      id:item.id,name:item.name,category:item.category,
      baseline:item.baseline_date,forecast:item.forecast_date,actual:item.actual_date,
      owner:item.owner,status:item.status,predecessors:item.predecessors,evidence:item.evidence,
    })),
    risks:Object.values(project.risks).map(item=>({
      id:item.id,cause:item.cause,impact:item.impact,status:item.status,
      owner:item.owner,due:item.due_date,milestoneId:item.milestone_id,financeRef:item.finance_ref,
      mitigation:item.mitigation_action,
    })),
    changes:changes.map(item=>({
      id:item.id,title:item.entity+' · '+item.field,reason:item.reason,time:item.timestamp,
    })),
    actuals:Object.values(project.actuals).flatMap(item=>Object.entries(item.values).map(([key,value])=>({
      month:item.month,key,status:value.status,value:value.value,
    }))),
  };
}

export function ManagementController({active}:{active:boolean}) {
  const {managementProjectId,navigate,reloadManagement}=useWorkspace();
  const [state,setState]=useState<State>({status:'loading',project:null,changes:[]});
  const [revision,setRevision]=useState(0);
  const [tab,setTab]=useState<ManagementTab165>('schedule');
  const [milestoneId,setMilestoneId]=useState<string|null>(null);
  const [riskId,setRiskId]=useState<string|null>(null);
  const [month,setMonth]=useState<string|null>(null);
  const [owner,setOwner]=useState('');
  const [due,setDue]=useState('');
  const [saving,setSaving]=useState(false);
  const [message,setMessage]=useState('');

  useEffect(()=>{
    if(!active||!managementProjectId)return;
    const abort=new AbortController();
    setState({status:'loading',project:null,changes:[]});
    setMessage('');
    void(async()=>{
      try {
        const id=encodeURIComponent(managementProjectId);
        const project=projectSchema.parse(await read('/api/management/projects/'+id,abort.signal));
        let changes:History=[];
        try {changes=historySchema.parse(await read('/api/management/projects/'+id+'/history',abort.signal));}
        catch {if(!abort.signal.aborted)setMessage('변경 기록을 확인하지 못했습니다 · 사업 기록과 별도입니다');}
        if(!abort.signal.aborted)setState({status:'ready',project,changes});
      } catch(error) {
        if(!abort.signal.aborted)setState({
          status:error instanceof Error&&error.message==='management_unconfigured'?'unconfigured':'error',
          project:null,changes:[],
        });
      }
    })();
    return()=>abort.abort();
  },[active,managementProjectId,revision]);

  const project=state.status==='ready'?state.project:null;
  const view=project?toView(project,state.changes):null;
  const selectedRisk=project?Object.values(project.risks).find(item=>item.id===riskId)??Object.values(project.risks)[0]:null;
  useEffect(()=>{
    setOwner(selectedRisk?.owner??'');
    setDue(selectedRisk?.due_date??'');
  },[selectedRisk?.id,selectedRisk?.owner,selectedRisk?.due_date]);

  async function saveRisk() {
    if(!project||!selectedRisk||!managementProjectId||saving||!owner.trim())return;
    setSaving(true);setMessage('담당자와 기한을 저장하는 중입니다');
    try {
      const id=encodeURIComponent(managementProjectId);
      const reply=await fetch('/api/management/projects/'+id+'/risks/'+encodeURIComponent(selectedRisk.id),{
        method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},
        body:JSON.stringify({
          expected_version:project.forecast_version,cause:selectedRisk.cause,impact:selectedRisk.impact,
          status:selectedRisk.status,milestone_id:selectedRisk.milestone_id,
          change_id:selectedRisk.change_id,finance_ref:selectedRisk.finance_ref,
          owner:owner.trim(),due_date:due||null,mitigation_action:selectedRisk.mitigation_action,
          action_status:selectedRisk.action_status,resolution_evidence:selectedRisk.resolution_evidence,
          reason:'사업관리 화면에서 담당·기한 지정',
        }),
      });
      if(!reply.ok){
        setMessage(reply.status===409?'변경 충돌 · 사업 데이터를 다시 확인해 주세요':
          reply.status===503?'사업관리 저장소 미설정 · 저장하지 못했습니다':
          '담당·기한 저장 실패 · 변경 사항을 반영하지 않았습니다');
        if(reply.status===409)setRevision(x=>x+1);
        return;
      }
      setMessage('담당·기한 저장 요청이 완료되었습니다 · 서버 기록을 다시 확인합니다');
      setRevision(x=>x+1);reloadManagement();
    } catch {setMessage('서버 응답 확인 실패 · 중복 요청 전에 실제 기록을 확인하세요');}
    finally {setSaving(false);}
  }

  if(!active)return null;
  if(!managementProjectId)return <section className="v165-management v165-empty">관리 사업을 선택하세요 · 업무 홈의 관리 사업 목록에서 열 수 있습니다</section>;
  if(state.status!=='ready'||!view||!project)return <section className="v165-management v165-empty" role="status">
    {state.status==='loading'?'사업관리 자료를 조회하는 중입니다':
      state.status==='unconfigured'?'사업관리 저장소 미설정 · 조회할 수 없습니다':
      '관리 사업 조회 실패 · 이전 정보는 표시하지 않습니다'}
    {state.status!=='loading'&&<button type="button" onClick={()=>setRevision(x=>x+1)}>다시 조회</button>}
  </section>;
  return <Management165 project={view} tab={tab} onTab={setTab} months={monthsFor(project)}
    selectedMilestone={milestoneId} onMilestone={setMilestoneId}
    selectedRisk={riskId} onRisk={setRiskId}
    riskOwner={owner} onRiskOwner={setOwner} riskDue={due} onRiskDue={setDue}
    onSaveRisk={()=>void saveRisk()} saving={saving}
    selectedMonth={month} onMonth={setMonth} message={message}
    onHome={()=>navigate('home')}
  />;
}
