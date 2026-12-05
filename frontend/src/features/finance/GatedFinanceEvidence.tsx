import type { ProjectReview, Session } from '../../contracts';
import { evidenceGate } from '../screening/ClaimBoundary';
import { ProjectEvidenceStatus, ProjectReviewEvidence } from '../site-selection/ProjectReviewEvidence';

/**
 * 금융 화면의 사업지 금융 근거(#240 ②). Screening·근거 열람과 같은 게이트(원천 상태·stale·결속·이용권)를 통과할 때만
 * 출처 링크·판본·기준일, 문서 수치(금융 근거 행), 지역 근거, 최초 분양공고 가격표를 연다.
 * 게이트가 닫히면 항목별 상태·사유만 남기고 출처를 뺀다(ScreeningSummary와 같은 방식).
 * 가격표는 세션 입력 값이지만 공고 문서의 대조 자료로 보이므로 모든 닫힘 사유에서 숨긴다.
 * 금융 입력·계산(canCalculate)은 이 게이트와 무관하다.
 */
export function GatedFinanceEvidence({ project, session }: { project: ProjectReview; session: Session }) {
  const { permitted, notice } = evidenceGate(session);
  if (permitted) return <ProjectReviewEvidence project={project} page="finance" session={session} />;
  const statusOnly = project.assessment && { ...project, assessment: Object.fromEntries(
    Object.entries(project.assessment).map(([key, row]) => [key, { ...row, sources: [] }])) };
  return <section className="cv-surface cv-atlas-detail peak-stack" aria-label="사업지 금융 근거">
    <h3 className="cv-h2">사업지 금융 근거</h3>
    <p role="status">{notice}</p>
    <p>근거 상태를 다시 확인할 때까지 출처·판본·기준일과 문서 수치를 표시하지 않습니다. 금융 입력과 산정은 계속할 수 있습니다.</p>
    {statusOnly && <ProjectEvidenceStatus project={statusOnly} axes={['finance', 'construction', 'pf']} />}
  </section>;
}
