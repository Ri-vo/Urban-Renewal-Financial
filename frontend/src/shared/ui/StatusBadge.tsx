const icon: Record<string, string> = {
  '원천 장애':'!', '정상 조회 · 결과 0건':'0', '미지원':'×', '미산정':'—',
  '이전 판본':'↺', '법적 Rule OFF':'∅', '전문가 검토 필요':'?',
  '이용권 미확인':'?', '이용 제한':'×', '근거 확인':'·', '범위 제한':'△', '미확인':'?'
};

export function badgeTone(label: string): string {
  if (['원천 장애', '원천 조회 실패', '이용 제한'].includes(label)) return 'error';
  if (['범위 제한', '법적 Rule OFF', '법적 판단 비활성', '전문가 검토 필요', '보류'].includes(label)) return 'warning';
  if (['미산정', '표시 보류', '비교 보류', '미지원', '이전 판본'].includes(label)) return 'unavailable';
  if (['선택됨', '검토 계속', '조건 수정'].includes(label)) return 'selected';
  return 'unknown';
}

export function StatusBadge({label}: {label:string}) {
  return <span className={`d13-badge d13-badge--${badgeTone(label)}`}><span aria-hidden="true" className="d13-badge__icon">{icon[label] ?? '·'}</span>{label}</span>;
}
