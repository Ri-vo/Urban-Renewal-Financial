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
  if (chart.scope === 'district_chart_sample') return `동일 행정구 거래 표본 ${chart.points.length}건 · 면적순 균등 추출(최대 100건)`;
  if (chart.scope === 'returned_page_only') return '조회된 거래 사례만 표시';
  if (chart.scope === 'national_reference_only' && chart.table_id === 'macro_reference') return undefined;
  if (chart.scope === 'national_reference_only') return '전국 참고 지표';
  if (chart.table_id === 'current_economics') return '현재 검토 조건의 산정 결과';
  return undefined;
}

const plot = { left: 130, right: 704, top: 18, bottom: 172 };
function ticks(min: number, max: number) {
  return min === max ? [min] : [min, (min + max) / 2, max];
}

function marketAxis(min: number, max: number, base: number) {
  const span = Math.max(max - min, base);
  const step = Math.max(base, Math.ceil(span / 6 / base) * base);
  const lower = Math.max(0, Math.floor((min - span * 0.05) / step) * step);
  const upper = Math.max(lower + step, Math.ceil((max + span * 0.05) / step) * step);
  return { lower, upper, values: Array.from({ length: Math.round((upper - lower) / step) + 1 }, (_, i) => lower + i * step) };
}

const marketCohorts = {
  old: { label: '노후 (21년 이상)', color: '#71717a' },
  new: { label: '신축 (5년 이하)', color: '#a84d1d' },
  other: { label: '기타 (6~20년)', color: '#9eaba0' },
  unknown: { label: '연식 미확인', color: '#c6c2bb' },
};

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
  const marketScatter = chart.kind === 'scatter' && chart.table_id === 'market_transactions';
  const xAxis = marketScatter ? marketAxis(Math.min(...xs), Math.max(...xs), 10) : undefined;
  const yAxis = marketScatter ? marketAxis(Math.min(...ys), Math.max(...ys), 5e8) : undefined;
  const xMin = xAxis?.lower ?? Math.min(...xs), xMax = xAxis?.upper ?? Math.max(...xs);
  const yMin = yAxis?.lower ?? Math.min(...ys), yMax = yAxis?.upper ?? Math.max(...ys);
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
      {(yAxis?.values ?? ticks(yMin, yMax)).map(value => <g key={value}>
        <line x1={plot.left} x2={plot.right} y1={y(value)} y2={y(value)} stroke="#deddd6" />
        <text x={plot.left - 9} y={y(value) + 4} textAnchor="end">{yTick(value)}</text>
      </g>)}
      {(xAxis?.values ?? ticks(xMin, xMax)).map(value => <text key={value} x={x(value)} y={plot.bottom + 23}
        textAnchor="middle">{xTick(value)}</text>)}
      {chart.kind === 'line' && <polyline points={points.map(row => [x(row.x), y(row.y)].join(',')).join(' ')}
        stroke="#a84d1d" strokeWidth="2" vectorEffect="non-scaling-stroke" fill="none" />}
      {points.map((row, i) => <circle key={i} cx={x(row.x)} cy={y(row.y)} r={marketScatter ? 2.5 : chart.kind === 'scatter' ? 3.5 : 2.5}
        fill={marketScatter ? marketCohorts[row.point.cohort ?? 'unknown'].color : '#a84d1d'} opacity={marketScatter ? 0.65 : 1}>
        <title>{[marketScatter ? row.point.name : undefined, xTick(row.x), yTick(row.point.y),
          marketScatter && row.point.build_year != null ? row.point.build_year + '년 준공' : undefined].filter(Boolean).join(' · ')}</title></circle>)}
    </svg>
    {marketScatter && <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px 16px', justifyContent: 'center', fontSize: 12 }}>
      {Object.entries(marketCohorts).filter(([key]) => points.some(row => (row.point.cohort ?? 'unknown') === key)).map(([key, item]) =>
        <span key={key} style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
          <span aria-hidden="true" style={{ width: 8, height: 8, borderRadius: '50%', background: item.color }} />{item.label}
        </span>)}
    </div>}
    {chartScope(chart) && <p className="pf-chart-note">{chartScope(chart)}</p>}
  </figure>;
}
