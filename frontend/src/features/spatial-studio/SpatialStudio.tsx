import { useId } from 'react';
import { z } from 'zod';
import type { Session } from '../../contracts';
import { appliedPlanQuantities, draftFootprintDifference, planFootprint, validFootprint, type BaselinePlan } from './studio-model';
import { Button } from '../../previews/evidence-and-claims/primitives';
import { StatusBadge } from '../../shared/ui/StatusBadge';

const product = z.object({ products: z.array(z.object({ units: z.int().nonnegative(), private_m2: z.union([z.string(), z.number()]).nullable() })) });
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
  return <section className="peak-stack" aria-labelledby={title}>
    <h2 className="peak-sr-only" id={title}>B안 편집과 A/B 비교</h2>
    <div className="peak-studio-grid">
      <div className="peak-stack">
        <section className="card peak-studio-editor"><div className="peak-section-head"><h3>B안 물량</h3><small>A안은 기준값으로 유지</small></div>
          <label>일반분양 세대수<input readOnly value={single?.units ?? ''} placeholder="물량별 상세 원문 확인" aria-describedby={`${title}-scope`} /></label>
          <label>주택형 단위면적 (m²)<input readOnly value={single?.private_m2 ?? ''} placeholder="주택형별 원문 확인" aria-describedby={`${title}-scope`} /></label>
          <label>건축면적 (m²)<input type="number" min="0.1" step="0.1" value={footprint} disabled={locked} aria-invalid={dirty && !valid || undefined} onChange={event => onFootprint(event.target.value)} /></label>
          {dirty && !valid && <p className="bad" role="status">건축면적을 0m²보다 크게 입력하세요.</p>}
          <div className="actions"><Button disabled={locked} onClick={onUndo}>되돌리기</Button><Button kind="primary" type="submit" form={formId} disabled={locked || !dirty || !valid} loading={locked} loadingLabel="적용 중…">B안에 적용</Button></div>
          {dirty && <Button disabled={locked} onClick={onCancel}>편집 취소</Button>}
          <p id={`${title}-scope`} className="muted" style={{ marginTop: 16 }}>세대수·단위면적은 현재 편집 계약에서 읽기 전용입니다. 건축면적은 Finance와 공유하는 미검증 가정이며 공사비 기준면적과 별도입니다.</p>
        </section>
        <section className="peak-studio-finance">
          <h3>금융 가정 4개</h3>
          <p className="muted">물량과 별개로 금융 입력에서 설정합니다 · 이 화면에서는 읽기 전용입니다</p>
          <dl>
            <div><dt>일반분양 단가</dt><dd>{session.view.request.scenario.price_rows.length === 1 ?
              String(session.view.request.scenario.price_rows[0].price_krw ?? '미확인') + ' 원/세대' : '복수 가격 · 별도 확인'}</dd></div>
            <div><dt>공사비 단가</dt><dd>{String(session.view.request.scenario.construction_rate_krw_m2 ?? '미확인')} 원/㎡</dd></div>
            <div><dt>PF 금리</dt><dd>{String(session.view.request.finance.loan.annual_rate_bps.value ?? '미확인')} bps</dd></div>
            <div><dt>공사 기간</dt><dd>미확인 · 계산 기간과 구분</dd></div>
          </dl>
          <a className="peak-button" href="#/finance">사업수지에서 계산하기</a>
        </section>
      </div>
      <div className="peak-stack">
        <section className="card peak-studio-compare"><div className="peak-section-head"><h3>물량 결과 · A와 B 비교</h3><small>2D 물량표 · 3D 미표시</small></div>
          <div className="peak-table-scroll"><table><caption>적용된 C1 물량 · 입력 가정에 따른 계산</caption><thead><tr><th scope="col">항목</th><th scope="col">A · 기준</th><th scope="col">B · 수정안</th><th scope="col">차이 (B−A)</th></tr></thead><tbody>{quantities.map(row => <tr key={row.key}><th scope="row">{row.label}</th><td>{row.a ?? '미산정'}</td><td>{row.b ?? '미산정'}</td><td>{row.delta === null ? <StatusBadge label="표시 보류" /> : row.delta}</td></tr>)}</tbody></table></div>
          <div className="peak-notice">입력 가정에 따른 물량입니다. 법적 허용 규모 또는 인허가 가능 여부를 뜻하지 않습니다. 계산·버전 확인 전에는 차이를 표시하지 않습니다.</div>
          {dirty && <p className="muted" style={{ marginTop: 16 }}>편집 중 건축면적 입력 차이 (B−A): {draftDelta === null ? '표시 보류' : `${draftDelta} m²`} · 공식 물량 산출값과 구분합니다.</p>}
          {pending && <p role="status">입력 변경 · 적용 후 현재 입력으로 Finance에서 재계산하세요.</p>}}
          {!baselineRun && <p className="muted" style={{ marginTop: 16 }}>{plan.plan_id.startsWith('rebound-plan-') ? '이전 가정을 연결한 사업지는 독립된 기준 A 계산을 아직 연결할 수 없습니다.' : '기준 A의 현재 계산이 연결되면 물량 차이를 표시합니다.'}</p>}
          <Button disabled={!compareReady || pending} onClick={onCompare}>현재 A/B 물량 계산 확인</Button>
        </section>
        <div className="peak-verification">{[['출처', `${session.view.mode} · ${session.view.source.source_version}`], ['법적 적합', 'Rule OFF · 별도 전문가 검토'], ['3D', '데이터·권리 미확인']].map(([label, detail]) => <div className="peak-inset" key={label}><small>확인 필요</small><h4>{label}</h4><p>{detail}</p></div>)}</div>
        <div className="actions" style={{ justifyContent: 'flex-end' }}><a className="peak-button" href="#/finance">금융 연결 확인</a></div>
      </div>
    </div>
    <div className="peak-studio-bottom">
      <section className="peak-studio-quantity-review">
        <h3>A안·B안 수량 대조</h3>
        <p className="muted">현재 입력 및 계산에 근거한 값입니다 · 두 안이 동일 범위·판본일 때 차이를 표시합니다</p>
        <div className="peak-table-scroll"><table>
          <thead><tr><th>물량 항목</th><th>A안</th><th>B안</th><th>차이</th></tr></thead>
          <tbody>{quantities.map(row => <tr key={row.key}><th scope="row">{row.label}</th>
            <td>{row.a ?? '미산정'}</td><td>{row.b ?? '미산정'}</td>
            <td>{row.delta ?? '확인 필요'}</td></tr>)}</tbody>
        </table></div>
      </section>
      <aside className="peak-studio-boundary">
        <h3>물량과 금융 가정은 섞지 않습니다</h3>
        <p>물량 비교는 같은 사업지·판본·계산 범위를 확인한 뒤 해석합니다</p>
        <p>분양 단가·공사비·금리는 Finance에서만 변경합니다</p>
        <p>법적 허용 규모·3D 실물성은 이 표만으로 판단하지 않습니다</p>
      </aside>
    </div>
  </section>;
}
