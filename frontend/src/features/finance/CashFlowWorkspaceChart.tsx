import { useState } from 'react';
import { displayEok, exactWon } from './money-format';
import {
  formatMonthAxisLabel,
  monthBandGeometry,
  selectAxisLabelIndices,
  type AllocationPreviewPoint,
  type CashFlowWorkspaceModel,
  type MonetaryCashFlowPoint,
} from './cashflow-workspace-model';

const W = 920;
const L = 74;
const R = 22;

function niceTicks(min: number, max: number, targetCount = 4): number[] {
  const span = max - min || 1;
  const raw = span / targetCount;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(v => v * power).find(v => v >= raw) ?? raw;
  const lo = Math.floor(min / step) * step;
  const hi = Math.ceil(max / step) * step;
  const count = Math.min(10, Math.round((hi - lo) / step) + 1);
  return Array.from({ length: count }, (_, i) => Number((lo + i * step).toFixed(8)));
}

function formatPct(value: number | null): string {
  if (value === null) return '미확인';
  return `${Number(value.toFixed(2)).toLocaleString('ko-KR')}%`;
}

function stateBadge(model: CashFlowWorkspaceModel): { label: string; tone: 'ready' | 'partial' | 'stale' | 'muted' } {
  if (model.isStale) return { label: '재산정 필요', tone: 'stale' };
  if (model.readiness.failed) return { label: '산정 실패', tone: 'stale' };
  switch (model.state) {
    case 'calculated_monetary':
      return { label: '산정 완료', tone: 'ready' };
    case 'partial_monetary':
      return { label: '부분 산정 · 금융 전', tone: 'partial' };
    case 'allocation_preview':
      return { label: '배분 비중 미리보기', tone: 'muted' };
    case 'schedule_only':
    case 'no_horizon':
      return { label: '산정 전', tone: 'muted' };
  }
}

