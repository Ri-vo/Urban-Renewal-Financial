import { useDraftSnapshot, type DraftProps } from './editor-drafts';
import { GroupedNumberInput } from './GroupedNumberInput';
import { useEffect, useState } from 'react';
import type { ReviewRequest } from '../../contracts';
import { Button } from '../../previews/evidence-and-claims/primitives';
import { initialPriceRows, priceRowsState, type PriceRowValue } from './price-rows';
import {
  formatBenchmarkEvidenceDetail,
  formatCompactSalePrice,
  salePriceReferenceFor,
  salePriceRowProvenance,
  type SalePriceBenchmarkRow,
} from './price-adoption';

export function HousingPrices({ savedDraft, onDraftState, request, locked, onDirty, onApply, onOpenDevelopment, onRefreshBenchmarks, onAdoptBenchmarkReference }: DraftProps<'housing'> & {
  request: ReviewRequest; locked: boolean; onDirty: (dirty: boolean) => void;
  onApply: (request: ReviewRequest) => Promise<void>;
  onOpenDevelopment?: () => void;
  onRefreshBenchmarks?: () => Promise<void>;
  onAdoptBenchmarkReference?: (rowId: string, reference: SalePriceBenchmarkRow) => Promise<void>;
}) {
  const state = priceRowsState(request);
  const rows = state.kind === 'rows' ? state.rows : [];
  const base = request.budget.base_evidence as Record<string, Record<string, unknown>>;
  const initialVat = String(base.general_sale?.vat_basis ?? 'not_applicable');
  const [prices, setPrices] = useState<Record<string, string>>(savedDraft?.prices ?? {});
  const [units, setUnits] = useState<Record<string, string>>(savedDraft?.units ?? {});
  const [vatBasis, setVatBasis] = useState(savedDraft?.vatBasis ?? initialVat);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(false);
  const dirty = Object.keys(prices).length > 0 || Object.keys(units).length > 0 || vatBasis !== initialVat;
  useDraftSnapshot({ prices, units, vatBasis }, dirty, onDraftState);
  // #300 잔여: 같은 주택형에 가격 행이 둘 이상이고 그 행 세대수가 미확정(null)이며 주택형 세대수가
  // 확정된 경우에만 층별 세대수를 입력받는다. 주택형 세대수는 바꾸지 않고 행 분할만 바꾼다.
  const productUnits = new Map<string, number>();
  const productAreas = new Map<string, string>();
  for (const product of Array.isArray(request.plan.products) ? request.plan.products as Record<string, unknown>[] : []) {
    if (typeof product.type_id === 'string' && typeof product.units === 'number' && Number.isSafeInteger(product.units) && product.units > 0) {
      productUnits.set(product.type_id, productUnits.has(product.type_id) ? NaN : product.units);
      const area = Number(product.private_m2);
      if (Number.isFinite(area) && area > 0) productAreas.set(product.type_id, area.toLocaleString('ko-KR', {maximumFractionDigits: 2}));
    }
  }
  const unitsEditable = (row: PriceRowValue) => row.units === null && Number.isSafeInteger(productUnits.get(row.type_id)) &&
    rows.filter(other => other.type_id === row.type_id).length > 1;
  const editMode = editing || dirty;
  useEffect(() => { onDirty(dirty); return () => onDirty(false); }, [dirty, onDirty]);
  if (state.kind === 'empty') {
    return <section className="cv-panel"><h4 style={{margin:"0 0 10px",fontSize:14,fontWeight:600}}>일반분양 주택형별 가격</h4>
      {state.canCreate
        ? <div role="status"><p>주택형별 예상 분양가는 재산정 시 자동 조회합니다.</p>
          <Button type="button" disabled={locked} onClick={async () => {
            try {
              setError('');
              await onApply({ ...request, scenario: { ...request.scenario, price_rows: initialPriceRows(request) } });
            } catch (reason) {
              setError(reason instanceof Error ? reason.message : '가격 행을 만들지 못했습니다.');
            }
          }}>주택형으로 가격 행 만들기</Button></div>
        : <div className="pf-housing-empty"><p role="status">등록된 일반분양 주택형이 없습니다.</p>{onOpenDevelopment && <button type="button" className="pf-inline-action" disabled={locked} onClick={onOpenDevelopment}>물량 편집 ↗</button>}</div>}
      {error && <p role="alert">{error}</p>}
    </section>;
  }
  if (state.kind === 'invalid') {
    return <section className="cv-panel"><h4 style={{margin:"0 0 10px",fontSize:14,fontWeight:600}}>일반분양 주택형별 가격</h4>
      <div role="alert"><p>가격 행의 형식이 올바르지 않습니다.</p>
        <ul>{state.problems.map(problem => <li key={problem}>{problem}</li>)}</ul>
        <p>저장된 값은 바꾸거나 지우지 않았습니다. 형식 오류가 있는 동안에는 이 화면에서 편집하지 않습니다. 현재 검토를 다시 불러오거나 물량 편집에서 주택형을 확인하세요.</p></div>
    </section>;
  }
  return <section id="housing-prices" className="cv-panel"><h4 style={{margin:"0 0 10px",fontSize:14,fontWeight:600}}>일반분양 주택형별 가격</h4>
    <form onSubmit={async event => {
      event.preventDefault();
      if (!dirty || locked) return;
      // 빈 세대수는 0으로 바꾸지 않고 미확정(null)으로 둔다.
      const changed = rows.map(row => ({ ...row, price_krw: prices[row.row_id] === undefined
        ? row.price_krw : prices[row.row_id] === '' ? null : Number(prices[row.row_id]),
        units: units[row.row_id] === undefined || units[row.row_id] === '' ? row.units : Number(units[row.row_id]) }));
      const integer = (value: string) => value === '' || (/^\d+$/.test(value) && Number.isSafeInteger(Number(value)));
      if (!Object.values(prices).every(integer)) {
        setError('가격을 원 단위의 0 이상 정수로 입력하세요.');
        return;
      }
      if (!Object.values(units).every(integer)) {
        setError('세대수를 0 이상 정수로 입력하세요. 비워 두면 미확정으로 남습니다.');
        return;
      }
      const unitsChanged = changed.some((row, index) => row.units !== rows[index].units);
      const pricesChanged = changed.some((row, index) => row.price_krw !== rows[index].price_krw);
      const note = unitsChanged && pricesChanged ? '사용자가 주택형별 일반분양 가격과 층별 세대수(사용자 가정)를 입력했습니다.'
        : unitsChanged ? '사용자가 층별 세대수(사용자 가정)를 입력했습니다.'
        : pricesChanged ? '사용자가 주택형별 일반분양 가격을 입력했습니다.'
        : '사용자가 일반분양 VAT 기준을 확인했습니다.';
      const base = request.budget.base_evidence as Record<string, Record<string, unknown>>;
      try {
        setError('');
        await onApply({ ...request, scenario: { ...request.scenario, price_rows: changed },
          budget: { ...request.budget, base_evidence: { ...base, general_sale: {
            ...base.general_sale, status: 'assumed', vat_basis: vatBasis, note,
          } } } });
      } catch (reason) {
        // 서버(C1)는 같은 주택형 행 세대수가 모두 확정됐을 때 합이 주택형 세대수와 다르면 거절한다.
        // 그 경우 어느 주택형의 합이 어긋났는지 사용자 문구로 보인다. 그 밖의 거절은 받은 사유 그대로.
        const mismatches = unitsChanged ? [...new Set(changed.map(row => row.type_id))].flatMap(typeId => {
          const typeRows = changed.filter(row => row.type_id === typeId);
          const target = productUnits.get(typeId);
          if (!Number.isSafeInteger(target) || typeRows.some(row => row.units === null)) return [];
          const sum = typeRows.reduce((total, row) => total + row.units!, 0);
          return sum === target ? [] : [`${typeId}: 층별 세대수 합 ${sum}세대 ≠ 주택형 ${target}세대`];
        }) : [];
        setError(mismatches.length
          ? `세대수 합이 주택형 세대수와 달라 적용되지 않았습니다. ${mismatches.join(', ')}. 주택형 세대수는 바꾸지 않으므로 층별 세대수를 다시 나눠 입력하세요.`
          : reason instanceof Error ? reason.message : '가격을 적용하지 못했습니다.');
      }
    }}>
      <fieldset disabled={locked}>
        <div style={{overflowX:'auto'}}>
        <table style={{width:'100%',fontSize:12,borderCollapse:'collapse'}}>
        <thead><tr><th scope="col" style={{textAlign:'left'}}>전용면적</th><th scope="col">세대수</th><th scope="col" style={{textAlign:'right'}}>분양가 (원/세대)</th><th scope="col">근거</th></tr></thead>
        <tbody>{rows.map(row => {
          const provenance = salePriceRowProvenance(request, row.row_id, row.price_krw);
          const expandedRef = row.price_krw === null ? salePriceReferenceFor(request, row.row_id) : null;
          const area = productAreas.get(row.type_id);
          return <tr key={row.row_id} style={{borderBottom:'1px solid var(--border, #e6e3df)'}}>
          <th scope="row" style={{textAlign:'left',padding:'9px 3px',fontWeight:500}} title={row.type_id}>{area ? area + '㎡' : row.type_id}{typeof row.floor === 'string' && row.floor && row.floor !== '미지정' && <small style={{display:'block'}}>{row.floor}</small>}</th>
          <td style={{textAlign:'center'}}>{!(editMode && unitsEditable(row)) && (row.units ?? '—')}
          {editMode && unitsEditable(row) && <input aria-label={`세대수 ${row.type_id} ${String(row.floor ?? row.row_id)}`} inputMode="numeric" style={{width:65}}
            placeholder="미확정" value={units[row.row_id] ?? ''} onChange={event => {
              const next = event.target.value.trim();
              setUnits(previous => {
                const entries = { ...previous };
                if (next === '') delete entries[row.row_id];
                else entries[row.row_id] = next;
                return entries;
              });
            }} />}</td>
          <td style={{textAlign:'right',padding:'6px 3px'}}>
          {editMode ? <GroupedNumberInput aria-label={`${area ?? row.type_id} 분양가`} placeholder="미산정" value={prices[row.row_id] ?? row.price_krw ?? ''}
            onRawChange={next => { setPrices(previous => {
              const entries = { ...previous };
              if (next === String(row.price_krw ?? '')) delete entries[row.row_id];
              else entries[row.row_id] = next;
              return entries;
            }); }} /> : (row.price_krw == null ? <span className="muted">미산정</span> : row.price_krw.toLocaleString('ko-KR'))}</td>
          <td style={{textAlign:'right',padding:'6px 3px'}} title={provenance.detail ?? undefined}><span className="cv-badge cv-b-stone" style={{fontSize:'0.78em'}}>{provenance.benchmark?.confirmation === 'finance_expected_report' && !provenance.benchmark.stale && provenance.benchmark.eligibility_status === 'expected_reference' ? '예상' : provenance.label}</span>
          {editMode && provenance.detail && <small className="cv-input-provenance"> 단가 출처 · {provenance.detail}</small>}
          {expandedRef && (
            <small className="cv-input-provenance">
              {' '}참고 분양가 {formatCompactSalePrice(expandedRef.resolved_price_krw)} · {formatBenchmarkEvidenceDetail(expandedRef)}
              {onAdoptBenchmarkReference && (
                <>
                  {' '}
                  <button
                    type="button"
                    className="cv-link-button"
                    disabled={locked || dirty}
                    onClick={async event => {
                      event.preventDefault();
                      try {
                        setError('');
                        await onAdoptBenchmarkReference(row.row_id, expandedRef);
                      } catch (reason) {
                        setError(reason instanceof Error ? reason.message : '참고 분양가를 채택하지 못했습니다.');
                      }
                    }}
                  >
                    참고 분양가 채택
                  </button>
                </>
              )}
            </small>
          )}
        </td></tr>;
        })}</tbody></table></div>
        {!editMode && <button type="button" className="cv-link-button" disabled={locked} onClick={()=>setEditing(true)}>가격 수정</button>}
        {editMode && <label>일반분양 VAT 기준<select value={vatBasis} onChange={e => setVatBasis(e.target.value)}>
          <option value="not_applicable">해당 없음</option>
          <option value="included">VAT 포함</option>
          <option value="excluded">VAT 별도</option>
        </select></label>}
      </fieldset>
      {rows.some(unitsEditable) && <p role="status">층별 세대수 입력은 사용자 가정입니다. 주택형 세대수는 바꾸지 않고 행 분할만 바꾸며, 같은 주택형 행의 세대수 합이 주택형 세대수({[...new Set(rows.filter(unitsEditable).map(row => row.type_id))].map(typeId => `${typeId} ${productUnits.get(typeId)}세대`).join(', ')})와 같아야 적용됩니다. 비워 둔 행은 미확정으로 남습니다.</p>}
      {rows.some(row => row.units === null) && <p role="status">세대수가 미확정(미확인)인 행이 있어 일반분양 수입이 산정되지 않습니다. ‘직전 가정 되돌리기’로 이전 층별 세대수를 복원할 수 있습니다.</p>}
      {error && <p role="alert">{error}</p>}
      {rows.some(row => row.price_krw === null) && !editMode && <p className="muted">재산정 시 미산정 가격을 다시 조회합니다.</p>}
      {editMode && <Button type="button" onClick={() => { setPrices({}); setUnits({}); setVatBasis(initialVat); setError(''); setEditing(false); }}>편집 취소</Button>}{' '}
      {dirty && <Button type="submit" kind="primary" disabled={locked}>{Object.keys(units).length ? '가격·세대수 적용' : '가격 적용'}</Button>}
      {editMode && onRefreshBenchmarks && <>
        {' '}
        <Button type="button" disabled={locked || dirty} onClick={async () => {
          try {
            setError('');
            await onRefreshBenchmarks();
          } catch (reason) {
            setError(reason instanceof Error ? reason.message : '시장 기준가를 새로고침하지 못했습니다.');
          }
        }}>시장 기준가 새로고침</Button>
      </>}
    </form>
  </section>;
}
