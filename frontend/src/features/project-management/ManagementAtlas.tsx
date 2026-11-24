import { lazy, Suspense, useEffect, useState } from 'react';
import { PageHeading, useWorkspace } from '../../shared/design/WorkspaceShell';
import { managementAtlasReference } from '../../shared/design/management-model';
import { loadProject } from './live';
import '../site-selection/atlas-parcel-integration.css';

const Map = lazy(() => import('../site-selection/atlas-parcel-map').catch(() => ({
  default: () => <p className="peak-status" role="status">필지 지도 모듈 조회 실패 · 등록 사업지 식별 정보는 유지합니다.</p>,
})));
type Reference = NonNullable<ReturnType<typeof managementAtlasReference>>;
type State = { status: 'loading' | 'unavailable' | 'error' } | { status: 'ready'; reference: Reference };
const noSelect = () => {};
export function ManagementAtlas() {
  const { page, managementAtlasProjectId } = useWorkspace();
  if (page !== 'atlas' || !managementAtlasProjectId) return null;
  return <ManagedReference key={managementAtlasProjectId} id={managementAtlasProjectId} />;
}
function ManagedReference({ id }: { id: string }) {
  const [state, setState] = useState<State>({ status: 'loading' });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setState({status:'loading'});
    void loadProject(id, abort.signal).then(project => {
      if (abort.signal.aborted) return;
      const reference = managementAtlasReference(project,id);
      setState(reference ? {status:'ready',reference} : {status:'unavailable'});
    }).catch(() => { if (!abort.signal.aborted) setState({status:'error'}); });
    return () => abort.abort();
  }, [id,revision]);
  return <div data-workspace-page="atlas">
    <div className="intro"><PageHeading title="후보 목록·지도">관리 사업의 등록 원천을 기준으로 참고 지도를 조회합니다.</PageHeading></div>
    <div className="actions"><a className="peak-button" href={`#/management/${id}`}>관리 사업으로 돌아가기</a></div>
    {state.status !== 'ready' ? <p className="peak-status" role="status">{state.status === 'loading' ? '등록 사업지 확인 중' : state.status === 'unavailable' ? '등록 사업지·원천 판본 결속 미확인 · 다른 후보로 대체하지 않습니다' : '관리 사업 조회 실패 · 이전 사업지를 표시하지 않습니다'} {state.status === 'error' && <button type="button" className="secondary" onClick={()=>setRevision(v=>v+1)}>다시 조회</button>}</p> :
      <section className="card d4-atlas-layout">
        <div className="d4-candidate-list"><h3>등록 사업지</h3><p>{state.reference.siteId}</p><p className="muted">참고 조회 전용 · 검토안과 금융 입력은 변경하지 않습니다.</p></div>
        <aside className="d4-inspector"><h3>등록 당시 원천</h3><dl className="d4-candidate-facts"><div><dt>사업지 판본</dt><dd>{state.reference.siteVersion}</dd></div><div><dt>원천 판본</dt><dd>{state.reference.sourceVersion}</dd></div></dl><details><summary>등록 스냅샷</summary><p>{state.reference.snapshot}</p></details><p className="muted">지도는 현재 조회된 참고 자료입니다. 등록 당시 경계와 동일하거나 공식 필지 소속이 확정되었다는 뜻이 아닙니다.</p></aside>
        <div className="d4-atlas-map"><Suspense fallback={<p role="status">필지 지도를 불러오는 중입니다</p>}><Map siteIds={new Set([state.reference.siteId])} selectedSiteId={state.reference.siteId} referenceSiteId={state.reference.siteId} disabled onReferenceLinks={noSelect} onSelect={noSelect}/></Suspense></div>
      </section>}
  </div>;
}
