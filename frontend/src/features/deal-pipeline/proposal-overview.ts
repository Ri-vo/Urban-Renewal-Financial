import { draftKey } from './pipeline';
import { reviewState } from '../../state';

const decisions = { '': '미선택', continue: '검토 계속', revise: '조건 수정', hold: '보류' } as const;

// decisionCode is the stored manual decision code; decision is its display label.
// Existing per-Case draft only; never read the legacy/default key or return notes/Run values.
export function proposalOverview(storage: Pick<Storage, 'getItem'>, caseId: string) {
  try {
    const raw = storage.getItem(draftKey(caseId));
    if (raw === null) return { state: 'empty', decisionCode: '', decision: '미선택', action: '열어서 새 검토 시작', detail: '이 제안의 저장 입력 없음' } as const;
    const draft = reviewState.restoreInputs(raw);
    if (!draft) return { state: 'unavailable', decisionCode: null, decision: '확인 불가', action: '저장 입력 확인 필요', detail: '저장 형식 불일치 · 미선택이나 0으로 처리하지 않음' } as const;
    return { state: 'saved', decisionCode: draft.decision, decision: decisions[draft.decision], action: '열어서 현재 조건 재확인',
      detail: draft.decision ? '저장된 수동 판단 · 이전 조건에서 선택 · 재확인 필요' : '저장된 입력·메모 있음 · 수동 판단 미선택' } as const;
  } catch {
    return { state: 'unavailable', decisionCode: null, decision: '확인 불가', action: '탭 저장 접근 확인 필요', detail: '저장 접근 실패 · 현재 화면 입력은 별도 확인' } as const;
  }
}
