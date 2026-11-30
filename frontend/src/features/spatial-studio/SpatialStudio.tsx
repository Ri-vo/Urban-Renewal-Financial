import { displayWon, exactWon, groupedDecimal } from '../finance/money-format';
import { useId } from 'react';
import { z } from 'zod';
import type { Session } from '../../contracts';
import { appliedPlanQuantities, draftFootprintDifference, planFootprint, validFootprint, type BaselinePlan } from './studio-model';
import { Button } from '../../previews/evidence-and-claims/primitives';
import { compositionInputs } from '../finance/FinanceAssumptionForm';

const product = z.object({ products: z.array(z.object({ units: z.int().nonnegative(),
  type_id: z.string(), private_m2: z.union([z.string(), z.number()]).nullable() })).nullable(),
  allocations: z.object({ general_sale: z.int().nonnegative().nullable() }).nullish(),
  areas: z.object({ observed_total_gfa_m2: z.string().nullish() }).optional(),
});

function deltaBadge(delta: string | null) {
  if (delta === null) return <span className="cv-badge cv-b-sand">표시 보류</span>;
  if (/^0(\.0+)?$/.test(delta)) return <span className="cv-badge cv-b-muted">변화 없음</span>;
  return <span className="cv-badge cv-b-brown">{groupedDecimal(delta)}</span>;
}

