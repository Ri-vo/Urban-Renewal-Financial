import { groupedDecimal } from '../finance/money-format';
import { useId, useState, type ReactNode } from 'react';
import { z } from 'zod';
import type { Session } from '../../contracts';
import { appliedPlanQuantities, draftFootprintDifference, planFootprint, validFootprint, type BaselinePlan } from './studio-model';
import { Button } from '../../previews/evidence-and-claims/primitives';

const product = z.object({ total_units: z.int().nonnegative().nullish(), products: z.array(z.object({ units: z.int().nonnegative(),
  type_id: z.string(), private_m2: z.union([z.string(), z.number()]).nullable() })).nullable(),
  allocations: z.object({ general_sale: z.int().nonnegative().nullable() }).nullish(),
  areas: z.object({ observed_total_gfa_m2: z.string().nullish() }).optional(),
});

const primaryQuantities = ['total_units', 'general_sale_units', 'building_footprint_m2', 'total_gfa_m2', 'construction_basis_area_m2'];

function QuantityValue({ value, missing, catalog }: { value: string | null; missing: string; catalog?: boolean }) {
  // 12/07 · 기호(?·—) 대신 뜻을 글자로 바로 쓴다. 표 아래 범례가 필요 없다.
  if (value === null) return <span className="cv-spatial-missing">{missing}</span>;
  return <>{groupedDecimal(value)}{catalog && <sup title="카탈로그 참고값">참고</sup>}</>;
}

