import { useEffect, useRef, useState } from 'react';
import { axisTicks } from './CashFlowChart';
import { displayEok, exactWon } from './money-format';
import {
  formatMonthAxisLabel,
  monthBandGeometry,
  selectAxisLabelIndices,
  type CashFlowPoint,
  type CashFlowWorkspaceModel,
} from './cashflow-workspace-model';

const L = 76;
const R = 18;

const financingOutflow = (p: CashFlowPoint) => p.financingCost ?? ((p.interestPaid ?? 0) + (p.feesPaid ?? 0));
const hasFinancing = (p: CashFlowPoint) => p.financingCost != null || p.interestPaid != null || p.feesPaid != null;
const formatPct = (v: number | null) => (v === null ? '미확인' : `${Number(v.toFixed(2)).toLocaleString('ko-KR')}%`);

function stateBadge(model: CashFlowWorkspaceModel): { label: string; tone: 'ready' | 'partial' | 'stale' | 'muted' } {
  if (model.isStale) return { label: '재산정 필요', tone: 'stale' };
  if (model.failed) return { label: '산정 실패', tone: 'stale' };
  if (model.state === 'calculated_monetary') return { label: '산정 완료', tone: 'ready' };
  if (model.state === 'partial_monetary') return { label: '부분 산정 · 금융 전', tone: 'partial' };
  if (model.state === 'allocation_preview') return { label: '배분 비중 미리보기', tone: 'muted' };
  return { label: '산정 전', tone: 'muted' };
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
  const panelRef = useRef<HTMLElement>(null);
  const [W, setWidth] = useState(560);
  useEffect(() => {
    const panel = panelRef.current;
    if (!panel || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(280, Math.round(entry.contentRect.width))));
    observer.observe(panel);
    return () => observer.disconnect();
  }, []);
  const badge = stateBadge(model);
  const { months, series, schedule } = model;
  const count = months.length;
  const isPartial = model.state === 'partial_monetary';
  const isMonetary = model.state === 'calculated_monetary' || isPartial;
  const isAllocation = model.state === 'allocation_preview';
  const showChart = isMonetary || isAllocation;
  const isInstallments = model.allocationMeta?.receiptSource === 'installments';

  const activeMonth = hoveredMonth ?? (selectedMonth && months.includes(selectedMonth) ? selectedMonth : null);
  const activeIdx = activeMonth ? months.indexOf(activeMonth) : -1;
  const selectedIdx = selectedMonth ? months.indexOf(selectedMonth) : -1;
  const activePoint = showChart && activeIdx >= 0 ? series[activeIdx] ?? null : null;

  const isCommonExpenditure = isAllocation && model.allocationMeta?.expenditureDenominator === 'total_expenditure';
  const hasFinancingBars = (isMonetary || isCommonExpenditure) && series.some(hasFinancing);
  const hasDeficit = isMonetary && series.some(p => (p.cashDeficit ?? 0) > 0);

  // Compact schedule timeline band above the chart sharing the exact L..W-R coordinate system
  const hasConstruction = !!schedule.constructionDuration;
  const projectBarY = 14;
  const constructionBarY = 44;
  const timelineBottom = (hasConstruction ? 74 : 44) + (schedule.saleStart ? 24 : 0);

  const chartTop = timelineBottom + 18;
  const chartHeight = showChart ? 300 : 0;
  const chartBottom = chartTop + chartHeight;
  const totalHeight = showChart ? chartBottom + 28 : timelineBottom + 34;

  // Shared Y-scale & tick calculation for monetary and allocation percentage modes
  let yGrid: number[] = [];
  if (showChart && series.length > 0) {
    const posMax = Math.max(0, ...series.map(p => Math.max(p.positive ?? 0, isMonetary ? (p.cumulativeBalance ?? 0) : 0)));
    const negMin = Math.min(
      0,
      ...series.map(p => Math.min(-((p.negative ?? 0) + ((isMonetary || isCommonExpenditure) ? financingOutflow(p) : 0)), isMonetary ? (p.cumulativeBalance ?? 0) : 0)),
    );
    const fallbackHi = isMonetary ? 1e8 : 10;
    yGrid = axisTicks(negMin, posMax === 0 && negMin === 0 ? fallbackHi : Math.max(posMax, isMonetary ? 0 : 1));
  }
  const yLo = yGrid[0] ?? 0;
  const yHi = yGrid[yGrid.length - 1] ?? 1;
  const yPos = (v: number) => chartTop + ((yHi - v) / (yHi - yLo || 1)) * chartHeight;
  const zeroY = yPos(0);

  const labelIndices = new Set(selectAxisLabelIndices(count, Math.max(2, Math.min(9, Math.floor((W - L - R) / 58)))));
  const compactLabel = count > 18 || W < 600;
  const toggleMonth = (ym: string) => onSelectMonth?.(selectedMonth === ym ? null : ym);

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

      <figure ref={panelRef} className="cv-surface pf-cf-panel" aria-label="사업 일정 및 자금수지">
        <div className="pf-cf-panel-head">
          <div className="pf-cf-panel-title">
            <figcaption className="cv-h2">사업 일정 및 자금수지</figcaption>
            {!(model.isStale && model.staleReason) && <span className={`pf-cf-badge is-${badge.tone}`}>{badge.label}</span>}
          </div>
          <span className="pf-chart-unit">
            {isMonetary ? '단위: 억원' : isCommonExpenditure ? '단위: 지출 합계 기준 비중 (%)' : isAllocation ? '단위: 배분 비중 (%)' : count > 0 ? `사업기간 ${count}개월` : ''}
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
              <strong>{model.failed ? '산정 실패' : '산정 전'}</strong>
              <p className="muted">
                {model.failed
                  ? '입력 조건을 확인한 뒤 다시 산정하세요.'
                  : '왼쪽에서 사업기간과 수납·지급 조건을 입력하면 일정 타임라인과 월별 자금수지가 표시됩니다.'}
              </p>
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
              {/* Compact Schedule Timeline */}
              <g className="pf-cf-timeline" data-schedule-timeline="true">
                {([
                  ['project', '사업기간', schedule.projectDuration, projectBarY, '#e6e1d8', '#c7bfb2'],
                  ['construction', '공사기간', schedule.constructionDuration, constructionBarY, '#c8b5a6', '#a68d7b'],
                ] as const).map(([key, label, interval, barY, fill, stroke]) => {
                  if (!interval) return null;
                  const sGeo = monthBandGeometry(interval.startIdx, count, L, R, W);
                  const eGeo = monthBandGeometry(interval.endIdx, count, L, R, W);
                  const barW = Math.max(4, eGeo.x1 - sGeo.x0);
                  const rangeText = `${interval.start} ~ ${interval.end} (${interval.monthsCount}개월)`;
                  return (
                    <g key={key} data-timeline-bar={key}>
                      <text x={L - 10} y={barY + 14} textAnchor="end" className="pf-cf-tl-label">{label}</text>
                      <rect x={sGeo.x0} y={barY} width={barW} height={20} rx={3} fill={fill} stroke={stroke} strokeWidth={1} />
                      {(barW >= 190) && (
                        <text x={sGeo.x0 + 6} y={barY + 14} className="pf-cf-tl-bar-text">{rangeText}</text>
                      )}
                      <title>{`${label} ${rangeText}`}</title>
                    </g>
                  );
                })}

                {schedule.saleStart && (() => {
                  const s = schedule.saleStart;
                  const geo = monthBandGeometry(s.idx, count, L, R, W);
                  const cy = (hasConstruction ? constructionBarY : projectBarY) + 30;
                  const anchor = geo.center > W - R - 86 ? 'end' : 'start';
                  return (
                    <g data-timeline-milestone="sale_start" data-month={s.month}>
                      <line x1={geo.center} x2={geo.center} y1={projectBarY} y2={showChart ? chartBottom : timelineBottom} stroke="#4f7a65" strokeWidth={1} strokeDasharray="3 3" opacity={0.65} />
                      <polygon points={`${geo.center},${cy - 4.5} ${geo.center + 4.5},${cy} ${geo.center},${cy + 4.5} ${geo.center - 4.5},${cy}`} fill="#4f7a65" />
                      <text x={anchor === 'end' ? geo.center - 8 : geo.center + 8} y={cy + 3.5} textAnchor={anchor} className="pf-cf-tl-milestone-text">
                        분양 시작 {s.month}
                      </text>
                    </g>
                  );
                })()}
              </g>

              <line x1={L} x2={W - R} y1={timelineBottom + 6} y2={timelineBottom + 6} stroke="#ebe7e0" strokeWidth={1} />

              {/* Shared Chart Body (Monetary KRW or Allocation %) */}
              {showChart && (
                <g data-chart-mode={isMonetary ? 'monetary' : 'allocation_preview'}>
                  {isMonetary && yLo < 0 && (
                    <rect x={L} y={zeroY} width={W - L - R} height={Math.max(0, chartBottom - zeroY)} fill="#fff6f3" />
                  )}

                  {isMonetary && series.map((p, i) => {
                    if ((p.cashDeficit ?? 0) <= 0) return null;
                    const geo = monthBandGeometry(i, count, L, R, W);
                    return <rect key={`short:${p.month}`} x={geo.x0} y={chartTop} width={geo.slotWidth} height={chartHeight} fill="#f9e1db" opacity={0.48} data-shortage-month={p.month} />;
                  })}

                  {yGrid.map(v => (
                    <g key={v}>
                      <line x1={L} x2={W - R} y1={yPos(v)} y2={yPos(v)} stroke={v === 0 ? '#514940' : '#e4e1da'} strokeWidth={v === 0 ? 1.8 : 1} data-zero-line={v === 0 ? 'true' : undefined} />
                      <text x={L - 10} y={yPos(v) + 4} textAnchor="end" className="pf-cf-axis-text">
                        {isMonetary
                          ? (v / 1e8).toLocaleString('ko-KR', { maximumFractionDigits: 2 })
                          : `${Math.abs(v).toLocaleString('ko-KR', { maximumFractionDigits: 1 })}%`}
                      </text>
                    </g>
                  ))}

                  {series.map((p, i) => {
                    const geo = monthBandGeometry(i, count, L, R, W);
                    const bx = geo.center - geo.barWidth / 2;
                    const dim = activeIdx >= 0 && activeIdx !== i;
                    const finOut = (isMonetary || isCommonExpenditure) && hasFinancing(p) ? financingOutflow(p) : 0;
                    const negVal = p.negative ?? 0;
                    const payBottom = yPos(-negVal);
                    return (
                      <g key={`bars:${p.month}`}>
                        {p.positive !== null && p.positive > 0 && (
                          <rect x={bx} y={yPos(p.positive)} width={geo.barWidth} height={Math.max(1, zeroY - yPos(p.positive))} rx={1.5} fill="#5c8570" opacity={dim ? 0.6 : 0.88} data-bar={isMonetary ? 'receipts' : 'receipt-pct'} data-month={p.month} />
                        )}
                        {p.negative !== null && p.negative > 0 && (
                          <rect x={bx} y={zeroY} width={geo.barWidth} height={Math.max(1, payBottom - zeroY)} rx={1.5} fill="#9e7b66" opacity={dim ? 0.6 : 0.88} data-bar={isMonetary ? 'payments' : 'payment-pct'} data-month={p.month} />
                        )}
                        {finOut > 0 && (
                          <rect x={bx} y={payBottom} width={geo.barWidth} height={Math.max(1, yPos(-(negVal + finOut)) - payBottom)} rx={1.5} fill="#c96f4b" opacity={dim ? 0.6 : 0.95} data-bar={isMonetary ? 'financing' : 'financing-pct'} data-month={p.month} />
                        )}
                      </g>
                    );
                  })}

                  {isMonetary && (
                    <polyline
                      fill="none"
                      stroke="#543e35"
                      strokeWidth={2.2}
                      strokeLinejoin="round"
                      data-series="cumulative-balance"
                      points={series.map((p, i) => `${monthBandGeometry(i, count, L, R, W).center},${yPos(p.cumulativeBalance ?? 0)}`).join(' ')}
                    />
                  )}

                  {isMonetary && series.map((p, i) => {
                    if (!p.isMaxShortfall) return null;
                    const geo = monthBandGeometry(i, count, L, R, W);
                    const py = yPos(p.cumulativeBalance ?? 0);
                    const alignRight = geo.center > W - R - 130;
                    return (
                      <g key={`peak:${p.month}`} data-max-shortfall={p.month}>
                        <circle cx={geo.center} cy={py} r={5} fill="#b84a27" stroke="#fff" strokeWidth={1.8} />
                        <text x={alignRight ? geo.center - 10 : geo.center + 10} y={Math.min(chartBottom - 8, py + 4)} textAnchor={alignRight ? 'end' : 'start'} className="pf-cf-shortfall-label">
                          최대 부족 {displayEok(p.cashDeficit ?? 0)}억 ({p.month})
                        </text>
                      </g>
                    );
                  })}
                </g>
              )}

              {/* Active/Selected vertical guide */}
              {activeIdx >= 0 && (() => {
                const geo = monthBandGeometry(activeIdx, count, L, R, W);
                return <line x1={geo.center} x2={geo.center} y1={projectBarY} y2={showChart ? chartBottom : timelineBottom} stroke="#543e35" strokeWidth={1} strokeDasharray="3 3" opacity={0.7} />;
              })()}

              {/* Monthly interactive hit targets and shared X-axis labels */}
              {months.map((m, i) => {
                const geo = monthBandGeometry(i, count, L, R, W);
                const isSelected = i === selectedIdx;
                const isHovered = m === hoveredMonth;
                const labelAnchor = i === 0 ? 'start' : i === count - 1 ? 'end' : 'middle';
                const labelX = i === 0 ? Math.max(L, geo.x0) : i === count - 1 ? Math.min(W - R, geo.x1) : geo.center;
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
                    onClick={() => toggleMonth(m)}
                    onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggleMonth(m); } }}
                  >
                    <rect x={geo.x0} y={projectBarY} width={geo.slotWidth} height={Math.max(24, (showChart ? chartBottom : timelineBottom) - projectBarY)} fill={isSelected ? '#543e3512' : isHovered ? '#543e3509' : 'transparent'} />
                    {isMonetary && (isSelected || isHovered) && series[i] && (
                      <circle cx={geo.center} cy={yPos(series[i].cumulativeBalance ?? 0)} r={isSelected ? 4.5 : 3.5} fill={(series[i].cumulativeBalance ?? 0) < 0 ? '#b84a27' : '#543e35'} stroke="#fff" strokeWidth={1.4} />
                    )}
                    {labelIndices.has(i) && (
                      <text x={labelX} y={showChart ? chartBottom + 18 : timelineBottom + 20} textAnchor={labelAnchor} className="pf-cf-axis-text">
                        {formatMonthAxisLabel(m, compactLabel)}
                      </text>
                    )}
                  </g>
                );
              })}
            </svg>

            {model.state === 'schedule_only' && (
              <div className="pf-cf-schedule-only-note">
                <p className="muted">
                  배분 조건 입력 후 자금 흐름을 확인할 수 있습니다.
                </p>
              </div>
            )}

            {showChart && (
              <div className="pf-cf-legend">
                <span><i className="sw-receipt" />{isMonetary ? '월별 수납 (+)' : isInstallments ? '일반분양 납부 비중 (%)' : '수납 배분 (%)'}</span>
                <span><i className="sw-payment" />{isMonetary ? '공사비 지급 (−)' : isCommonExpenditure ? '직접공사비 비중 (−, 지출 합계 기준)' : '공사비 지급 배분 (%)'}</span>
                {hasFinancingBars && <span><i className="sw-finance" />{isMonetary ? '금융비용 (−)' : '금융비용 비중 (−, 지출 합계 기준)'}</span>}
                {isMonetary && <span><i className="sw-line" />{isPartial ? '금융비용 전 누적 사업현금흐름' : '누적 사업현금흐름'}</span>}
                {hasDeficit && <span><i className="sw-shortage" />자금부족 구간</span>}
                {isAllocation && model.allocationMeta && (
                  <span className="pf-cf-legend-note">
                    {isInstallments ? '일반분양 납부 합계' : '수납 합계'} {model.allocationMeta.receiptTotalPct != null ? `${model.allocationMeta.receiptTotalPct}%` : '미입력'} · 지급 합계 {model.allocationMeta.paymentTotalPct != null ? `${model.allocationMeta.paymentTotalPct}%` : '미입력'}
                  </span>
                )}
              </div>
            )}

            {isMonetary && (
              <p className="pf-chart-note">
                {isPartial
                  ? '0원 기준선 · 실선은 금융비용 전 누적 사업현금흐름입니다.'
                  : '0원 기준선 · 기초 현금 0원 가정 · 막대는 월별 현금유출입, 실선은 누적 사업현금흐름(실제 계좌 잔액 아님, 부족액은 음수)입니다.'}
              </p>
            )}
            {model.limitations.map(note => <p key={note} className="pf-cf-limitation" role="status">{note}</p>)}

            {activePoint && (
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
                <dl className="pf-cf-detail-grid">
                  <div>
                    <dt>{isMonetary ? '수납' : isInstallments ? '일반분양 납부 비중' : '수납 배분'}</dt>
                    <dd title={isMonetary && activePoint.positive != null ? exactWon(activePoint.positive) : undefined}>
                      {isMonetary ? `${displayEok(activePoint.positive)}억원` : formatPct(activePoint.positive)}
                    </dd>
                  </div>
                  <div>
                    <dt>{isMonetary ? '공사비 지급' : isCommonExpenditure ? '직접공사비 비중 (지출 합계 기준)' : '공사비 지급 배분'}</dt>
                    <dd title={isMonetary && activePoint.negative != null ? exactWon(activePoint.negative) : undefined}>
                      {isMonetary ? `${displayEok(activePoint.negative)}억원` : formatPct(activePoint.negative)}
                    </dd>
                  </div>
                  {isMonetary && activePoint.interestPaid == null && activePoint.feesPaid == null && activePoint.financingCost != null && (
                    <div><dt>금융비용</dt><dd title={exactWon(activePoint.financingCost)}>{displayEok(activePoint.financingCost)}억원</dd></div>
                  )}
                  {isMonetary && activePoint.interestPaid != null && (
                    <div><dt>이자</dt><dd title={exactWon(activePoint.interestPaid)}>{displayEok(activePoint.interestPaid)}억원</dd></div>
                  )}
                  {isMonetary && activePoint.feesPaid != null && (
                    <div><dt>수수료</dt><dd title={exactWon(activePoint.feesPaid)}>{displayEok(activePoint.feesPaid)}억원</dd></div>
                  )}
                  {isMonetary && (
                    <div>
                      <dt>{isPartial ? '금융비용 전 누적 사업현금흐름' : (activePoint.cumulativeBalance ?? 0) < 0 ? '누적 자금부족액' : '누적 사업현금흐름'}</dt>
                      <dd className={(activePoint.cumulativeBalance ?? 0) < 0 ? 'cv-negative' : undefined} title={exactWon(activePoint.cumulativeBalance)}>
                        {displayEok(activePoint.cumulativeBalance)}억원
                      </dd>
                    </div>
                  )}
                  {isCommonExpenditure && activePoint.financingCost != null && (
                    <div><dt>금융비용 비중 (지출 합계 기준)</dt><dd>{formatPct(activePoint.financingCost)}</dd></div>
                  )}
                  {isAllocation && activePoint.interestInput != null && (
                    <div><dt>이자 (입력 가정)</dt><dd title={exactWon(activePoint.interestInput)}>{exactWon(activePoint.interestInput)}</dd></div>
                  )}
                  {isAllocation && activePoint.feesInput != null && (
                    <div><dt>수수료 (입력 가정)</dt><dd title={exactWon(activePoint.feesInput)}>{exactWon(activePoint.feesInput)}</dd></div>
                  )}
                </dl>
              </div>
            )}
          </>
        )}
      </figure>
    </div>
  );
}
