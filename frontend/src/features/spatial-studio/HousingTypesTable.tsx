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
  aggregateGeneralSale,
  observedTotalUnits,
  member,
  rental,
  locked,
  open,
  onToggleOpen,
  onProductsChange,
  onGeneralSaleChange,
  onConfirmZeroGeneralSale,
  onMemberChange,
  onRentalChange,
}: {
  id: string;
  products: ProductDraft[];
  productsMode?: ProductsMode;
  baseProducts: ProductDraft[];
  rawProducts: RawProductObservation[];
  aggregateGeneralSale: string;
  observedTotalUnits: number | null;
  member: string;
  rental: string;
  locked: boolean;
  open: boolean;
  onToggleOpen: (open: boolean) => void;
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
    if (!open) onToggleOpen(true);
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
  const displayedTotal = derivedTotal ?? (!hasProducts && member === '' && rental === '' ? observedTotalUnits : null);
  const totalBadge = derivedTotal !== null ? '자동 산정' : observedTotalUnits !== null && displayedTotal === observedTotalUnits ? '공식 문서 기록' : '미확인';

  // Duplicate / empty name validation
  const seenNames = new Map<string, number>();
  for (const row of products) {
    const trimmed = row.id.trim();
    if (trimmed) seenNames.set(trimmed, (seenNames.get(trimmed) ?? 0) + 1);
  }

  return (
    <section id={id} className="cv-surface cv-spatial-card cv-spatial-housing" aria-labelledby={`${id}-heading`}>
      <div className="cv-spatial-section-head">
        <button
          type="button"
          className="cv-spatial-collapse-trigger"
          aria-expanded={open}
          aria-controls={`${id}-body`}
          onClick={() => onToggleOpen(!open)}
        >
          <span className="cv-spatial-chevron" aria-hidden="true">{open ? '⌄' : '›'}</span>
          <span>
            <h2 id={`${id}-heading`} className="cv-h2">주택형·세대 구성</h2>
            <span className="cv-tech">일반분양 물량과 공급면적을 함께 편집합니다.</span>
          </span>
        </button>
        <div className="cv-spatial-housing-tools">
          {open && hasProducts && (
            <button
              type="button"
              className="cv-link-button"
              aria-expanded={expandedCols}
              onClick={() => setExpandedCols(v => !v)}
            >
              {expandedCols ? '기본 열만 보기' : '공용·공급·계약면적 펼치기'}
            </button>
          )}
          <button type="button" className="cv-link-button" disabled={locked} onClick={addRow}>
            + 주택형 추가
          </button>
        </div>
      </div>

      <div id={`${id}-body`} hidden={!open} className="cv-stack">
        {hasProducts ? (
          <div className="cv-spatial-table-wrap">
            <table className="cv-table cv-spatial-housing-table">
              <thead>
                <tr>
                  <th scope="col">주택형</th>
                  <th scope="col">일반분양 세대수</th>
                  <th scope="col">전용면적 ㎡</th>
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
        ) : (
          <div className="cv-spatial-empty-products">
            <p className="cv-tech">
              등록된 주택형 구성이 없습니다. 주택형이 확인되지 않은 경우 아래 배정 세대수만 입력하거나 ‘+ 주택형 추가’로 구성표를 작성할 수 있습니다.
            </p>
            <div className="cv-spatial-empty-controls">
              <label className="cv-spatial-inline-field">
                <span>일반분양 세대수 (합계 가정)</span>
                <span className="cv-input">
                  <input
                    type="text"
                    inputMode="numeric"
                    value={aggregateGeneralSale}
                    disabled={locked}
                    placeholder="미확인"
                    onChange={e => onGeneralSaleChange(e.target.value)}
                  />
                  <span aria-hidden="true">세대</span>
                </span>
              </label>
              {onConfirmZeroGeneralSale && productsMode !== 'empty' && (
                <button
                  type="button"
                  className="cv-link-button"
                  disabled={locked}
                  onClick={onConfirmZeroGeneralSale}
                >
                  일반분양 없음 (0세대)
                </button>
              )}
              {productsMode === 'empty' && (
                <span className="cv-tech">주택형 없음 · 일반분양 0세대 확정</span>
              )}
            </div>
          </div>
        )}

        <div className="cv-spatial-housing-summary">
          <div className="cv-spatial-summary-item">
            <span className="cv-tech">일반분양 합계</span>
            <strong className="cv-num">{generalSaleSum !== null ? `${formatCountDisplay(generalSaleSum)}세대` : '미확인'}</strong>
          </div>
          <label className="cv-spatial-summary-input">
            <span>조합원 배정</span>
            <input
              type="text"
              inputMode="numeric"
              aria-label="조합원 배정"
              className="cv-spatial-cell-input cv-spatial-cell-num"
              value={member}
              disabled={locked}
              placeholder="미확인"
              onChange={e => onMemberChange(e.target.value)}
            />
          </label>
          <label className="cv-spatial-summary-input">
            <span>임대 배정</span>
            <input
              type="text"
              inputMode="numeric"
              aria-label="임대 배정"
              className="cv-spatial-cell-input cv-spatial-cell-num"
              value={rental}
              disabled={locked}
              placeholder="미확인"
              onChange={e => onRentalChange(e.target.value)}
            />
          </label>
          <div className="cv-spatial-summary-total">
            <span className="cv-tech">전체 세대수 · {totalBadge}</span>
            <strong className="cv-num">{displayedTotal !== null ? `${formatCountDisplay(displayedTotal)}세대` : '미확인'}</strong>
          </div>
        </div>
      </div>
    </section>
  );
}
