import { useState } from 'react';
import { blankProduct, type ProductDraft, type ProductsMode } from './development-draft';
import { formatAreaDisplay, formatCountDisplay } from './plan-provenance';

interface RawProductObservation {
  type_id?: string;
  private_m2?: unknown;
  common_m2?: unknown;
  other_common_m2?: unknown;
  supply_m2?: unknown;
  contract_m2?: unknown;
}

function sumIfComplete(a: string, b: string): string | null {
  if (!a || !b) return null;
  const na = Number(a);
  const nb = Number(b);
  if (!Number.isFinite(na) || !Number.isFinite(nb) || na < 0 || nb < 0) return null;
  return String(Math.round((na + nb) * 10000) / 10000);
}

export function HousingTypesTable({
  id,
  products,
  productsMode = 'null',
  baseProducts,
  rawProducts,
  expectedMix,
  aggregateGeneralSale,
  observedTotalUnits,
  observedTotalProvenance,
  memberReference,
  member,
  rental,
  locked,
  priceReferenceByType,
  onProductsChange,
  onGeneralSaleChange,
  onMemberChange,
  onRentalChange,
}: {
  id: string;
  products: ProductDraft[];
  productsMode?: ProductsMode;
  baseProducts: ProductDraft[];
  rawProducts: RawProductObservation[];
  expectedMix?: boolean;
  aggregateGeneralSale: string;
  observedTotalUnits: number | null;
  observedTotalProvenance: string;
  memberReference?: string;
  member: string;
  rental: string;
  locked: boolean;
  priceReferenceByType?: Record<string, { priceText: string; label: string }>;
  onProductsChange: (products: ProductDraft[]) => void;
  onGeneralSaleChange: (value: string) => void;
  onConfirmZeroGeneralSale?: () => void;
  onMemberChange: (value: string) => void;
  onRentalChange: (value: string) => void;
}) {
  const [expandedCols, setExpandedCols] = useState(false);

  const updateRow = (index: number, patch: Partial<ProductDraft>) => {
    onProductsChange(products.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  };

  const removeRow = (index: number) => {
    onProductsChange(products.filter((_, i) => i !== index));
  };

  const addRow = () => {
    onProductsChange([...products, { ...blankProduct }]);
  };

  // Derive general sale sum when complete housing-type rows exist
  const hasProducts = products.length > 0;
  const allProductUnitsKnown =
    hasProducts && products.every(row => /^\d+$/.test(row.units.trim()) && Number.isSafeInteger(Number(row.units)));
  const generalSaleSum = hasProducts
    ? allProductUnitsKnown
      ? products.reduce((sum, row) => sum + Number(row.units), 0)
      : null
    : /^\d+$/.test(aggregateGeneralSale.trim())
      ? Number(aggregateGeneralSale)
      : null;

  const memberNum = /^\d+$/.test(member.trim()) ? Number(member) : null;
  const rentalNum = /^\d+$/.test(rental.trim()) ? Number(rental) : null;
  const derivedTotal =
    generalSaleSum !== null && memberNum !== null && rentalNum !== null
      ? generalSaleSum + memberNum + rentalNum
      : null;
  const displayedTotal = derivedTotal !== null && Number.isSafeInteger(derivedTotal) ? derivedTotal : observedTotalUnits;
  const totalBadge = displayedTotal !== null && displayedTotal === observedTotalUnits
    ? observedTotalProvenance
    : derivedTotal !== null && Number.isSafeInteger(derivedTotal) ? '자동 산정' : '미확인';

  // Duplicate / empty name validation
  const seenNames = new Map<string, number>();
  for (const row of products) {
    const trimmed = row.id.trim();
    if (trimmed) seenNames.set(trimmed, (seenNames.get(trimmed) ?? 0) + 1);
  }

  return (
    <section id={id} className="cv-surface cv-spatial-card cv-spatial-housing" aria-labelledby={`${id}-heading`}>
      <div className="cv-spatial-section-head">
        <h2 id={`${id}-heading`} className="cv-h2">주택형·세대 구성{expectedMix && ' (예상)'}</h2>
        <div className="cv-spatial-housing-tools">
          {hasProducts && (
            <button
              type="button"
              className="cv-link-button"
              aria-expanded={expandedCols}
              onClick={() => setExpandedCols(v => !v)}
            >
              {expandedCols ? '기본 열만 보기' : '공용·공급·계약면적 펼치기'}
            </button>
          )}
          {hasProducts && (
            <button type="button" className="cv-link-button" disabled={locked}
              title="주택형별 입력과 연결된 가격 행을 해제하고 일반분양 총세대수를 수정합니다. 적용 전에는 저장되지 않습니다."
              onClick={() => onProductsChange([])}>
              총세대수로 입력
            </button>
          )}
          <button type="button" className="cv-link-button" disabled={locked} onClick={addRow}>
            + 주택형 추가
          </button>
        </div>
      </div>

      <div id={`${id}-body`} className="cv-stack">
        {hasProducts ? (
          <div className="cv-spatial-table-wrap">
            <table className="cv-table cv-spatial-housing-table">
              <thead>
                <tr>
                  <th scope="col">주택형</th>
                  <th scope="col">일반분양 세대수</th>
                  <th scope="col">전용면적 ㎡</th>
                  {priceReferenceByType && <th scope="col">참고 분양가</th>}
                  {expandedCols && (
                    <>
                      <th scope="col">주거공용 ㎡</th>
                      <th scope="col">기타공용 ㎡</th>
                      <th scope="col">공급면적 ㎡</th>
                      <th scope="col">계약면적 ㎡</th>
                      <th scope="col"><span className="peak-sr-only">행 조작</span></th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody>
                {products.map((row, index) => {
                  const baseRow =
                    baseProducts.find(item => (row.sourceTypeId ? item.sourceTypeId === row.sourceTypeId : item.id === row.id)) ??
                    baseProducts[index];
                  const rawRow =
                    rawProducts.find(item => item.type_id === (row.sourceTypeId || row.id)) ?? rawProducts[index];
                  const componentsUnedited =
                    baseRow &&
                    rawRow &&
                    row.private_m2 === baseRow.private_m2 &&
                    row.common_m2 === baseRow.common_m2 &&
                    row.other_common_m2 === baseRow.other_common_m2;
                  const supplyVal = componentsUnedited && rawRow.supply_m2 != null
                    ? String(rawRow.supply_m2)
                    : sumIfComplete(row.private_m2, row.common_m2);
                  const contractVal = componentsUnedited && rawRow.contract_m2 != null
                    ? String(rawRow.contract_m2)
                    : supplyVal != null
                      ? sumIfComplete(supplyVal, row.other_common_m2)
                      : null;
                  const trimmedName = row.id.trim();
                  const nameInvalid = !trimmedName || (seenNames.get(trimmedName) ?? 0) > 1;
                  return (
                    <tr key={row.sourceTypeId || `new-${index}`}>
                      <td>
                        <input
                          type="text"
                          aria-label={`주택형 이름 ${index + 1}`}
                          className="cv-spatial-cell-input cv-spatial-cell-text"
                          value={row.id}
                          disabled={locked}
                          aria-invalid={nameInvalid || undefined}
                          placeholder="예: 59A"
                          onChange={e => updateRow(index, { id: e.target.value })}
                        />
                      </td>
                      <td>
                        <input
                          type="text"
                          inputMode="numeric"
                          aria-label={`${trimmedName || `주택형 ${index + 1}`} 일반분양 세대수`}
                          className="cv-spatial-cell-input cv-spatial-cell-num"
                          value={row.units}
                          disabled={locked}
                          placeholder="미확인"
                          onChange={e => updateRow(index, { units: e.target.value })}
                        />
                      </td>
                      <td>
                        <input
                          type="text"
                          inputMode="decimal"
                          aria-label={`${trimmedName || `주택형 ${index + 1}`} 전용면적`}
                          className="cv-spatial-cell-input cv-spatial-cell-num"
                          value={row.private_m2}
                          disabled={locked}
                          placeholder="미확인"
                          onChange={e => updateRow(index, { private_m2: e.target.value })}
                        />
                      </td>
                      {priceReferenceByType && (() => {
                        const ref = priceReferenceByType[row.sourceTypeId || trimmedName];
                        return (
                          <td className="cv-spatial-derived-cell">
                            <span className="cv-num">{ref ? ref.priceText : '미확인'}</span>
                            <small className="cv-tech" style={{ display: 'block', fontSize: '0.75em' }}>
                              {ref ? ref.label : '가격 미확인'}
                            </small>
                          </td>
                        );
                      })()}
                      {expandedCols && (
                        <>
                          <td>
                            <input
                              type="text"
                              inputMode="decimal"
                              aria-label={`${trimmedName || `주택형 ${index + 1}`} 주거공용면적`}
                              className="cv-spatial-cell-input cv-spatial-cell-num"
                              value={row.common_m2}
                              disabled={locked}
                              placeholder="—"
                              onChange={e => updateRow(index, { common_m2: e.target.value })}
                            />
                          </td>
                          <td>
                            <input
                              type="text"
                              inputMode="decimal"
                              aria-label={`${trimmedName || `주택형 ${index + 1}`} 기타공용면적`}
                              className="cv-spatial-cell-input cv-spatial-cell-num"
                              value={row.other_common_m2}
                              disabled={locked}
                              placeholder="—"
                              onChange={e => updateRow(index, { other_common_m2: e.target.value })}
                            />
                          </td>
                          <td className="cv-spatial-derived-cell">
                            {supplyVal != null ? formatAreaDisplay(supplyVal) : '—'}
                          </td>
                          <td className="cv-spatial-derived-cell">
                            {contractVal != null ? formatAreaDisplay(contractVal) : '—'}
                          </td>
                          <td className="cv-spatial-action-cell">
                            <button
                              type="button"
                              className="cv-spatial-row-remove"
                              aria-label={`${trimmedName || `주택형 ${index + 1}`} 삭제`}
                              disabled={locked}
                              onClick={() => removeRow(index)}
                            >
                              ×
                            </button>
                          </td>
                        </>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : null}

        <div className="cv-spatial-housing-summary">
          <div className="cv-spatial-summary-total">
            <span className="cv-tech">전체 세대수{totalBadge !== '미확인' ? ` · ${totalBadge}` : ''}</span>
            <strong className="cv-num">{displayedTotal !== null ? `${formatCountDisplay(displayedTotal)}세대` : '미확인'}</strong>
          </div>
          {hasProducts ? (
            <div className="cv-spatial-summary-item">
              <span className="cv-tech">일반분양 세대수</span>
              <strong className="cv-num">{generalSaleSum !== null ? `${formatCountDisplay(generalSaleSum)}세대` : '미확인'}</strong>
            </div>
          ) : (
            <label className="cv-spatial-summary-input">
              <span>일반분양 세대수</span>
              <input type="text" inputMode="numeric" aria-label="일반분양 세대수"
                className="cv-spatial-cell-input cv-spatial-cell-num"
                value={aggregateGeneralSale || (productsMode === 'empty' ? '0' : '')}
                disabled={locked} placeholder="미확인"
                onChange={e => onGeneralSaleChange(e.target.value)} />
            </label>
          )}
          <label className="cv-spatial-summary-input">
            <span>조합원 세대수{memberReference && <> · {memberReference}</>}</span>
            <input
              type="text"
              inputMode="numeric"
              aria-label="조합원 세대수"
              className="cv-spatial-cell-input cv-spatial-cell-num"
              value={member}
              disabled={locked}
              placeholder="미확인"
              onChange={e => onMemberChange(e.target.value)}
            />
          </label>
          <label className="cv-spatial-summary-input">
            <span>임대 세대수</span>
            <input
              type="text"
              inputMode="numeric"
              aria-label="임대 세대수"
              className="cv-spatial-cell-input cv-spatial-cell-num"
              value={rental}
              disabled={locked}
              placeholder="미확인"
              onChange={e => onRentalChange(e.target.value)}
            />
          </label>

        </div>
      </div>
    </section>
  );
}
