import type { ReactNode } from 'react';

/** #165 D-Final design; data and calculation callbacks are supplied by C1/X1 controller. */
export type Quantity165 = { key: string; label: string; a: string | number | null; b: string | number | null; delta: string | number | null };
export type FinanceFact165 = { label: string; value: string; unit: string };
export type Verification165 = { label: string; value: string };
function display(value: string | number | null) { return value === null ? '미산정' : String(value); }

export function Spatial165({
  units, unitArea, footprint, invalid, dirty, locked, formId, onFootprint, onUndo, onCancel,
  quantities, financialFacts, verification, draftDelta, pending, baselineNotice, compareReady, onCompare,
  additional,
}: {
  units: string | number | null;
  unitArea: string | number | null;
  footprint: string;
  invalid: boolean; dirty: boolean; locked: boolean;
  formId: string;
  onFootprint: (value: string) => void;
  onUndo: () => void; onCancel: () => void;
  quantities: readonly Quantity165[];
  financialFacts: readonly FinanceFact165[];
  verification: readonly Verification165[];
  draftDelta: string | number | null;
  pending: boolean; baselineNotice: string | null;
  compareReady: boolean; onCompare: () => void;
  additional?: ReactNode;
}) {
  return <div className="v165-spatial">
    <div className="v165-spatial-grid">
      <div className="v165-spatial-edit-column">
        <section className="v165-spatial-edit">
          <header><h2>B안 물량</h2><span>A는 기준값으로 고정됩니다</span></header>
          <div className="v165-surface v165-spatial-edit-card">
            <label>일반분양 세대수
              <span className="v165-spatial-input"><input readOnly value={display(units)} aria-label="일반분양 세대수" /><small>세대</small></span>
            </label>
            <label>주택형 단위면적
              <span className="v165-spatial-input"><input readOnly value={display(unitArea)} aria-label="주택형 단위면적" /><small>m²</small></span>
            </label>
            <label>건축면적 (m²)
              <span className="v165-spatial-input"><input aria-label="건축면적 (m²)" type="number" min="0.1" step="0.1" value={footprint}
                disabled={locked} aria-invalid={invalid || undefined} onChange={event => onFootprint(event.currentTarget.value)} /><small>m²</small></span>
            </label>
            {dirty && invalid && <p className="v165-warning" role="alert">건축면적을 0㎡보다 크게 입력하세요</p>}
            <div className="v165-spatial-actions">
              <button type="button" className="v165-button secondary" disabled={locked} onClick={onUndo}>되돌리기</button>
              <button type="submit" form={formId} className="v165-button primary" disabled={locked || !dirty || invalid}>{locked ? '적용 중…' : 'B안에 적용'}</button>
            </div>
            {dirty && <button type="button" className="v165-button secondary" disabled={locked} onClick={onCancel}>편집 취소</button>}
            <p className="v165-muted">세대수·단위면적은 현재 편집 계약에서 읽기 전용입니다. 물량은 승인 규모·법적 적합성 판단이 아닙니다.</p>
            {dirty && <p className="v165-muted">편집 중 차이: {draftDelta === null ? '미산정' : display(draftDelta) + ' m²'}</p>}
          </div>
        </section>
        <section className="v165-spatial-finance">
          <header><h2>금융 가정 4개</h2><span>물량과 별개로 사업수지에서 계산합니다</span></header>
          <dl className="v165-panel v165-spatial-finance-facts">
            {financialFacts.map(item => <div key={item.label}><dt>{item.label}</dt>
              <dd>{item.value}<small>{item.unit}</small></dd>
            </div>)}
          </dl>
          <a className="v165-button secondary" href="#/finance">사업수지에서 계산하기</a>
        </section>
      </div>
      <section className="v165-spatial-results">
        <header><h2>물량 결과 · A와 B 비교</h2><span>2D 물량표 · 3D 미표시</span></header>
        <div className="v165-surface v165-table-surface">
          <table><thead><tr><th>항목</th><th>A · 기준</th><th>B · 수정안</th><th>차이 (B−A)</th></tr></thead>
            <tbody>{quantities.map(row => <tr key={row.key}><th>{row.label}</th><td>{display(row.a)}</td><td>{display(row.b)}</td><td>{display(row.delta)}</td></tr>)}</tbody>
          </table>
        </div>
        <div className="v165-panel v165-spatial-checks">
          <h3>표시 근거와 제약</h3>
          <div>{verification.map(item => <div key={item.label}><small>{item.label}</small><strong>{item.value}</strong></div>)}</div>
          <p>계산·버전 확인 전에는 차이를 표시하지 않습니다</p>
        </div>
        {pending && <p className="v165-warning" role="status">입력 변경 · 사업수지에서 재계산 필요</p>}
        {baselineNotice && <p className="v165-muted">{baselineNotice}</p>}
        <button type="button" className="v165-button secondary" disabled={!compareReady || pending} onClick={onCompare}>현재 A/B 물량 계산 확인</button>
      </section>
    </div>
    <div className="v165-spatial-bottom">
      <section>
        <h2>A안·B안 수량 대조</h2>
        <p>같은 Site · 금융 조건 비교와 별개</p>
        <div className="v165-surface v165-table-surface">
          <table><thead><tr><th>물리적 값</th><th>A · 기준</th><th>B · 가정</th><th>차이 · 검토용</th></tr></thead>
            <tbody>{quantities.map(row => <tr key={row.key}><th>{row.label}</th><td>{display(row.a)}</td><td>{display(row.b)}</td><td>{display(row.delta)}</td></tr>)}</tbody>
          </table>
        </div>
      </section>
      <aside className="v165-panel v165-spatial-boundary">
        <h2>물량과 금융 가정은 섞지 않습니다</h2>
        <p>물량은 A·B안 입력에 대한 물리적 비교입니다.</p>
        <p>분양 단가·공사비 단가·금리는 Finance에서 별도로 변경합니다.</p>
        <p>법적 허용 규모와 사업 적격성을 이 표만으로 판단하지 않습니다.</p>
      </aside>
    </div>
    {additional}
  </div>;
}
