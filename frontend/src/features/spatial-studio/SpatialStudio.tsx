import { PlanViews } from './PlanViews';
import { useId, useState } from 'react';
import type { Session } from '../../contracts';
import { appliedPlanQuantities, draftFootprintDifference, planFootprint, validFootprint, type BaselinePlan } from './studio-model';

export function SpatialStudio({ session, baseline, baselineRun, footprint, pending, locked, formId,
  compareReady, onFootprint, onCancel, onUndo, onCompare }: {
  session: Session; baseline: BaselinePlan | null; baselineRun: Session | null;
  footprint: string; pending: boolean; locked: boolean; formId: string; compareReady: boolean;
  onFootprint: (value: string) => void; onCancel: () => void; onUndo: () => void; onCompare: () => void;
}) {
  const title = useId();
  const [mode, setMode] = useState<'edit' | 'compare'>('edit');
  const plan = session.view.request.plan;
  const applied = planFootprint(session.view.request);
  const dirty = footprint !== (applied ?? '');
  const valid = validFootprint(footprint);
  const draftDelta = !locked ? draftFootprintDifference(baseline, session, footprint) : null;
  const quantities = appliedPlanQuantities(baselineRun, session, pending);
  return <section className="spatial-studio" aria-labelledby={title}>
    <p className="eyebrow">Deal Studio / Spatial Studio</p>
    <h3 id={title}>Plan A/B 편집·비교</h3>
    <p>Site {session.view.mapping.site_id} · 자료 판본 {session.view.source.source_version} · Plan B v{plan.version}</p>
    <PlanViews mode={mode} onPick={setMode} className="actions" label="Spatial Studio 보기"/>
    {mode === 'edit' && <div className="fields">
      <div><h4>기준 Plan A · 읽기 전용</h4>
        <p>건축면적 {baseline ? planFootprint(baseline.request) ?? '미확인' : '미확인'} ㎡</p>
      </div>
      <div><h4>대안 Plan B</h4>
        <label>Plan B 건축면적 (㎡)
          <input type="number" min="0.1" step="0.1" value={footprint} disabled={locked}
            aria-invalid={dirty && !valid || undefined} onChange={event => onFootprint(event.target.value)} />
        </label>
        {dirty && !valid && <p className="bad" role="status">건축면적을 0㎡보다 크게 입력하세요.</p>}
        <p>Finance와 같은 건축면적 가정입니다. 공사비 기준면적은 별도 산정 항목입니다.</p>
        <div className="actions">
          <button type="submit" form={formId} disabled={locked || !dirty || !valid}>대안 조건 적용</button>
          <button type="button" className="secondary" disabled={locked || !dirty} onClick={onCancel}>건축면적 편집 취소</button>
          <button type="button" className="secondary" disabled={locked} onClick={onUndo}>입력 Undo</button>
        </div>
      </div>
    </div>}
    {mode === 'compare' && <>
      <p><strong>건축면적 입력 차이 (B−A)</strong> {draftDelta === null ? '비교 보류' : `${draftDelta} ㎡`}</p>
      <button type="button" disabled={!compareReady} onClick={onCompare}>현재 A/B 물량 계산 확인</button>
      <table>
        <caption>적용된 C1 물량</caption>
        <thead><tr><th scope="col">항목</th><th scope="col">A · 기준</th><th scope="col">B · 대안</th><th scope="col">차이 B−A</th></tr></thead>
        <tbody>{quantities.map(row => <tr key={row.key}><th scope="row">{row.label}</th>
          <td>{row.a ?? '미산정'}</td><td>{row.b ?? '미산정'}</td><td>{row.delta ?? '비교 보류'}</td>
        </tr>)}</tbody>
      </table>
      {pending && <p role="status">대안 편집 또는 재계산 후 현재 물량의 차이를 확인하세요.</p>}
      {!baselineRun && <p>{plan.plan_id.startsWith('rebound-plan-')
        ? '이전 가정을 연결한 사업지는 독립된 기준 A 계산을 아직 연결할 수 없습니다.'
        : '기준 A의 현재 계산이 연결되면 물량 차이를 표시합니다.'}</p>}
    </>}
  </section>;
}
