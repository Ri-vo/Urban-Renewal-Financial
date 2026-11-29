import type { Session } from '../../contracts';
import { CandidateFacts, siteName, sourceLabel, CandidateEvidenceDetails } from '../site-selection/CandidateSelection';
import { ClaimBoundary } from './ClaimBoundary';

export function CandidateSummary({ session }: { session: Session | null }) {
  if (!session) return <ClaimBoundary session={null} />;
  const { view, source_selection: selection } = session;
  const selected = view.source.records?.find(site => site.site_id === view.mapping.site_id && site.version === view.mapping.site_version);
  return <>
    <p className="muted">{selected ? siteName(selected) : '선택 사업지 근거 미확인'} · 7개 항목 · 확인된 자료와 남은 확인 항목을 항목별로 봅니다.</p>
    <ClaimBoundary session={session} />
    <details className="peak-inset"><summary>이 사업지에 사용한 자료</summary>
    {selected && <CandidateFacts site={selected} />}
    <p className="muted">자료 확인 시점 · {sourceLabel(view.freshness.retrieval)} / 기준일 {sourceLabel(view.freshness.reference)}</p>
    {selection && <p className="d4-assumption-note">직접 선택한 후보 · {sourceLabel(selection.original_state)}
      {selection.use_fallback ? ' · 기록 후보 사용' : ''} · 금융 입력은 별도 미검증 가정</p>}
    <details><summary>자료에 나온 내용과 기준일</summary>
      {selected && <CandidateEvidenceDetails key={selected.site_id} site={selected} />}
    </details>

    </details>
  </>;
}
