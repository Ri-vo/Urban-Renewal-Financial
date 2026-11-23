import { useState, type ReactNode } from 'react';

/** Visual-only Decision structure from #165 source/Decision.dc.html. */
export type DecisionField165 = { label: string; value: string; status?: string };
export type DecisionChoice165 = { key: string; label: string; description: string };
export type DecisionAction165 = { key: string; title: string; description: string };

export function Decision165({
  target, assumptions, results, resultComparison, constraints, actions, choices,
  selected, note, onSelect, onNote, onSave, onUndo, onClear, onReconfirm,
  canUndo, canSave, busy, warning, stale, storageError, registration,
}: {
  target: readonly DecisionField165[];
  assumptions: readonly DecisionField165[];
  results: readonly DecisionField165[];
  resultComparison?: ReactNode;
  constraints?: ReactNode;
  actions: readonly DecisionAction165[];
  choices: readonly DecisionChoice165[];
  selected: string; note: string;
  onSelect: (decision: string) => void;
  onNote: (value: string) => void;
  onSave: () => void;
  onUndo: () => void;
  onClear: () => void;
  onReconfirm?: () => void;
  canUndo: boolean; canSave: boolean; busy: boolean;
  warning?: ReactNode; stale: boolean; storageError: boolean; registration?: ReactNode;
}) {
  const [checked, setChecked] = useState<Record<string,boolean>>({});
  return <div className="v165-decision">
    {warning}
    <div className="v165-decision-grid">
      <div className="v165-decision-sections">
        <section className="v165-decision-block"><h2>대상</h2>
          <dl className="v165-surface v165-decision-target">{target.map(item => <div key={item.label}>
            <dt>{item.label}</dt><dd>{item.value}</dd><small>{item.status ?? '원본 근거 별도 확인'}</small>
          </div>)}</dl>
        </section>
        <section className="v165-decision-block"><h2>가정</h2>
          <div className="v165-surface v165-decision-table"><table><thead><tr><th>항목</th><th>현재 입력</th><th>확인 상태</th></tr></thead>
            <tbody>{assumptions.map(item => <tr key={item.label}>
              <th>{item.label}</th><td>{item.value}</td>
              <td><span className="v165-badge sand">{item.status ?? '가정 · 미검증'}</span></td>
            </tr>)}</tbody>
          </table></div>
        </section>
        <section className="v165-decision-block"><h2>결과</h2>
          <div className="v165-surface v165-decision-table"><table><thead><tr><th>항목</th><th>현재 기준</th><th>비교 조건</th></tr></thead>
            <tbody>{results.map(item => <tr key={item.label}><th>{item.label}</th>
              <td>{item.value}</td><td>{item.status ?? '미산정 · 비교 조건 없음'}</td>
            </tr>)}</tbody></table></div>
          {resultComparison && <details className="v165-decision-comparison"><summary>동일 사업지 A/B 비교 근거 확인</summary>{resultComparison}</details>}
        </section>
        <section className="v165-decision-block"><h2>제약</h2>
          <div className="v165-panel v165-decision-constraints">
            <strong>법적 적용 미판정 · 전문가 검토 필요</strong>
            <p>공식 구역·법정 면적·최신 인가와 금융약정은 별도 검토 대상입니다.</p>
            {constraints && <details><summary>항목별 제약·근거 열람</summary>{constraints}</details>}
          </div>
        </section>
        <section className="v165-decision-block"><h2>다음 행동</h2>
          <div className="v165-decision-tasks">{actions.map(item => <label key={item.key}>
            <input type="checkbox" checked={!!checked[item.key]}
              onChange={event => setChecked(value => ({ ...value,[item.key]:event.currentTarget.checked }))}/>
            <span><strong>{item.title}</strong><small>{item.description}</small></span>
          </label>)}</div>
          <p className="v165-muted">체크 표시는 이 화면의 임시 확인이며 공유 완료 상태가 아닙니다.</p>
        </section>
      </div>
      <aside className="v165-panel v165-decision-aside">
        <h2>결정 지원</h2>
        <fieldset disabled={busy}>
          <legend className="v165-sr">수동 검토 판단</legend>
          <div className="v165-decision-choices">{choices.map(choice => <label key={choice.key}
            className={selected === choice.key ? 'selected' : ''}>
            <input type="radio" name="v165-decision" value={choice.key}
              checked={selected === choice.key} onChange={() => onSelect(choice.key)}/>
            <span><strong>{choice.label}</strong><small>{choice.description}</small></span>
          </label>)}</div>
          <label className="v165-decision-note">판단 메모
            <textarea value={note} maxLength={2000} rows={5} placeholder="판단 이유와 확인할 조건을 적어 주세요"
              onChange={event => onNote(event.currentTarget.value)} />
          </label>
          <div className="v165-decision-buttons">
            <button type="button" className="v165-button primary" disabled={!canSave} onClick={onSave}>판단 저장</button>
            <button type="button" className="v165-button secondary" disabled={!canUndo} onClick={onUndo}>되돌리기</button>
          </div>
          {!!selected && <button type="button" className="v165-button secondary" onClick={onClear}>판단 선택 해제</button>}
          {stale && <p>이전 조건에서 기록한 판단</p>}
          {stale && onReconfirm && <button type="button" className="v165-button secondary" onClick={onReconfirm}>현재 조건으로 재확인</button>}
        </fieldset>
        {storageError ? <p className="v165-warning">판단·메모 저장 실패 · 현재 입력을 유지합니다</p> :
          <p>판단과 메모는 동일 탭의 임시 기록입니다 · 영구 승인 기록이 아닙니다</p>}
      </aside>
    </div>
    {registration}
  </div>;
}
