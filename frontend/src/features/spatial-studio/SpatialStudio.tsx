import { useId } from 'react';
import { z } from 'zod';
import type { Session } from '../../contracts';
import { appliedPlanQuantities, draftFootprintDifference, planFootprint, validFootprint, type BaselinePlan } from './studio-model';
import { Button } from '../../previews/evidence-and-claims/primitives';
import { compositionInputs } from '../finance/FinanceAssumptionForm';

const product = z.object({ products: z.array(z.object({ units: z.int().nonnegative(), private_m2: z.union([z.string(), z.number()]).nullable() })) });

function deltaBadge(delta: string | null) {
  if (delta === null) return <span className="cv-badge cv-b-sand">표시 보류</span>;
  if (/^0(\.0+)?$/.test(delta)) return <span className="cv-badge cv-b-muted">변화 없음</span>;
  return <span className="cv-badge cv-b-brown">{delta}</span>;
}

/** 물량 편집 · 캔버스 v0.4 배치(입력 | 물량 결과, 수량 대조 | 비교의 경계). */
export function SpatialStudio({ session, baseline, baselineRun, footprint, pending, locked, formId,
  compareReady, onFootprint, onCancel, onUndo, onCompare }: {
  session: Session; baseline: BaselinePlan | null; baselineRun: Session | null;
  footprint: string; pending: boolean; locked: boolean; formId: string; compareReady: boolean;
  onFootprint: (value: string) => void; onCancel: () => void; onUndo: () => void; onCompare: () => void;
}) {
  const title = useId();
  const plan = session.view.request.plan;
  const applied = planFootprint(session.view.request);
  const dirty = footprint !== (applied ?? '');
  const valid = validFootprint(footprint);
  const draftDelta = !locked ? draftFootprintDifference(baseline, session, footprint) : null;
  const quantities = appliedPlanQuantities(baselineRun, session, pending);
  const products = product.safeParse(plan).data?.products;
  const single = products?.length === 1 ? products[0] : null;
  const values = compositionInputs(session.view.request);
  const rateBps = values?.finance.loan.annual_rate_bps.value;
  const finance = [
    ['평균 분양가', values?.scenario.price_rows[0].price_krw, '원/세대'],
    ['공사비 단가', values?.scenario.construction_rate_krw_m2, '원/m²'],
    ['PF 금리', rateBps == null ? null : String(Number(rateBps) / 100), '%'],
    ['기준 건축면적', values?.plan.areas.building_footprint_m2, 'm²'],
  ] as const;
  const shown = quantities.filter(row => row.key === 'general_sale_units' || row.key === 'building_footprint_m2');
  return <section className="cv-stack-32" aria-labelledby={title}>
    <h2 id={title} className="peak-sr-only">물량 편집과 A/B 비교</h2>
    <div className="cv-split-left">
      <section aria-label="입력" className="cv-stack-32">
        <div className="cv-stack">
          <div className="cv-head"><h3 className="cv-h2">B안 물량</h3><span className="cv-sub">A는 기준값으로 고정됩니다</span></div>
          <div className="cv-surface cv-studio-editor">
            <div className="cv-label"><label htmlFor={`${title}-units`}>일반분양 세대수</label><span className="cv-input"><input id={`${title}-units`} readOnly value={single?.units ?? ''} placeholder="물량별 상세 원문 확인" aria-describedby={`${title}-scope`} /><span aria-hidden="true">세대</span></span></div>
            <div className="cv-label"><label htmlFor={`${title}-area`}>주택형 단위면적 (m²)</label><span className="cv-input"><input id={`${title}-area`} readOnly value={single?.private_m2 ?? ''} placeholder="주택형별 원문 확인" aria-describedby={`${title}-scope`} /><span aria-hidden="true">m²</span></span></div>
            <div className="cv-label"><label htmlFor={`${title}-footprint`}>건축면적 (m²)</label><span className="cv-input"><input id={`${title}-footprint`} type="number" min="0.1" step="0.1" value={footprint} disabled={locked} aria-invalid={dirty && !valid || undefined} onChange={event => onFootprint(event.target.value)} /><span aria-hidden="true">m²</span></span></div>
            {dirty && !valid && <p className="bad" role="status">건축면적을 0m²보다 크게 입력하세요.</p>}
            <div className="cv-studio-actions"><Button disabled={locked} onClick={onUndo}>되돌리기</Button><Button kind="primary" type="submit" form={formId} disabled={locked || !dirty || !valid} loading={locked} loadingLabel="적용 중…">B안에 적용</Button></div>
            {dirty && <div className="cv-studio-applied"><span>편집 중 건축면적 입력 차이 (B−A) · {draftDelta === null ? '표시 보류' : `${draftDelta} m²`}</span><Button disabled={locked} onClick={onCancel}>편집 취소</Button></div>}
            <p id={`${title}-scope`} className="cv-tech">세대수·단위면적은 현재 편집 계약에서 읽기 전용입니다. 건축면적은 Finance와 공유하는 미검증 가정이며 공사비 기준면적과 별도입니다.</p>
          </div>
        </div>
        <div className="cv-stack">
          <div className="cv-head"><h3 className="cv-h2">금융 가정 4개</h3><span className="cv-sub">물량과 별개로 사업수지에서 계산합니다</span></div>
          <div className="cv-panel cv-facts cv-studio-finance">{finance.map(([label, value, unit]) => <div className="cv-fact" key={label}><span>{label}</span><span>{value == null ? '미입력' : `${Number(value).toLocaleString('ko-KR')} ${unit}`}</span></div>)}</div>
          <a href="#/finance" className="peak-button" style={{ alignSelf: 'flex-start' }}>사업수지에서 계산하기</a>
        </div>
      </section>

      <section aria-labelledby={`${title}-result`} className="cv-stack">
        <div className="cv-head-row"><h3 id={`${title}-result`} className="cv-h2">물량 결과 · A와 B 비교</h3><span className="cv-sub">2D 물량표 · 3D 미표시</span></div>
        <div className="cv-surface" style={{ padding: 8, overflowX: 'auto' }}>
          <table className="cv-table"><caption className="peak-sr-only">적용된 C1 물량 · 입력 가정에 따른 계산</caption>
            <thead><tr><th scope="col">항목</th><th scope="col">A · 기준</th><th scope="col">B · 수정안</th><th scope="col">차이 (B−A)</th></tr></thead>
            <tbody>{quantities.map(row => <tr key={row.key}><th scope="row">{row.label}</th><td className="cv-a">{row.a ?? '미산정'}</td><td className="cv-b">{row.b ?? '미산정'}</td><td>{deltaBadge(row.delta)}</td></tr>)}</tbody>
          </table>
        </div>
        <p className="cv-note-sand">입력 가정에 따른 물량입니다 · 법적 허용 규모 또는 인허가 가능 여부를 뜻하지 않습니다 · 계산·버전 확인 전에는 차이를 표시하지 않습니다</p>
        {pending && <p role="status" className="cv-tech">입력 변경 · 적용 후 현재 입력으로 Finance에서 재계산하세요.</p>}
        {!baselineRun && <p className="cv-tech">{plan.plan_id.startsWith('rebound-plan-') ? '이전 가정을 연결한 사업지는 독립된 기준 A 계산을 아직 연결할 수 없습니다.' : '기준 A의 현재 계산이 연결되면 물량 차이를 표시합니다.'}</p>}
        <Button disabled={!compareReady || pending} onClick={onCompare} style={{ alignSelf: 'flex-start' }}>현재 A/B 물량 계산 확인</Button>
        <div className="cv-panel cv-studio-checks">
          <span className="cv-eyebrow">적용 전 확인</span>
          <div>{[['출처', `${session.view.mode} · ${session.view.source.source_version}`], ['법적 적합', 'Rule OFF · 별도 전문가 검토'], ['3D', '데이터·권리 미확인']].map(([label, detail]) =>
            <div key={label}><strong>{label}</strong><span>{detail}</span></div>)}</div>
        </div>
      </section>
    </div>

    <div className="cv-split-right">
      <section aria-labelledby={`${title}-cmp`} className="cv-stack">
        <div className="cv-head"><h3 id={`${title}-cmp`} className="cv-h2">A안·B안 수량 대조</h3><span className="cv-sub">같은 사업지 · 금융 조건 비교와 별개</span></div>
        <div className="cv-surface" style={{ padding: 8, overflowX: 'auto' }}>
          <table className="cv-table cv-table-plain"><caption className="peak-sr-only">A안·B안 물리적 값 대조</caption>
            <thead><tr><th scope="col">물리적 값</th><th scope="col">A · 기준</th><th scope="col">B · 가정</th><th scope="col">차이 · 검토용</th></tr></thead>
            <tbody>{shown.map(row => <tr key={row.key}><th scope="row">{row.label}</th><td>{row.a ?? '미산정'}</td><td>{row.b ?? '미산정'}</td><td>{deltaBadge(row.delta)}</td></tr>)}
              <tr><th scope="row">출처·범위</th><td>{plan.source_version}</td><td>{plan.source_version}</td><td><span className="cv-badge cv-b-muted">동일성 확인</span></td></tr></tbody>
          </table>
        </div>
        <p className="cv-tech">입력 가정의 단순 뺄셈입니다<br />실제 판본과 물량 검증 전입니다</p>
      </section>
      <aside aria-labelledby={`${title}-boundary`} className="cv-panel cv-studio-boundary">
        <span className="cv-eyebrow">비교의 경계</span>
        <h3 id={`${title}-boundary`} className="cv-h2">물량과 금융 가정은 섞지 않습니다</h3>
        <div className="cv-fact"><span>PF 금리 · 금융 가정</span><span className="cv-big">{rateBps == null ? '미입력' : `${Number(rateBps) / 100} %`}</span></div>
        <p className="cv-tech">3D를 열 수 없어도 이 2D 표와 되돌리기, 근거 상태는 그대로 유지됩니다</p>
      </aside>
    </div>
  </section>;
}
