import { displayNumber, numeric } from './report-presentation';
import type { AxChart } from './live-contract';

const labels: Record<string, string> = {
  date: '관측일', annual_percent: '연 %', m2: '전용면적(㎡)', KRW: '원', month: '사업 월차',
};

export function unitLabel(unit: string) { return labels[unit] ?? unit; }
export function chartValue(value: number | string) {
  return typeof value === 'string' ? value : value.toLocaleString('ko-KR', { maximumFractionDigits: 20 });
}
export function chartScope(chart: AxChart) {
  if (chart.scope === 'returned_page_only') return '반환된 거래 사례만 표시';
  if (chart.scope === 'national_reference_only') return '전국 참고 지표';
  if (chart.table_id === 'current_economics') return '현재 검토 조건의 산정 결과';
  return undefined;
}

const plot = { left: 130, right: 704, top: 18, bottom: 172 };
function ticks(min: number, max: number) {
  return min === max ? [min] : [min, (min + max) / 2, max];
}

export function AxReportChart({ chart }: { chart: AxChart }) {
  const calendarMonth = chart.x_unit === 'month' && chart.points.some(({ x }) =>
    typeof x === 'string' && /^\d{4}-\d{2}$/.test(x));
  const date = chart.x_unit === 'date' || calendarMonth;
  const points = chart.points.map(point => ({
    point, x: date ? Date.parse(String(point.x)) : numeric(point.x) ?? NaN, y: numeric(point.y) ?? NaN,
  })).filter(({ x, y }) => Number.isFinite(x) && Number.isFinite(y));
  if (!points.length) return null;
  if (chart.kind === 'line') points.sort((first, second) => first.x - second.x);
  const xs = points.map(point => point.x);
  const ys = points.map(point => point.y);
  const xMin = Math.min(...xs), xMax = Math.max(...xs);
  const yMin = Math.min(...ys), yMax = Math.max(...ys);
  const scale = (value: number, min: number, max: number, start: number, end: number) =>
    min === max ? (start + end) / 2 : start + (value - min) / (max - min) * (end - start);
  const x = (value: number) => scale(value, xMin, xMax, plot.left, plot.right);
  const y = (value: number) => scale(value, yMin, yMax, plot.bottom, plot.top);
  const yUnit = chart.y_unit === 'KRW' && Math.max(Math.abs(yMin), Math.abs(yMax)) >= 1e8 ? 'KRW_100M' : chart.y_unit;
  const yLabel = yUnit === 'KRW_100M' ? '억 원' : yUnit === 'KRW' ? '금액' : unitLabel(yUnit);
  const yTick = (value: number | string) => displayNumber(value, yUnit, chart.table_id === 'market_transactions' ? 'price_krw' : undefined) ?? chartValue(value);
  const xTick = (value: number) => date ? new Date(value).toISOString().slice(0, calendarMonth ? 7 : 10)
    : chart.x_unit === 'm2' ? displayNumber(value, 'm2', 'exclusive_m2') ?? chartValue(value) : chartValue(value);
  return <figure className="cv-surface cv-chart pf-balance-chart">
    <div className="cv-chart-head"><figcaption className="cv-h2">{chart.title}</figcaption>
      <span className="pf-chart-unit">{calendarMonth ? '산정 월' : unitLabel(chart.x_unit)} / {yLabel}</span></div>
    <svg viewBox="0 0 760 208" className="pf-line-chart" role="img" aria-label={chart.title}>
      {ticks(yMin, yMax).map(value => <g key={value}>
        <line x1={plot.left} x2={plot.right} y1={y(value)} y2={y(value)} stroke="#deddd6" />
        <text x={plot.left - 9} y={y(value) + 4} textAnchor="end">{yTick(value)}</text>
      </g>)}
      {ticks(xMin, xMax).map(value => <text key={value} x={x(value)} y={plot.bottom + 23}
        textAnchor="middle">{xTick(value)}</text>)}
      {chart.kind === 'line' && <polyline points={points.map(row => [x(row.x), y(row.y)].join(',')).join(' ')}
        stroke="#a84d1d" strokeWidth="2" vectorEffect="non-scaling-stroke" fill="none" />}
      {points.map((row, i) => <circle key={i} cx={x(row.x)} cy={y(row.y)} r={chart.kind === 'scatter' ? 3.5 : 2.5}
        fill="#a84d1d"><title>{[xTick(row.x), yTick(row.point.y)].join(' · ')}</title></circle>)}
    </svg>
    {chartScope(chart) && <p className="pf-chart-note">{chartScope(chart)}</p>}
  </figure>;
}
