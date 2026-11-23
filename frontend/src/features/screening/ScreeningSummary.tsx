import type { Session } from '../../contracts';
import { CandidateFacts, siteName, sourceLabel, Evidence } from '../site-selection/CandidateSelection';
import { ClaimBoundary } from './ClaimBoundary';

export function CandidateSummary({ session }: { session: Session | null }) {
  if (!session) return <ClaimBoundary session={null} />;
  const { view, source_selection: selection } = session;
  const selected = view.source.records?.find(site => site.site_id === view.mapping.site_id && site.version === view.mapping.site_version);
  return <>
    <p className="muted">{selected ? siteName(selected) : '선택 사업지 근거 미확인'} · 7개 항목 · 확인된 자료와 남은 확인 항목을 항목별로 봅니다.</p>
    <ClaimBoundary session={session} />
    <details className="peak-inset"><summary>선택 사업지·출처 요약</summary>
    {selected && <CandidateFacts site={selected} />}
    <p className="muted">자료 확인 시점 · {sourceLabel(view.freshness.retrieval)} / 기준일 {sourceLabel(view.freshness.reference)}</p>
    {selection && <p className="d4-assumption-note">직접 선택한 후보 · {sourceLabel(selection.original_state)}
      {selection.use_fallback ? ' · 기록 후보 사용' : ''} · 금융 입력은 별도 미검증 가정</p>}
    <details><summary>선택 사업지 관측값·출처</summary>
      {selected && <Evidence key={selected.site_id} site={selected} />}
    </details>
    <details><summary>원천·매핑·버전 상세</summary><pre>{JSON.stringify({
      mapping: view.mapping, screening_mapping: view.screening_mapping, snapshot: view.snapshot_id,
      contract: view.contract_version, plan: view.request.plan.plan_id, plan_version: view.request.plan.version,
      source_version: view.source.source_version,
    }, null, 2)}</pre></details>
    </details>
  </>;
}