/** 물량 편집 · 캔버스 v0.4 배치(입력 | 물량 결과, 수량 대조 | 비교의 경계). */
export function SpatialStudio({ session, baseline, baselineRun, footprint, pending, locked, financeDraftDirty,
  compareReady, onFootprint, onCancel, onApply, onUndo, onCompare }: {
  session: Session; baseline: BaselinePlan | null; baselineRun: Session | null;
  footprint: string; pending: boolean; locked: boolean; financeDraftDirty: boolean; compareReady: boolean;
  onFootprint: (value: string) => void; onCancel: () => void; onApply: () => void; onUndo: () => void; onCompare: () => void;
}) {
  const title = useId();
  const plan = session.view.request.plan;
  const applied = planFootprint(session.view.request);
  const dirty = footprint !== (applied ?? '');
  const project = session.view.source.project_review;
  const valid = validFootprint(footprint, project ? 4 : 1);
  const draftDelta = !locked ? draftFootprintDifference(baseline, session, footprint) : null;
  const currentPlan = product.safeParse(plan).data;
  const priorPlan = product.safeParse(baseline?.request.plan).data;
  const products = currentPlan?.products;
  const quantities = appliedPlanQuantities(baselineRun, session, pending).map(row => {
    if (!project) return row;
    const pair = row.key === 'general_sale_units' ? [priorPlan?.allocations?.general_sale, currentPlan?.allocations?.general_sale]
      : row.key === 'building_footprint_m2' ? [baseline && planFootprint(baseline.request), applied]
      : row.key === 'total_gfa_m2' ? [priorPlan?.areas?.observed_total_gfa_m2, currentPlan?.areas?.observed_total_gfa_m2] : [];
    const [a, b] = pair.map(value => value == null ? null : String(value));
    return { ...row, a: a ?? row.a, b: b ?? row.b,
      delta: row.key === 'building_footprint_m2' && baseline && applied
        ? draftFootprintDifference(baseline, session, applied) : row.delta };
  });
  const single = products?.length === 1 ? products[0] : null;
  const values = compositionInputs(session.view.request);
  const rateBps = values?.finance.loan.annual_rate_bps.value;
  const finance = [
    ['첫 일반분양 가격 항목', values?.scenario.price_rows[0].price_krw, '원/세대'],
    ['공사비 단가', values?.scenario.construction_rate_krw_m2, '원/m²'],
    ['가정 대출 금리', rateBps == null ? null : String(Number(rateBps) / 100), '%'],
    ['기준안 (A) 건축면적', baseline && planFootprint(baseline.request), 'm²'],
  ] as const;
  const shown = quantities.filter(row => row.key === 'general_sale_units' || row.key === 'building_footprint_m2');
  return <section className="cv-stack-32" aria-labelledby={title}>
    <h2 id={title} className="peak-sr-only">물량 편집과 기준안과 수정안 비교</h2>
    <div className="cv-split-left">
      <section aria-label="입력" className="cv-stack-32">
        <div className="cv-stack">
          <div className="cv-head"><h3 className="cv-h2">수정안 (B) 물량</h3><span className="cv-sub">건축면적 편집</span></div>
          <div className="cv-surface cv-studio-editor">
            <div className="cv-label"><label htmlFor={`${title}-units`}>일반분양 세대수</label><span className="cv-input"><input id={`${title}-units`} readOnly value={currentPlan?.allocations?.general_sale ?? single?.units ?? ''} placeholder="물량별 상세 원문 확인" aria-describedby={`${title}-scope`} /><span aria-hidden="true">세대</span></span></div>
            <div className="cv-label"><label htmlFor={`${title}-area`}>주택형 단위면적 (m²)</label><span className="cv-input"><input id={`${title}-area`} readOnly value={single?.private_m2 ?? ''} placeholder="주택형별 원문 확인" aria-describedby={`${title}-scope`} /><span aria-hidden="true">m²</span></span></div>
            <div className="cv-label"><label htmlFor={`${title}-footprint`}>건축면적 (m²)</label><span className="cv-input"><input id={`${title}-footprint`} type="number" min="0.1" step={project ? "0.0001" : "0.1"} value={footprint} disabled={locked} aria-invalid={dirty && !valid || undefined} onChange={event => onFootprint(event.target.value)} /><span aria-hidden="true">m²</span></span></div>
            {dirty && !valid && <p className="bad" role="status">건축면적을 0m²보다 크게 입력하세요.</p>}
            {project && <p>{applied === null ? '건축면적 미확인 · 수정안에 가정을 입력할 수 있습니다.'
              : applied === (baseline && planFootprint(baseline.request)) ? '건축면적 · 인가 문서에서 연결한 기록'
                : '건축면적 · 사용자가 수정한 가정'}</p>}
            <div className="cv-studio-actions"><Button disabled={locked || financeDraftDirty} onClick={onUndo}>되돌리기</Button><Button kind="primary" onClick={onApply} disabled={locked || financeDraftDirty || !dirty || !valid} loading={locked} loadingLabel="적용 중…">수정안에 적용</Button></div>
            {dirty && <div className="cv-studio-applied"><span>편집 중 건축면적 입력 차이 (수정안 − 기준안) · {draftDelta === null ? '표시 보류' : `${draftDelta} m²`}</span><Button disabled={locked} onClick={onCancel}>편집 취소</Button></div>}
            {financeDraftDirty && <p className="cv-note-sand">사업수지에 편집 중인 금융 입력이 있습니다. <a href="#/finance">사업수지</a>에서 먼저 적용하거나 되돌리세요.</p>}
            <p id={`${title}-scope`} className="cv-tech">세대수와 주택형 면적은 읽기 전용입니다. 건축면적을 적용하면 사업수지의 수정안에도 반영됩니다. 공사비 기준면적은 별도 항목입니다.</p>
            {project && products && products.length > 1 && <details><summary>주택형별 공고 세대수 및 전용면적</summary>
              <table className="cv-table"><thead><tr><th>주택형</th><th>세대수</th><th>전용면적 (㎡)</th></tr></thead>
                <tbody>{products.map(row => <tr key={row.type_id}><th scope="row">{row.type_id}</th>
                  <td>{row.units}</td><td>{row.private_m2 ?? '미확인'}</td></tr>)}</tbody></table></details>}
          </div>
        </div>
        <div className="cv-stack">
          <div className="cv-head"><h3 className="cv-h2">사업수지에 적용된 입력</h3><span className="cv-sub">수정안의 금융 가정과 비교용 기준안 면적</span></div>
          <div className="cv-panel cv-facts cv-studio-finance">{finance.map(([label, value, unit]) => <div className="cv-fact" key={label}><span>{label}</span><span title={unit.startsWith('원/') ? exactWon(value) : undefined}>{value == null ? '미입력' : unit.startsWith('원/') ? displayWon(value) + unit.slice(1) : groupedDecimal(value) + ' ' + unit}</span></div>)}</div>
          <details><summary>금융 가정 원 단위 확인</summary><dl>{finance.filter(([, , unit]) => unit.startsWith('원/')).map(([label, value, unit]) => <div key={label}><dt>{label}</dt><dd>{exactWon(value)}{unit.slice(1)}</dd></div>)}</dl></details>
          <a href="#/finance" className="peak-button" style={{ alignSelf: 'flex-start' }}>사업수지에서 계산하기</a>
        </div>
      </section>

      <section aria-labelledby={`${title}-result`} className="cv-stack">
        <div className="cv-head-row"><h3 id={`${title}-result`} className="cv-h2">물량 결과 · A와 B 비교</h3></div>
        <div className="cv-surface" style={{ padding: 8, overflowX: 'auto' }}>
          <table className="cv-table"><caption className="peak-sr-only">적용된 C1 물량 · 입력 가정에 따른 계산</caption>
            <thead><tr><th scope="col">항목</th><th scope="col">기준안</th><th scope="col">수정안</th><th scope="col">차이 (수정안 − 기준안)</th></tr></thead>
            <tbody>{quantities.map(row => <tr key={row.key}><th scope="row">{row.label}</th><td className="cv-a">{groupedDecimal(row.a)}</td><td className="cv-b">{groupedDecimal(row.b)}</td><td>{deltaBadge(row.delta)}</td></tr>)}</tbody>
          </table>
        </div>
        <p className="cv-note-sand">{project ? '문서에서 연결한 기록과 수정안의 입력값을 표시합니다. 인허가 가능 규모는 별도 확인이 필요합니다.' : '검토용 가정에서 계산한 물량입니다. 공식 물량과 인허가 가능 규모는 별도 확인이 필요합니다.'}</p>
        {pending && <p role="status" className="cv-tech">편집을 적용한 뒤 사업수지에서 재계산하면 현재 물량과 차이를 확인할 수 있습니다.</p>}
        {!baselineRun && <p className="cv-tech">{plan.plan_id.startsWith('rebound-plan-') ? '이전 가정을 연결한 사업지는 독립된 기준안 계산을 아직 연결할 수 없습니다.' : '수정안을 사업수지에서 계산한 뒤 아래 버튼으로 기준안과 비교하세요.'}</p>}
        <Button disabled={!compareReady || pending} onClick={onCompare} style={{ alignSelf: 'flex-start' }}>현재 기준안과 수정안의 물량 확인</Button>
        <div className="cv-panel cv-studio-checks">
          <span className="cv-eyebrow">적용 전 확인</span>
          <div>{[['계산에 사용한 값', '검토를 위해 입력한 개발안 가정'], ['법적 적합', '전문가 검토 필요']].map(([label, detail]) =>
            <div key={label}><strong>{label}</strong><span>{detail}</span></div>)}</div>
        </div>
      </section>
    </div>

    <div className="cv-split-right">
      <section aria-labelledby={`${title}-cmp`} className="cv-stack">
        <div className="cv-head"><h3 id={`${title}-cmp`} className="cv-h2">기준안과 수정안 수량 대조</h3><span className="cv-sub">같은 검토 대상의 기준안과 수정안</span></div>
        <p>{project ? '기준안은 연결 당시 기록을 유지합니다. 수정안에 적용한 건축면적은 사용자 가정입니다.' : '두 안의 물량은 검토를 위해 입력한 가정으로 계산합니다. 인허가 문서에서 확정한 물량은 별도로 확인해야 합니다.'}</p>
        <div className="cv-surface" style={{ padding: 8, overflowX: 'auto' }}>
          <table className="cv-table cv-table-plain"><caption className="peak-sr-only">기준안과 수정안 물리적 값 대조</caption>
            <thead><tr><th scope="col">물리적 값</th><th scope="col">기준안</th><th scope="col">수정안</th><th scope="col">차이 · 검토용</th></tr></thead>
            <tbody>{shown.map(row => <tr key={row.key}><th scope="row">{row.label}</th><td>{groupedDecimal(row.a)}</td><td>{groupedDecimal(row.b)}</td><td>{deltaBadge(row.delta)}</td></tr>)}
</tbody>
          </table>
        </div>
        <p className="cv-tech">차이는 같은 조건으로 연결된 계산에서만 표시합니다.</p>
      </section>
      <aside aria-labelledby={`${title}-boundary`} className="cv-panel cv-studio-boundary">
        <span className="cv-eyebrow">비교의 경계</span>
        <h3 id={`${title}-boundary`} className="cv-h2">물량과 금융 조건을 따로 확인</h3>
        <div className="cv-fact"><span>대출 금리 · 금융 가정</span><span className="cv-big">{rateBps == null ? '미입력' : `${Number(rateBps) / 100} %`}</span></div>
      </aside>
    </div>
  </section>;
}