export function SpatialStudio({ session, baseline, baselineRun, footprint, pending, locked, applying, financeDraftDirty,
  compareReady, developmentEditor, recovery, onFootprint, onCancel, onApply, onUndo, onCompare }: {
  session: Session; baseline: BaselinePlan | null; baselineRun: Session | null;
  footprint: string; pending: boolean; locked: boolean; applying: boolean; financeDraftDirty: boolean; compareReady: boolean;
  developmentEditor: ReactNode; recovery: ReactNode;
  onFootprint: (value: string) => void; onCancel: () => void; onApply: () => void; onUndo: () => void; onCompare: () => void;
}) {
  const title = useId();
  const [showDetails, setShowDetails] = useState(false);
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
    const pair = row.key === 'total_units' ? [priorPlan?.total_units, currentPlan?.total_units]
      : row.key === 'general_sale_units' ? [priorPlan?.allocations?.general_sale, currentPlan?.allocations?.general_sale]
      : row.key === 'building_footprint_m2' ? [baseline && planFootprint(baseline.request), applied]
      : row.key === 'total_gfa_m2' ? [priorPlan?.areas?.observed_total_gfa_m2, currentPlan?.areas?.observed_total_gfa_m2] : [];
    const [a, b] = pair.map(value => value == null ? null : String(value));
    return { ...row, a: row.a ?? a ?? null, b: row.b ?? (pending ? null : b ?? null),
      delta: row.key === 'building_footprint_m2' && baseline && applied
        ? draftFootprintDifference(baseline, session, applied) : row.delta };
  });
  const mainRows = quantities.filter(row => primaryQuantities.includes(row.key))
    .sort((a, b) => primaryQuantities.indexOf(a.key) - primaryQuantities.indexOf(b.key));
  const detailRows = quantities.filter(row => !primaryQuantities.includes(row.key));
  const catalog = project?.basic_information;
  const catalogUnits = catalog?.fields['공급 예정 세대수'];
  const isCatalog = (source: unknown, value: string | null) => value !== null &&
    source === catalog?.catalog_edition && catalogUnits != null && Number(value) === Number(catalogUnits);
  const renderRow = (row: typeof quantities[number]) => {
    const direct = !!project && ['total_units', 'general_sale_units', 'building_footprint_m2', 'total_gfa_m2'].includes(row.key);
    const catalogA = row.key === 'total_units' && isCatalog(baseline?.request.plan.source_version, row.a);
    const catalogB = row.key === 'total_units' && isCatalog(plan.source_version, row.b);
    const changed = row.delta !== null && row.delta !== '0';
    return <tr key={row.key}>
      <th scope="row">{row.label}</th>
      <td><QuantityValue value={row.a} missing={direct ? '미확인' : '미산정'} catalog={catalogA} /></td>
      <td className={changed ? 'cv-spatial-changed' : undefined}>
        <QuantityValue value={row.b} missing={direct && !pending ? '미확인' : '미산정'} catalog={catalogB} />
      </td>
      <td className={changed ? 'cv-spatial-changed' : undefined}>
        {row.delta === null ? <QuantityValue value={null} missing="비교 불가" />
          : (row.delta.startsWith('+') ? '+' : '') + groupedDecimal(row.delta)}
      </td>
    </tr>;
  };
  // 12/07 · 기준안 이후 적용한 변경이 없으면 되돌릴 것이 없으므로 버튼을 끈다(판본 번호 차이는 무시).
  const withoutVersions = (value: unknown) => JSON.stringify(value, (key, item) => key === 'version' || key === 'plan_version' ? undefined : item);
  const nothingToUndo = !!baseline && withoutVersions(baseline.request) === withoutVersions(session.view.request);
  const invalid = dirty && !valid;
  const errorId = `${title}-error`;
  const sourceId = `${title}-source`;
  const baseArea = baseline && planFootprint(baseline.request);
  return <>
    <div className="cv-spatial-grid">
      <section className="cv-surface cv-spatial-card cv-spatial-edit" aria-labelledby={`${title}-edit`} data-quick-dirty={dirty}>
        <h2 id={`${title}-edit`} className="cv-h2">수정안 편집</h2>
        <div className="cv-stack cv-spatial-quick">
          <div className="cv-label"><label htmlFor={`${title}-footprint`}>건축면적 (m²)</label>
            <span className="cv-input"><input id={`${title}-footprint`} type="number" min="0" step={project ? '0.0001' : '0.1'}
              placeholder="건축면적 입력" value={footprint} disabled={locked} aria-invalid={invalid || undefined}
              aria-describedby={invalid ? `${sourceId} ${errorId}` : sourceId} onChange={event => onFootprint(event.target.value)} />
              <span aria-hidden="true">㎡</span>
            </span>
          </div>
          <p id={sourceId} className="cv-tech">기준안 {baseArea === null ? '미확인' : `${groupedDecimal(baseArea)} ㎡`}
            {project && applied !== null && <> · {plan.evidence_status === 'observed' ? '연결된 개발 계획 기록' : '건축면적 · 사용자가 수정한 가정'}</>}
          </p>
          {invalid && <p id={errorId} className="bad" role="status">0보다 큰 면적을 소수점 {project ? 4 : 1}자리까지 입력하세요.</p>}
          {dirty && !invalid && <p className="cv-tech" role="status">미적용 변경사항{draftDelta !== null && <> · 기준안 대비 {draftDelta} ㎡</>}</p>}
          <div className="cv-studio-actions">
            {dirty ? <Button disabled={applying} onClick={onCancel}>편집 취소</Button>
              : <Button disabled={locked || financeDraftDirty || nothingToUndo} onClick={onUndo}
                title={nothingToUndo ? '기준안 이후 적용한 변경이 없습니다' : undefined}>직전 적용 되돌리기</Button>}
            <Button kind="primary" onClick={onApply} disabled={locked || financeDraftDirty || !dirty || !valid}
              loading={applying && dirty} loadingLabel="적용 중…">수정안에 적용</Button>
          </div>
        </div>
        {financeDraftDirty && <p className="cv-tech">사업수지에서 편집 중인 입력을 먼저 적용하거나 되돌리세요.</p>}
        {recovery}
        {developmentEditor}
      </section>
      <section className="cv-surface cv-spatial-card cv-spatial-comparison" aria-labelledby={`${title}-result`}>
        <h2 id={`${title}-result`} className="cv-h2">물량 비교</h2>
        <div className="cv-spatial-table-wrap">
          <table className="cv-table cv-spatial-table">
            <thead><tr><th scope="col">항목</th><th scope="col">기준안</th><th scope="col">수정안</th><th scope="col">증감</th></tr></thead>
            <tbody>{mainRows.map(renderRow)}</tbody>
            <tbody id={`${title}-details`} hidden={!showDetails}>{detailRows.map(renderRow)}</tbody>
          </table>
        </div>
        {catalogUnits != null && <p className="cv-tech">
          카탈로그 참고값 {groupedDecimal(catalogUnits, String(catalogUnits))}세대
          {Number(catalogUnits) === 0 ? ' · 실제 공급 여부 미확인' : ' · 인허가 확정 물량 미확인'}
        </p>}
        <button type="button" className="cv-link-button" aria-expanded={showDetails} aria-controls={`${title}-details`}
          onClick={() => setShowDetails(value => !value)}>{showDetails ? '세부 물량 접기' : '세부 물량 보기'}</button>
        {showDetails && <div className="cv-stack">
          <p className="cv-tech">{plan.plan_id.startsWith('rebound-plan-')
            ? '이전 가정을 연결한 사업지는 독립된 기준안 계산을 아직 연결할 수 없습니다.'
            : '계산 물량의 증감은 같은 범위와 기준으로 산정한 결과에서 확인할 수 있습니다.'}</p>
          <Button disabled={!compareReady || pending} onClick={onCompare}>기준안과 수정안 계산 물량 비교</Button>
        </div>}
        {!!products?.length && <details className="cv-spatial-disclosure"><summary>적용 주택형 상세 · 읽기 전용</summary>
          <div className="cv-spatial-table-wrap"><table className="cv-table cv-spatial-table"><thead><tr>
            <th scope="col">주택형</th><th scope="col">세대수</th><th scope="col">전용면적 (㎡)</th>
          </tr></thead><tbody>{products.map(row => <tr key={row.type_id}><th scope="row">{row.type_id}</th>
            <td>{row.units}</td><td>{row.private_m2 ?? '미확인'}</td></tr>)}</tbody></table></div>
        </details>}
      </section>
    </div>
    <div className="cv-spatial-next">
      <p className="cv-tech">분양가·공사비·금리는 사업수지에서 확인하고 산정하세요.</p>
      <a href="#/finance" className="peak-button peak-button--primary">사업수지 검토</a>
    </div>
  </>;
}
