import { useEffect, useRef, useState } from 'react';
import { RISK_REASON_LABELS } from './risk-contract';
import type { FinishedRiskGrid, GridMetricKey, RiskGridCell, ShortfallStatus } from './risk-contract';

export type MetricKind = 'margin' | 'deficit' | 'neutral';
export interface MetricMeta { key: GridMetricKey; label: string; shortLabel: string; kind: MetricKind }

export function gridMetricCatalog(coverage: 'partial' | 'declared_complete'): MetricMeta[] {
  const margin = coverage === 'partial' ? '부분 수지' : '사업수지';
  return [
    { key: 'scoped_margin_before_finance', label: `${margin} (금융 전)`, shortLabel: '금융 전 수지', kind: 'margin' },
    { key: 'scoped_margin_after_finance', label: `${margin} (금융 후)`, shortLabel: '금융 후 수지', kind: 'margin' },
    { key: 'maximum_cash_deficit', label: '최대 자금 부족액', shortLabel: '최대 부족액', kind: 'deficit' },
    { key: 'revenue', label: '일반분양 수입', shortLabel: '분양 수입', kind: 'neutral' },
    { key: 'cost_before_finance', label: '직접 공사비', shortLabel: '직접 공사비', kind: 'neutral' },
  ];
}

export function formatPctLabel(pct: string | number): string {
  const num = Number(pct);
  return !Number.isFinite(num) || num === 0 ? '0%' : `${num > 0 ? '+' : ''}${num}%`;
}

export function formatCompactKrw(value: number | null): string {
  if (value === null || !Number.isFinite(value)) return '미산정';
  const sign = value < 0 ? '-' : '';
  const abs = Math.abs(value);
  if (abs >= 1e8) return `${sign}${(abs / 1e8).toLocaleString('ko-KR', { maximumFractionDigits: abs >= 1e10 ? 0 : 1 })}억`;
  if (abs >= 1e4) return `${sign}${(abs / 1e4).toLocaleString('ko-KR', { maximumFractionDigits: abs >= 1e6 ? 0 : 1 })}만`;
  return `${sign}${abs.toLocaleString('ko-KR')}원`;
}

export function formatExactKrw(value: number | null): string {
  return value === null || !Number.isFinite(value) ? '미산정' : `${value.toLocaleString('ko-KR')}원`;
}

export function formatDeltaKrw(delta: number | null): string {
  if (delta === null || !Number.isFinite(delta)) return '비교 불가';
  if (delta === 0) return '기준 동일 (0원)';
  const sign = delta > 0 ? '+' : '';
  return `${sign}${formatCompactKrw(delta)} (${sign}${delta.toLocaleString('ko-KR')}원)`;
}

export function formatConstructionValue(value: number | string | null, unit: 'KRW/m2' | 'KRW'): string {
  if (value === null) return '미입력';
  const num = Number(value);
  if (!Number.isFinite(num)) return `${value} ${unit === 'KRW' ? '원' : '원/㎡'}`;
  if (unit === 'KRW') return `${formatCompactKrw(num)} (총액)`;
  return num >= 10_000
    ? `${(num / 10_000).toLocaleString('ko-KR', { maximumFractionDigits: 1 })}만원/㎡`
    : `${num.toLocaleString('ko-KR', { maximumFractionDigits: 6 })}원/㎡`;
}

export function cellMetricValue(cell: RiskGridCell | null | undefined, metric: GridMetricKey): number | null {
  if (!cell || cell.state !== 'calculated') return null;
  const item = cell.metrics[metric];
  return item && item.reason === null && typeof item.alternative === 'number' ? item.alternative : null;
}

function cellMetricDelta(cell: RiskGridCell | null | undefined, metric: GridMetricKey): number | null {
  if (!cell || cell.state !== 'calculated') return null;
  const item = cell.metrics[metric];
  return item && item.reason === null && typeof item.delta === 'number' ? item.delta : null;
}

export function supportedGridMetrics(grid: FinishedRiskGrid): MetricMeta[] {
  return gridMetricCatalog(grid.baseline.run.comparison_basis.coverage)
    .filter(meta => grid.cells.some(cell => cellMetricValue(cell, meta.key) !== null));
}

