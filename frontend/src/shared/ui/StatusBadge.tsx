const icon: Record<string, string> = {
  '원천 장애':'!', '정상 조회 · 결과 0건':'0', '미지원':'×', '미산정':'—',
  '이전 판본':'↺', '법적 Rule OFF':'∅', '전문가 검토 필요':'?',
  '이용권 미확인':'?', '이용 제한':'×', '근거 확인':'·', '범위 제한':'△', '미확인':'?'
};

function tone(label: string): string {
  if (['원천 장애','이용 제한'].includes(label)) return 'error';
  if (['미산정','이전 판본','법적 Rule OFF','전문가 검토 필요','미지원'].includes(label)) return 'warning';
  if (['미확인','이용권 미확인'].includes(label)) return 'unknown';
  return 'neutral'; // 근거 확인은 법적 PASS가 아니므로 녹색 성공 토큰을 쓰지 않는다.
}

export function StatusBadge({label}: {label:string}) {
  return <span className={`d13-badge d13-badge--${tone(label)}`}><span aria-hidden="true" className="d13-badge__icon">{icon[label] ?? '·'}</span>{label}</span>;
}