export function CashFlowWorkspaceChart({
  model,
  selectedMonth = null,
  onSelectMonth,
  missingLabels = [],
  onScheduleEdit,
}: {
  model: CashFlowWorkspaceModel;
  selectedMonth?: string | null;
  onSelectMonth?: (month: string | null) => void;
  missingLabels?: readonly string[];
  onScheduleEdit?: () => void;
}) {
  const [hoveredMonth, setHoveredMonth] = useState<string | null>(null);
  const badge = stateBadge(model);
  const months = model.months;
  const count = months.length;
  const activeMonth = hoveredMonth ?? (selectedMonth && months.includes(selectedMonth) ? selectedMonth : null);
  const activeIdx = activeMonth ? months.indexOf(activeMonth) : -1;
  const selectedIdx = selectedMonth ? months.indexOf(selectedMonth) : -1;

  const isMonetary = model.state === 'calculated_monetary' || model.state === 'partial_monetary';
  const isAllocation = model.state === 'allocation_preview';
  const hasFinancingBars = isMonetary && model.monetarySeries.some(p => p.hasFinancingCost);
  const hasDeficit = isMonetary && model.monetarySeries.some(p => p.cashDeficit > 0);

  // Schedule timeline band geometry (compact, directly above chart, same L..W-R coordinate system)
  const hasConstruction = !!model.schedule.constructionDuration;
  const hasSale = !!model.schedule.saleStart;
  const timelineTop = 10;
  const projectBarY = timelineTop + 4;
  const constructionBarY = projectBarY + 20;
  const timelineBottom = timelineTop + (hasConstruction ? 46 : 26) + (hasSale ? 12 : 0);

  // Chart area geometry
  const chartTop = timelineBottom + 18;
  const chartHeight = isMonetary ? 236 : isAllocation ? 190 : 0;
  const axisBottomPad = 28;
  const chartBottom = chartTop + chartHeight;
  const totalHeight = (isMonetary || isAllocation) ? chartBottom + axisBottomPad : timelineBottom + axisBottomPad + 6;

  // Monetary Y scale: accommodates receipts (+), -(construction + financing), and cumulative balance
  let yGrid: number[] = [];
  let yLo = 0;
  let yHi = 1;
  if (isMonetary && model.monetarySeries.length > 0) {
    const posMax = Math.max(
      0,
      ...model.monetarySeries.map(p => Math.max(p.receipts, p.cumulativeBalance)),
    );
    const negMin = Math.min(
      0,
      ...model.monetarySeries.map(p => Math.min(-(p.constructionPayments + p.financingOutflow), p.cumulativeBalance)),
    );
    const hiBound = posMax === 0 && negMin === 0 ? 1e8 : Math.max(posMax, 0);
    const loBound = Math.min(negMin, 0);
    yGrid = niceTicks(loBound, hiBound, 4);
    yLo = yGrid[0];
    yHi = yGrid[yGrid.length - 1];
  } else if (isAllocation && model.allocationSeries.length > 0) {
    const posMax = Math.max(0, ...model.allocationSeries.map(p => p.receiptPct ?? 0));
    const negMax = Math.max(0, ...model.allocationSeries.map(p => p.paymentPct ?? 0));
    const hiBound = posMax === 0 && negMax === 0 ? 10 : Math.max(posMax, 1);
    const loBound = negMax > 0 ? -negMax : 0;
    yGrid = niceTicks(loBound, hiBound, 4);
    yLo = yGrid[0];
    yHi = yGrid[yGrid.length - 1];
  }

  const yPos = (value: number) => chartTop + ((yHi - value) / (yHi - yLo || 1)) * chartHeight;
  const zeroY = yPos(0);

  const labelIndices = new Set(selectAxisLabelIndices(count, count > 48 ? 7 : 9));
  const compactMonthLabel = count > 18;

  const activeMonetary: MonetaryCashFlowPoint | null =
    isMonetary && activeIdx >= 0 ? model.monetarySeries[activeIdx] ?? null : null;
  const activeAllocation: AllocationPreviewPoint | null =
    isAllocation && activeIdx >= 0 ? model.allocationSeries[activeIdx] ?? null : null;

  const handleSelect = (ym: string) => {
    if (!onSelectMonth) return;
    onSelectMonth(selectedMonth === ym ? null : ym);
  };

  return (
    <div className="pf-cf-workspace">
      {model.summaryMetrics.length > 0 && (
        <section className="pf-cf-summary-grid" aria-label="자금수지 핵심 요약">
          {model.summaryMetrics.map(item => (
            <article key={item.key} className={`pf-cf-summary-card${item.isDeficit ? ' is-deficit' : ''}`}>
              <small>{item.label}</small>
              <strong title={item.value !== null ? exactWon(item.value) : undefined}>
                {item.value === null ? '—' : `${displayEok(item.value)}억원`}
              </strong>
              <span>{item.sublabel}</span>
            </article>
          ))}
        </section>
      )}

      <figure className="cv-surface pf-cf-panel" aria-label="사업 일정 및 자금수지">
        <div className="pf-cf-panel-head">
          <div className="pf-cf-panel-title">
            <figcaption className="cv-h2">사업 일정 및 자금수지</figcaption>
            <span className={`pf-cf-badge is-${badge.tone}`}>{badge.label}</span>
          </div>
          <span className="pf-chart-unit">
            {isMonetary ? '단위: 억원' : isAllocation ? '단위: 배분 비중 (%)' : count > 0 ? `사업기간 ${count}개월` : ''}
          </span>
        </div>

        {model.isStale && model.staleReason && (
          <div className="pf-cf-stale-banner" role="status">
            <strong>재산정 필요</strong>
            <span>{model.staleReason}</span>
          </div>
        )}

        {model.state === 'no_horizon' ? (
          <div className="pf-cf-empty">
            <div className="pf-cf-empty-head">
              <strong>{model.readiness.failed ? '산정 실패' : '산정 전'}</strong>
              <p className="muted">
                {model.readiness.failed
                  ? '입력 조건을 확인한 뒤 다시 산정하세요.'
                  : '왼쪽에서 사업기간을 입력하면 일정 타임라인과 월별 배분 미리보기가 표시됩니다.'}
              </p>
            </div>
            <div className="pf-cf-readiness-list">
              <div>
                <span>사업기간 · 수납·지급 조건</span>
                <small className="muted">{!model.readiness.contextSupported ? '확인 필요' : model.readiness.scheduleReady ? '입력 완료' : '입력 필요'}</small>
              </div>
              <div>
                <span>기초 현금 · 월별 금융비용</span>
                <small className="muted">{!model.readiness.contextSupported ? '확인 필요' : model.readiness.financeReady ? '입력 완료' : '입력 필요'}</small>
              </div>
            </div>
            {missingLabels.length > 0 && (
              <details className="pf-cf-missing-details">
                <summary>추가 확인 사항 ({missingLabels.length})</summary>
                <ul>{missingLabels.map(item => <li key={item}>{item}</li>)}</ul>
              </details>
            )}
            {onScheduleEdit && (
              <div className="pf-cf-empty-actions">
                <button type="button" className="pf-inline-action" onClick={onScheduleEdit}>일정 입력 →</button>
              </div>
            )}
          </div>
        ) : (
          <>
            <svg
              viewBox={`0 0 ${W} ${totalHeight}`}
              className="pf-cf-svg"
              role="group"
              aria-label={`사업 일정 및 자금수지 (${months[0]} ~ ${months[count - 1]}, ${count}개월)`}
              onMouseLeave={() => setHoveredMonth(null)}
            >
              {/* 1. Compact Schedule Timeline sharing the exact horizontal coordinate system */}
              <g className="pf-cf-timeline" data-schedule-timeline="true">
                {model.schedule.projectDuration && (() => {
                  const startGeo = monthBandGeometry(model.schedule.projectDuration.startIdx, count, L, R, W);
                  const endGeo = monthBandGeometry(model.schedule.projectDuration.endIdx, count, L, R, W);
                  const width = Math.max(4, endGeo.x1 - startGeo.x0);
                  return (
                    <g data-timeline-bar="project">
                      <text x={L - 10} y={projectBarY + 10} textAnchor="end" className="pf-cf-tl-label">사업기간</text>
                      <rect x={startGeo.x0} y={projectBarY} width={width} height={12} rx={3} fill="#e6e1d8" stroke="#c7bfb2" strokeWidth={1} />
                      <text x={startGeo.x0 + 6} y={projectBarY + 9.5} className="pf-cf-tl-bar-text">
                        {model.schedule.projectDuration.start} ~ {model.schedule.projectDuration.end} ({model.schedule.projectDuration.monthsCount}개월)
                      </text>
                    </g>
                  );
                })()}

                {model.schedule.constructionDuration && (() => {
                  const c = model.schedule.constructionDuration;
                  const startGeo = monthBandGeometry(c.startIdx, count, L, R, W);
                  const endGeo = monthBandGeometry(c.endIdx, count, L, R, W);
                  const width = Math.max(4, endGeo.x1 - startGeo.x0);
                  return (
                    <g data-timeline-bar="construction">
                      <text x={L - 10} y={constructionBarY + 10} textAnchor="end" className="pf-cf-tl-label">공사기간</text>
                      <rect x={startGeo.x0} y={constructionBarY} width={width} height={12} rx={3} fill="#c8b5a6" stroke="#a68d7b" strokeWidth={1} />
                      {width >= 96 && (
                        <text x={startGeo.x0 + 6} y={constructionBarY + 9.5} className="pf-cf-tl-bar-text">
                          {c.start} ~ {c.end} ({c.monthsCount}개월)
                        </text>
                      )}
                      <title>{`공사기간 ${c.start} ~ ${c.end} (${c.monthsCount}개월)`}</title>
                    </g>
                  );
                })()}

                {model.schedule.saleStart && (() => {
                  const s = model.schedule.saleStart;
                  const geo = monthBandGeometry(s.idx, count, L, R, W);
                  const cy = hasConstruction ? constructionBarY + 18 : projectBarY + 18;
                  const anchor = geo.center > W - R - 86 ? 'end' : 'start';
                  const labelX = anchor === 'end' ? geo.center - 8 : geo.center + 8;
                  return (
                    <g data-timeline-milestone="sale_start" data-month={s.month}>
                      <line x1={geo.center} x2={geo.center} y1={projectBarY} y2={(isMonetary || isAllocation) ? chartBottom : timelineBottom} stroke="#4f7a65" strokeWidth={1} strokeDasharray="3 3" opacity={0.65} />
                      <polygon points={`${geo.center},${cy - 4.5} ${geo.center + 4.5},${cy} ${geo.center},${cy + 4.5} ${geo.center - 4.5},${cy}`} fill="#4f7a65" />
                      <text x={labelX} y={cy + 3.5} textAnchor={anchor} className="pf-cf-tl-milestone-text">
                        분양 시작 {s.month}
                      </text>
                    </g>
                  );
                })()}
              </g>

              {/* Divider between timeline and chart */}
              <line x1={L} x2={W - R} y1={timelineBottom + 6} y2={timelineBottom + 6} stroke="#ebe7e0" strokeWidth={1} />

              {/* 2. Monetary diverging bar + cumulative balance line chart */}
              {isMonetary && (
                <g className="pf-cf-monetary-chart" data-chart-mode="monetary">
                  {yLo < 0 && (
                    <rect x={L} y={zeroY} width={W - L - R} height={Math.max(0, chartBottom - zeroY)} fill="#fff6f3" />
                  )}

                  {model.monetarySeries.map((p, i) => {
                    if (p.cashDeficit <= 0) return null;
                    const geo = monthBandGeometry(i, count, L, R, W);
                    return (
                      <rect
                        key={`short:${p.month}`}
                        x={geo.x0}
                        y={chartTop}
                        width={geo.slotWidth}
                        height={chartHeight}
                        fill="#f9e1db"
                        opacity={0.48}
                        data-shortage-month={p.month}
                      />
                    );
                  })}

                  {yGrid.map(v => (
                    <g key={v}>
                      <line
                        x1={L}
                        x2={W - R}
                        y1={yPos(v)}
                        y2={yPos(v)}
                        stroke={v === 0 ? '#514940' : '#e4e1da'}
                        strokeWidth={v === 0 ? 1.8 : 1}
                        data-zero-line={v === 0 ? 'true' : undefined}
                      />
                      <text x={L - 10} y={yPos(v) + 4} textAnchor="end" className="pf-cf-axis-text">
                        {(v / 1e8).toLocaleString('ko-KR', { maximumFractionDigits: 2 })}
                      </text>
                    </g>
                  ))}

                  {model.monetarySeries.map((p, i) => {
                    const geo = monthBandGeometry(i, count, L, R, W);
                    const bx = geo.center - geo.barWidth / 2;
                    const receiptTop = yPos(p.receipts);
                    const receiptH = Math.max(0, zeroY - receiptTop);
                    const paymentBottom = yPos(-p.constructionPayments);
                    const paymentH = Math.max(0, paymentBottom - zeroY);
                    const totalOutBottom = yPos(-(p.constructionPayments + p.financingOutflow));
                    const finH = Math.max(0, totalOutBottom - paymentBottom);
                    return (
                      <g key={`bars:${p.month}`}>
                        {p.receipts > 0 && (
                          <rect
                            x={bx}
                            y={receiptTop}
                            width={geo.barWidth}
                            height={receiptH}
                            rx={1.5}
                            fill="#5c8570"
                            opacity={activeIdx >= 0 && activeIdx !== i ? 0.65 : 0.9}
                            data-bar="receipts"
                            data-month={p.month}
                          />
                        )}
                        {p.constructionPayments > 0 && (
                          <rect
                            x={bx}
                            y={zeroY}
                            width={geo.barWidth}
                            height={paymentH}
                            rx={1.5}
                            fill="#9e7b66"
                            opacity={activeIdx >= 0 && activeIdx !== i ? 0.65 : 0.9}
                            data-bar="payments"
                            data-month={p.month}
                          />
                        )}
                        {p.hasFinancingCost && p.financingOutflow > 0 && (
                          <rect
                            x={bx}
                            y={paymentBottom}
                            width={geo.barWidth}
                            height={finH}
                            rx={1.5}
                            fill="#c96f4b"
                            opacity={activeIdx >= 0 && activeIdx !== i ? 0.65 : 0.95}
                            data-bar="financing"
                            data-month={p.month}
                          />
                        )}
                      </g>
                    );
                  })}

                  {/* Solid cumulative cash balance polyline (straight segments, no smoothing) */}
                  <polyline
                    fill="none"
                    stroke="#543e35"
                    strokeWidth={2.2}
                    strokeLinejoin="round"
                    data-series="cumulative-balance"
                    points={model.monetarySeries
                      .map((p, i) => `${monthBandGeometry(i, count, L, R, W).center},${yPos(p.cumulativeBalance)}`)
                      .join(' ')}
                  />

                  {/* Maximum funding shortfall highlight & compact annotation */}
                  {model.monetarySeries.map((p, i) => {
                    if (!p.isMaxShortfall) return null;
                    const geo = monthBandGeometry(i, count, L, R, W);
                    const py = yPos(p.cumulativeBalance);
                    const alignRight = geo.center > W - R - 130;
                    const labelX = alignRight ? geo.center - 10 : geo.center + 10;
                    const labelY = Math.min(chartBottom - 8, py + 4);
                    return (
                      <g key={`peak:${p.month}`} data-max-shortfall={p.month}>
                        <circle cx={geo.center} cy={py} r={5} fill="#b84a27" stroke="#fff" strokeWidth={1.8} />
                        <text
                          x={labelX}
                          y={labelY}
                          textAnchor={alignRight ? 'end' : 'start'}
                          className="pf-cf-shortfall-label"
                        >
                          최대 부족 {displayEok(p.cashDeficit)}억 ({p.month})
                        </text>
                      </g>
                    );
                  })}
                </g>
              )}

              {/* 3. Pre-calculation Allocation Percentage Preview */}
              {isAllocation && (
                <g className="pf-cf-allocation-chart" data-chart-mode="allocation_preview">
                  {yGrid.map(v => (
                    <g key={v}>
                      <line
                        x1={L}
                        x2={W - R}
                        y1={yPos(v)}
                        y2={yPos(v)}
                        stroke={v === 0 ? '#514940' : '#e4e1da'}
                        strokeWidth={v === 0 ? 1.8 : 1}
                        data-zero-line={v === 0 ? 'true' : undefined}
                      />
                      <text x={L - 10} y={yPos(v) + 4} textAnchor="end" className="pf-cf-axis-text">
                        {`${Math.abs(v).toLocaleString('ko-KR', { maximumFractionDigits: 1 })}%`}
                      </text>
                    </g>
                  ))}

                  {model.allocationSeries.map((p, i) => {
                    const geo = monthBandGeometry(i, count, L, R, W);
                    const bx = geo.center - geo.barWidth / 2;
                    return (
                      <g key={`alloc:${p.month}`}>
                        {p.receiptPct !== null && p.receiptPct > 0 && (
                          <rect
                            x={bx}
                            y={yPos(p.receiptPct)}
                            width={geo.barWidth}
                            height={Math.max(1, zeroY - yPos(p.receiptPct))}
                            rx={1.5}
                            fill="#5c8570"
                            opacity={activeIdx >= 0 && activeIdx !== i ? 0.55 : 0.85}
                            data-bar="receipt-pct"
                            data-month={p.month}
                          />
                        )}
                        {p.paymentPct !== null && p.paymentPct > 0 && (
                          <rect
                            x={bx}
                            y={zeroY}
                            width={geo.barWidth}
                            height={Math.max(1, yPos(-p.paymentPct) - zeroY)}
                            rx={1.5}
                            fill="#9e7b66"
                            opacity={activeIdx >= 0 && activeIdx !== i ? 0.55 : 0.85}
                            data-bar="payment-pct"
                            data-month={p.month}
                          />
                        )}
                      </g>
                    );
                  })}
                </g>
              )}

              {/* Active/Selected vertical guide line across both timeline and chart */}
              {activeIdx >= 0 && (() => {
                const geo = monthBandGeometry(activeIdx, count, L, R, W);
                return (
                  <line
                    x1={geo.center}
                    x2={geo.center}
                    y1={projectBarY}
                    y2={(isMonetary || isAllocation) ? chartBottom : timelineBottom}
                    stroke="#543e35"
                    strokeWidth={1}
                    strokeDasharray="3 3"
                    opacity={0.7}
                  />
                );
              })()}

              {/* Interactive monthly hit targets + shared X-axis month labels */}
              {months.map((m, i) => {
                const geo = monthBandGeometry(i, count, L, R, W);
                const isSelected = i === selectedIdx;
                const isHovered = m === hoveredMonth;
                const showLabel = labelIndices.has(i);
                const labelAnchor = i === 0 ? 'start' : i === count - 1 ? 'end' : 'middle';
                const labelX = i === 0 ? Math.max(L, geo.x0) : i === count - 1 ? Math.min(W - R, geo.x1) : geo.center;
                const labelY = (isMonetary || isAllocation) ? chartBottom + 18 : timelineBottom + 20;
                return (
                  <g
                    key={m}
                    role="button"
                    tabIndex={0}
                    aria-label={`${m} 상세 보기`}
                    aria-pressed={isSelected}
                    data-month-slot={m}
                    onMouseEnter={() => setHoveredMonth(m)}
                    onFocus={() => setHoveredMonth(m)}
                    onClick={() => handleSelect(m)}
                    onKeyDown={e => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        handleSelect(m);
                      }
                    }}
                  >
                    <rect
                      x={geo.x0}
                      y={projectBarY}
                      width={geo.slotWidth}
                      height={Math.max(24, ((isMonetary || isAllocation) ? chartBottom : timelineBottom) - projectBarY)}
                      fill={isSelected ? '#543e3512' : isHovered ? '#543e3509' : 'transparent'}
                    />
                    {isMonetary && (isSelected || isHovered) && model.monetarySeries[i] && (
                      <circle
                        cx={geo.center}
                        cy={yPos(model.monetarySeries[i].cumulativeBalance)}
                        r={isSelected ? 4.5 : 3.5}
                        fill={model.monetarySeries[i].cumulativeBalance < 0 ? '#b84a27' : '#543e35'}
                        stroke="#fff"
                        strokeWidth={1.4}
                      />
                    )}
                    {showLabel && (
                      <text x={labelX} y={labelY} textAnchor={labelAnchor} className="pf-cf-axis-text">
                        {formatMonthAxisLabel(m, compactMonthLabel)}
                      </text>
                    )}
                  </g>
                );
              })}
            </svg>

            {model.state === 'schedule_only' && (
              <div className="pf-cf-schedule-only-note">
                <p className="muted">
                  사업기간({months[0]} ~ {months[count - 1]})이 설정되었습니다. 왼쪽에서 월별 수납·지급 배분을 입력하면 배분 미리보기가 표시되고, 산정 후 월별 자금수지를 확인할 수 있습니다.
                </p>
              </div>
            )}

            {/* Legend */}
            {(isMonetary || isAllocation) && (
              <div className="pf-cf-legend">
                {isMonetary ? (
                  <>
                    <span><i className="sw-receipt" />월별 수납 (+)</span>
                    <span><i className="sw-payment" />공사비 지급 (−)</span>
                    {hasFinancingBars && <span><i className="sw-finance" />이자·수수료 (−)</span>}
                    <span><i className="sw-line" />누적 자금잔액</span>
                    {hasDeficit && <span><i className="sw-shortage" />자금부족 구간</span>}
                  </>
                ) : (
                  <>
                    <span><i className="sw-receipt" />{model.allocationMeta?.receiptSource === 'installments' ? '분양 납부 비중 (%)' : '수납 배분 (%)'}</span>
                    <span><i className="sw-payment" />공사비 지급 배분 (%)</span>
                    <span className="pf-cf-legend-note">
                      수납 합계 {model.allocationMeta?.receiptTotalPct != null ? `${model.allocationMeta.receiptTotalPct}%` : '미입력'} · 지급 합계 {model.allocationMeta?.paymentTotalPct != null ? `${model.allocationMeta.paymentTotalPct}%` : '미입력'}
                    </span>
                  </>
                )}
              </div>
            )}

            {/* Explicit semantics / calculation limitations */}
            {isMonetary && (
              <p className="pf-chart-note">
                0원 기준선 · 막대는 월별 현금유출입, 실선은 월말 누적 자금잔액(미충당 부족액은 음수)입니다.
              </p>
            )}
            {model.limitations.map(note => (
              <p key={note} className="pf-cf-limitation" role="status">{note}</p>
            ))}

            {/* Selected / Hovered Month Detail Inspection Bar */}
            {(activeMonetary || activeAllocation) && (
              <div className="pf-cf-detail-bar" data-selected-month={activeMonth ?? undefined}>
                <div className="pf-cf-detail-head">
                  <strong>{activeMonth}</strong>
                  <span className="muted">
                    {selectedMonth === activeMonth ? '선택된 월 · 좌측 입력 표와 연동됨' : '마우스 오버 미리보기 · 클릭하여 고정'}
                  </span>
                  {selectedMonth && onSelectMonth && (
                    <button type="button" className="pf-inline-action" onClick={() => onSelectMonth(null)}>선택 해제</button>
                  )}
                </div>

                {activeMonetary && (
                  <dl className="pf-cf-detail-grid">
                    <div>
                      <dt>수납</dt>
                      <dd title={exactWon(activeMonetary.receipts)}>{displayEok(activeMonetary.receipts)}억원</dd>
                    </div>
                    <div>
                      <dt>공사비 지급</dt>
                      <dd title={exactWon(activeMonetary.constructionPayments)}>{displayEok(activeMonetary.constructionPayments)}억원</dd>
                    </div>
                    {activeMonetary.interestPaid !== null && (
                      <div>
                        <dt>이자</dt>
                        <dd title={exactWon(activeMonetary.interestPaid)}>{displayEok(activeMonetary.interestPaid)}억원</dd>
                      </div>
                    )}
                    {activeMonetary.feesPaid !== null && (
                      <div>
                        <dt>수수료</dt>
                        <dd title={exactWon(activeMonetary.feesPaid)}>{displayEok(activeMonetary.feesPaid)}억원</dd>
                      </div>
                    )}
                    <div>
                      <dt>{activeMonetary.cumulativeBalance < 0 ? '누적 자금부족액' : '누적 자금잔액'}</dt>
                      <dd
                        className={activeMonetary.cumulativeBalance < 0 ? 'cv-negative' : undefined}
                        title={exactWon(activeMonetary.cumulativeBalance)}
                      >
                        {displayEok(activeMonetary.cumulativeBalance)}억원
                      </dd>
                    </div>
                  </dl>
                )}

                {activeAllocation && (
                  <dl className="pf-cf-detail-grid">
                    <div>
                      <dt>{activeAllocation.receiptSource === 'installments' ? '분양 납부 비중' : '수납 배분'}</dt>
                      <dd>{formatPct(activeAllocation.receiptPct)}</dd>
                    </div>
                    <div>
                      <dt>공사비 지급 배분</dt>
                      <dd>{formatPct(activeAllocation.paymentPct)}</dd>
                    </div>
                    {activeAllocation.interestInput !== null && (
                      <div>
                        <dt>이자 (입력 가정)</dt>
                        <dd title={exactWon(activeAllocation.interestInput)}>{exactWon(activeAllocation.interestInput)}</dd>
                      </div>
                    )}
                    {activeAllocation.feesInput !== null && (
                      <div>
                        <dt>수수료 (입력 가정)</dt>
                        <dd title={exactWon(activeAllocation.feesInput)}>{exactWon(activeAllocation.feesInput)}</dd>
                      </div>
                    )}
                  </dl>
                )}
              </div>
            )}
          </>
        )}
      </figure>
    </div>
  );
}