function mixRgb(a: readonly [number, number, number], b: readonly [number, number, number], t: number): string {
  const c = Math.max(0, Math.min(1, t));
  return `rgb(${Math.round(a[0] + (b[0] - a[0]) * c)}, ${Math.round(a[1] + (b[1] - a[1]) * c)}, ${Math.round(a[2] + (b[2] - a[2]) * c)})`;
}

export interface CellTone { background: string; color: string; tone: 'positive' | 'negative' | 'neutral' | 'unavailable' }

export function computeCellTone(
  value: number | null,
  kind: MetricKind,
  bounds: { min: number; max: number; maxAbs: number },
): CellTone {
  if (value === null) return { background: '#ecebe7', color: '#6b6760', tone: 'unavailable' };
  if (kind === 'margin') {
    if (value === 0) return { background: '#f5f4f0', color: '#26251e', tone: 'neutral' };
    const strength = Math.pow(Math.min(1, bounds.maxAbs > 0 ? Math.abs(value) / bounds.maxAbs : 0), 0.75);
    return value > 0
      ? { background: mixRgb([234, 244, 239], [156, 206, 187], strength), color: '#163a2d', tone: 'positive' }
      : { background: mixRgb([250, 236, 234], [224, 158, 150], strength), color: '#4f1b16', tone: 'negative' };
  }
  if (kind === 'deficit') {
    if (value <= 0) return { background: '#edf4f1', color: '#1f4537', tone: 'positive' };
    const strength = Math.pow(Math.min(1, bounds.max > 0 ? value / bounds.max : 0), 0.75);
    return { background: mixRgb([249, 237, 234], [222, 154, 145], strength), color: '#4f1b16', tone: 'negative' };
  }
  const span = bounds.max - bounds.min;
  return {
    background: mixRgb([245, 244, 240], [214, 220, 227], span > 0 ? (value - bounds.min) / span : 0.5),
    color: '#26251e',
    tone: 'neutral',
  };
}

export interface BreakEvenEdgeMap { edges: Record<string, { right: boolean; bottom: boolean }>; count: number }

export function detectBreakEvenEdges(
  rows: readonly string[],
  cols: readonly string[],
  cellLookup: Map<string, RiskGridCell>,
  metric: GridMetricKey,
  kind: MetricKind,
): BreakEvenEdgeMap {
  const edges: Record<string, { right: boolean; bottom: boolean }> = {};
  if (kind !== 'margin') return { edges, count: 0 };
  let count = 0;
  for (let r = 0; r < rows.length; r += 1) {
    for (let c = 0; c < cols.length; c += 1) {
      const key = `${rows[r]}:${cols[c]}`;
      const val = cellMetricValue(cellLookup.get(key), metric);
      if (val === null) continue;
      const rightVal = c + 1 < cols.length ? cellMetricValue(cellLookup.get(`${rows[r]}:${cols[c + 1]}`), metric) : null;
      const bottomVal = r + 1 < rows.length ? cellMetricValue(cellLookup.get(`${rows[r + 1]}:${cols[c]}`), metric) : null;
      const right = rightVal !== null && (val >= 0) !== (rightVal >= 0);
      const bottom = bottomVal !== null && (val >= 0) !== (bottomVal >= 0);
      if (right) count += 1;
      if (bottom) count += 1;
      if (right || bottom) edges[key] = { right, bottom };
    }
  }
  return { edges, count };
}

const LEGEND_BY_KIND: Record<MetricKind, { low: string; high: string; barClass: string }> = {
  margin: { low: '불리함 (적자)', high: '유리함 (흑자)', barClass: 'is-diverging' },
  deficit: { low: '부족 없음', high: '자금 부족 확대', barClass: 'is-deficit' },
  neutral: { low: '낮음', high: '높음 (수익성 판정 아님)', barClass: 'is-neutral' },
};

const shortfallLabel = (month: string | null, status?: ShortfallStatus) =>
  status === 'not_calculated' ? '미산정' : (month ?? '부족 없음');

