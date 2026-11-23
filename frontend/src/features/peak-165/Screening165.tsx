import type { ReactNode, RefObject } from 'react';

/** Seven-source-axis screening view from #165 Screening.dc.html. */
export type ScreeningAxis165 = {
  key: string;
  label: string;
  status: string;
  source: string;
  asOf: string;
  scope: string;
  reason: string;
  nextAction: string;
  guidance: string;
};
const required = [
  ['사업지와 대지 범위', '공식 사업 식별·법정 대지·필지 연결 근거'],
  ['현재 적용할 판본', '유효 인가·변경 고시·효력일과 변경 계보'],
  ['법적 적용 근거', '적용 조례·예외 조건과 전문가의 독립 검토'],
];
export function Screening165({
  axes, selected, onSelect, additional, technical, detailHeadingRef, active = true,
}: {
  axes: readonly ScreeningAxis165[];
  selected: string;
  onSelect: (key: string) => void;
  additional?: ReactNode;
  technical?: ReactNode;
  detailHeadingRef?: RefObject<HTMLHeadingElement | null>;
  active?: boolean;
}) {
  const current = axes.find(item => item.key === selected) ?? axes[0];
  return <div className="v165-screening" hidden={!active}>
    <div className="v165-screening-alert" role="status"><strong>법적 적용 미판정 · 전문가 검토 필요</strong>
      <span>Rule OFF · 자동 법적 판정 꺼짐 · 법적 상한 미확인</span>
    </div>
    <div className="v165-screening-grid">
      <section className="v165-screening-overview">
        <h2>항목별 확인 상태</h2>
        <div className="v165-surface v165-screening-rows" role="list">
          {axes.map(item => <div role="listitem" className="v165-screening-axis" key={item.key}>
            <strong>{item.label}</strong>
            <span className="v165-badge sand">{item.status}</span>
            <button type="button" className="v165-screening-link" onClick={() => onSelect(item.key)}
              aria-label={item.label + ' 사유·기준일·범위'}>사유·기준일·범위</button>
          </div>)}
        </div>
        {technical && <details className="v165-advanced"><summary>주장별 출처·조회일·범위 원문</summary>{technical}</details>}
      </section>
      <aside className="v165-panel v165-screening-next">
        <h2>먼저 확인할 자료</h2>
        <ol>{required.map(([label, desc]) => <li key={label}>
          <strong>{label}</strong><p>{desc}</p>
        </li>)}</ol>
        {additional}
        <p>금융 분석은 별도 가정으로 합니다</p>
        <div className="v165-screening-next-actions">
          <button type="button" className="v165-button secondary" disabled title="자료 요청 API 미연결">자료 요청하기</button>
          <button type="button" className="v165-button secondary" disabled title="파일 업로드 API 미연결">파일 올리기</button>
        </div>
      </aside>
    </div>
    {current && <section className="v165-screening-details" aria-labelledby="v165-evidence-heading">
      <h2 id="v165-evidence-heading" tabIndex={-1} ref={detailHeadingRef}>항목별 근거 열람하기</h2>
      <div className="v165-surface v165-screening-detail-grid">
        <div className="v165-screening-detail-tabs" role="group" aria-label="확인할 항목">
          {axes.map(item => <button key={item.key} type="button" aria-pressed={selected === item.key}
            onClick={() => onSelect(item.key)}>{item.label}<span className="v165-badge sand">{item.status}</span></button>)}
        </div>
        <article className="v165-panel v165-screening-detail">
          <div className="v165-screening-detail-heading"><h3>{current.label}</h3>
            <span className="v165-badge sand">{current.status}</span>
          </div>
          <dl className="v165-screening-detail-facts">
            <div><dt>출처</dt><dd>{current.source}</dd></div>
            <div><dt>기준일</dt><dd>{current.asOf}</dd></div>
            <div><dt>적용 범위</dt><dd>{current.scope}</dd></div>
          </dl>
          <div className="v165-surface v165-screening-detail-reason">
            <strong>확인 상태와 사유</strong>
            <p>{current.guidance}</p><p>{current.reason}</p>
          </div>
          <p>{current.nextAction}</p>
        </article>
      </div>
    </section>}
  </div>;
}
