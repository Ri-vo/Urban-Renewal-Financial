import type { Session } from '../../contracts';
import { reviewState } from '../../state';
import { CandidateFacts, sourceLabel, CandidateEvidenceDetails } from '../site-selection/CandidateSelection';
import { evidenceRightsRestricted, selectedEvidenceRow } from '../evidence/evidence-reader';
import { ClaimBoundary } from './ClaimBoundary';

export function CandidateSummary({ session }: { session: Session | null }) {
  if (!session) return <ClaimBoundary session={null} />;
  const { view, source_selection: selection } = session;
  const row = selectedEvidenceRow(view.source, view.mapping.site_id, view.mapping.site_version);
  const selected = row && ![row.usage_rights, view.source.usage_rights].some(evidenceRightsRestricted) ? {
    ...row,
    fields: Object.fromEntries(Object.entries(row.fields)
      .filter(([, field]) => !evidenceRightsRestricted(field.evidence.usage_rights))
      .map(([key, field]) => [key, field.evidence.document_access === 'access_denied'
        ? { ...field, evidence: { ...field.evidence, source_url: null } } : field])),
  } : undefined;
  const usedMaterials = <>
    {selected && <CandidateFacts site={selected} />}
    <p className="muted">자료 확인 시점 · {sourceLabel(view.freshness.retrieval)} / 기준일 {sourceLabel(view.freshness.reference)}</p>
    {selection && <p className="d4-assumption-note">직접 선택한 후보 · {sourceLabel(selection.original_state)}
      {selection.use_fallback ? ' · 기록 후보 사용' : ''} · 금융 입력은 별도 미검증 가정</p>}
    <details><summary>자료에 나온 내용과 기준일</summary>
      {selected && <CandidateEvidenceDetails key={selected.site_id} site={selected} />}
    </details>
  </>;
  const claim = reviewState.claim(session);
  return <>
    {!selected && <p className="muted">선택 사업지 근거 미확인</p>}
    <ClaimBoundary session={session} usedMaterials={usedMaterials} />
    {!claim && <details className="peak-inset"><summary>이 사업지에 사용한 자료</summary>{usedMaterials}</details>}
  </>;
}