export function Heatmap({
  grid,
  salePcts,
  costPcts,
  metric,
  onMetricChange,
  stale = false,
  calculating = false,
}: {
  grid: FinishedRiskGrid | null;
  salePcts: readonly string[];
  costPcts: readonly string[];
  metric: GridMetricKey;
  onMetricChange: (metric: GridMetricKey) => void;
  stale?: boolean;
  calculating?: boolean;
}) {
  const coverage = grid?.baseline.run.comparison_basis.coverage ?? 'partial';
  const availableMetrics = grid ? supportedGridMetrics(grid) : [];
  const activeMeta = availableMetrics.find(item => item.key === metric) ?? availableMetrics[0] ?? gridMetricCatalog(coverage)[0];
  const activeMetric = activeMeta.key;

  const cellLookup = new Map<string, RiskGridCell>(
    grid ? grid.cells.map(cell => [`${cell.sale_price_pct}:${cell.construction_cost_pct}`, cell]) : [],
  );
  const displayRows = grid ? grid.sale_price_pcts : salePcts;
  const displayCols = grid ? grid.construction_cost_pcts : costPcts;

  const [selectedKey, setSelectedKey] = useState<string>('0:0');
  const buttonRefs = useRef<Map<string, HTMLButtonElement>>(new Map());

  useEffect(() => {
    if (!grid || cellLookup.has(selectedKey)) return;
    setSelectedKey(cellLookup.has('0:0') ? '0:0' : `${grid.sale_price_pcts[0]}:${grid.construction_cost_pcts[0]}`);
  }, [grid?.operation_id]);

  const numericValues = grid
    ? grid.cells.map(cell => cellMetricValue(cell, activeMetric)).filter((v): v is number => v !== null)
    : [];
  const bounds = {
    min: numericValues.length ? Math.min(...numericValues) : 0,
    max: numericValues.length ? Math.max(...numericValues) : 0,
    maxAbs: numericValues.length ? Math.max(...numericValues.map(Math.abs)) : 0,
  };
  const breakEven = grid
    ? detectBreakEvenEdges(displayRows, displayCols, cellLookup, activeMetric, activeMeta.kind)
    : { edges: {}, count: 0 };
  const activeCell = grid ? (cellLookup.get(selectedKey) ?? null) : null;
  const legend = LEGEND_BY_KIND[activeMeta.kind];

  function handleKeyDown(event: React.KeyboardEvent, r: number, c: number) {
    const moves: Record<string, [number, number]> = {
      ArrowUp: [r - 1, c], ArrowDown: [r + 1, c], ArrowLeft: [r, c - 1], ArrowRight: [r, c + 1],
      Home: [r, 0], End: [r, displayCols.length - 1],
    };
    const next = moves[event.key];
    if (!next) return;
    event.preventDefault();
    const key = `${displayRows[Math.max(0, Math.min(displayRows.length - 1, next[0]))]}:${displayCols[Math.max(0, Math.min(displayCols.length - 1, next[1]))]}`;
    setSelectedKey(key);
    buttonRefs.current.get(key)?.focus();
  }

  return (
    <div className={`risk-heatmap-section${stale ? ' is-stale' : ''}`}>
      <div className="risk-heatmap-header">
        <div>
          <h4 className="risk-section-title">
            {grid ? activeMeta.label : '사업수지 민감도'}
            {grid && coverage === 'partial' && activeMeta.kind === 'margin' && (
              <span className="risk-scope-tag">부분 비용 범위</span>
            )}
          </h4>
          {grid && coverage === 'partial' && activeMeta.kind === 'margin' && (
            <p className="risk-subtle-note">입력된 비용 범위 기준의 부분 수지이며 전체 사업이익과 별도입니다.</p>
          )}
        </div>
        {availableMetrics.length > 0 && (
          <div className="risk-metric-tabs" role="tablist" aria-label="표시 지표 선택">
            {availableMetrics.map(item => (
              <button
                key={item.key}
                type="button"
                role="tab"
                aria-selected={activeMetric === item.key}
                className={activeMetric === item.key ? 'is-active' : undefined}
                onClick={() => onMetricChange(item.key)}
              >
                {item.shortLabel}
              </button>
            ))}
          </div>
        )}
      </div>

      {stale && (
        <p className="cv-note-sand risk-stale-banner" role="status">
          기준 조건이 변경되어 이전 히트맵 결과를 최신 결과로 사용할 수 없습니다. 재산정 후 분석을 다시 실행하세요.
        </p>
      )}

      <div className="risk-heatmap-frame" aria-busy={calculating}>
        <div className="risk-axis-top-label">공사비 변화 →</div>
        <div className="risk-heatmap-body">
          <div className="risk-axis-left-label" aria-hidden="true">분양가<br />변화</div>
          <div className="risk-grid-scroll">
            <table
              className="risk-heatmap-table"
              role="grid"
              aria-label={`분양가 변화와 공사비 변화에 따른 ${activeMeta.label} 민감도 히트맵`}
            >
              <thead>
                <tr>
                  <th scope="col" className="risk-corner-cell">분양가 \ 공사비</th>
                  {displayCols.map(costPct => (
                    <th key={costPct} scope="col" className={costPct === '0' ? 'is-zero-axis' : undefined}>
                      {formatPctLabel(costPct)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {displayRows.map((salePct, r) => (
                  <tr key={salePct}>
                    <th scope="row" className={salePct === '0' ? 'is-zero-axis' : undefined}>
                      {formatPctLabel(salePct)}
                    </th>
                    {displayCols.map((costPct, c) => {
                      const key = `${salePct}:${costPct}`;
                      const cell = grid ? (cellLookup.get(key) ?? null) : null;
                      const isBase = salePct === '0' && costPct === '0';
                      const value = cellMetricValue(cell, activeMetric);
                      const delta = cellMetricDelta(cell, activeMetric);
                      const tone = grid
                        ? computeCellTone(value, activeMeta.kind, bounds)
                        : { background: '#f5f4f0', color: '#7a756c', tone: 'unavailable' as const };
                      const edge = breakEven.edges[key];
                      const isSelected = !!grid && selectedKey === key;
                      const saleLabel = formatPctLabel(salePct);
                      const costLabel = formatPctLabel(costPct);
                      const tooltip = cell
                        ? [
                            `분양가 ${saleLabel} · 공사비 ${costLabel}`,
                            `적용 공사비: ${formatConstructionValue(cell.applied_construction_value, cell.applied_construction_unit)}`,
                            cell.state === 'calculated'
                              ? `${activeMeta.label}: ${formatExactKrw(value)}${delta !== null ? ` (기준 대비 ${formatDeltaKrw(delta)})` : ''}`
                              : (RISK_REASON_LABELS[cell.reason] ?? '계산 불가'),
                          ].join('\n')
                        : `분양가 ${saleLabel} · 공사비 ${costLabel} (분석 실행 전)`;

                      return (
                        <td
                          key={costPct}
                          className={['risk-heatmap-td', edge?.right ? 'has-be-right' : '', edge?.bottom ? 'has-be-bottom' : ''].filter(Boolean).join(' ')}
                        >
                          <button
                            ref={node => { if (node) buttonRefs.current.set(key, node); else buttonRefs.current.delete(key); }}
                            type="button"
                            className={['risk-cell-btn', isBase ? 'is-baseline' : '', isSelected ? 'is-selected' : '', cell && cell.state !== 'calculated' ? 'is-failed' : ''].filter(Boolean).join(' ')}
                            style={{ backgroundColor: tone.background, color: tone.color }}
                            disabled={!grid}
                            tabIndex={grid ? (isSelected ? 0 : -1) : -1}
                            aria-pressed={isSelected}
                            aria-label={`분양가 ${saleLabel}, 공사비 ${costLabel}${isBase ? ', 기준 조건' : ''}, ${cell ? (cell.state === 'calculated' ? `${activeMeta.label} ${formatExactKrw(value)}` : `${activeMeta.label} 계산 불가`) : '분석 실행 전'}`}
                            title={tooltip}
                            onClick={() => { if (grid) setSelectedKey(key); }}
                            onKeyDown={event => handleKeyDown(event, r, c)}
                          >
                            {isBase && <span className="risk-cell-base-tag">기준</span>}
                            <span className="risk-cell-value">
                              {!grid ? (isBase ? '0%' : '—') : cell?.state === 'calculated' ? formatCompactKrw(value) : cell?.state === 'error' ? '실패' : '미산정'}
                            </span>
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="risk-legend-row">
          <div className="risk-legend" aria-label="색상 범례">
            <span>{legend.low}</span>
            <span className={`risk-legend-bar ${legend.barClass}`} aria-hidden="true" />
            <span>{legend.high}</span>
          </div>
          {grid && activeMeta.kind === 'margin' && breakEven.count > 0 && (
            <span className="risk-be-caption">점선 경계: 인접 산정 조합 간 흑자·적자 전환 구간 (정확한 손익분기점 미산정)</span>
          )}
        </div>
      </div>

      {activeCell && grid && (
        <section className="risk-detail-panel" aria-label="선택 조건 상세">
          <div className="risk-detail-head">
            <h5>
              선택 조건 상세 · 분양가 {formatPctLabel(activeCell.sale_price_pct)} / 공사비 {formatPctLabel(activeCell.construction_cost_pct)}
              {activeCell.is_baseline && <span className="risk-scope-tag">기준 조건</span>}
            </h5>
            <span className="risk-detail-meta">
              적용 공사비 {formatConstructionValue(activeCell.applied_construction_value, activeCell.applied_construction_unit)}
              {' · '}대상 분양가 행 {grid.axes.sale_price.eligible_rows}/{grid.axes.sale_price.total_rows}건
              ({grid.axes.sale_price.eligible_units.toLocaleString('ko-KR')}세대)
            </span>
          </div>

          {activeCell.state !== 'calculated' ? (
            <p className="bad" role="status">{RISK_REASON_LABELS[activeCell.reason] ?? '이 조건을 계산할 수 없습니다.'}</p>
          ) : (
            <dl className="risk-detail-grid">
              {([
                ['일반분양 수입', activeCell.metrics.revenue],
                ['직접 공사비', activeCell.metrics.cost_before_finance],
                [coverage === 'partial' ? '금융 전 부분 수지' : '금융 전 사업수지', activeCell.metrics.scoped_margin_before_finance],
                [coverage === 'partial' ? '금융 후 부분 수지' : '금융 후 사업수지', activeCell.metrics.scoped_margin_after_finance],
                ['금융비용', activeCell.metrics.finance_cost],
                ['최대 자금 부족액', activeCell.metrics.maximum_cash_deficit],
              ] as const)
                .filter(([, item]) => item && item.reason === null && typeof item.alternative === 'number')
                .map(([label, item]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>
                      <strong>{formatExactKrw(item!.alternative)}</strong>
                      <small>{formatDeltaKrw(item!.delta)}</small>
                    </dd>
                  </div>
                ))}
              {activeCell.metrics.first_shortfall_status?.alternative !== 'not_calculated' && (
                <div>
                  <dt>최초 자금 부족 월</dt>
                  <dd>
                    <strong>{shortfallLabel(activeCell.metrics.first_shortfall_month.alternative, activeCell.metrics.first_shortfall_status?.alternative)}</strong>
                    <small>기준 {shortfallLabel(activeCell.metrics.first_shortfall_month.baseline, activeCell.metrics.first_shortfall_status?.baseline)}</small>
                  </dd>
                </div>
              )}
            </dl>
          )}

          <p className="risk-subtle-note">
            선택한 조건은 참고용 시뮬레이션이며 현재 개발안에 자동 적용되지 않습니다.
            {grid.axes.sale_price.unavailable_rows > 0 &&
              ` 분양가 또는 세대수가 미확정인 가격 행 ${grid.axes.sale_price.unavailable_rows}건은 비례 변동에서 제외되었습니다.`}
            {activeCell.state === 'calculated' && activeCell.metrics.maximum_cash_deficit.reason !== null &&
              ' 자금 일정 또는 금융 조건이 미입력되어 금융 후 수지와 최대 자금 부족액은 산정 범위에서 제외되었습니다.'}
          </p>
        </section>
      )}
    </div>
  );
}
