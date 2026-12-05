import type { ReviewRequest, Session } from '../../contracts';

/** 복원 때 일시 장애로 미확인이 된 근거(#317 후속). 탭 저장본에 원래 근거를 남기는 데만 쓴다. */
export type RestoreCarry = { sessionId: string; original: ReviewRequest; demoted: ReviewRequest; pf: string[]; rows: string[] };

export function restoreCarry(_original: ReviewRequest, _reply: Session): RestoreCarry | null {
  return null;
}

/** 탭 저장본에 쓸 입력. 화면·계산은 언제나 session.view.request(강등본)를 쓴다. */
export function persistedRestoreRequest(session: Session, _carry?: RestoreCarry | null): ReviewRequest {
  return session.view.request;
}
