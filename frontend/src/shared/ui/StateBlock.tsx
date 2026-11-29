import type { ReactNode } from 'react';

export type StateTone = 'loading' | 'empty' | 'unsupported' | 'error';
const icons: Record<StateTone, ReactNode> = {
  loading: <span className="cv-state-spinner" aria-hidden="true" />,
  empty: <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><rect x="4" y="5" width="16" height="14" rx="2" /><path d="M4 10h16" /></svg>,
  unsupported: <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><circle cx="12" cy="12" r="8" /><path d="M8 16 16 8" /></svg>,
  error: <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M12 4 21 19H3Z" /><path d="M12 10v4M12 17v.5" /></svg>,
};

/** 공통 상태 표현 · 조회 중 / 비어 있음 / 미지원 / 실패를 같은 모양으로 구분한다. 0건과 실패, 미지원을 섞지 않는다. */
export function StateBlock({ tone, title, children, action, compact = false }: {
  tone: StateTone; title: string; children?: ReactNode; action?: ReactNode; compact?: boolean;
}) {
  return <div className={`cv-state cv-state--${tone}${compact ? ' is-compact' : ''}`} role={tone === 'error' ? 'alert' : 'status'}>
    <span className="cv-state-icon">{icons[tone]}</span>
    <div className="cv-state-body"><strong>{title}</strong>{children && <div className="cv-state-detail">{children}</div>}{action && <div className="cv-state-action">{action}</div>}</div>
  </div>;
}

/** 비활성 컨트롤 옆에 보이는 이유 · title 툴팁만으로 숨기지 않는다. */
export function UnsupportedHint({ id, children }: { id: string; children: ReactNode }) {
  return <span id={id} className="cv-unsupported-hint">{children}</span>;
}
