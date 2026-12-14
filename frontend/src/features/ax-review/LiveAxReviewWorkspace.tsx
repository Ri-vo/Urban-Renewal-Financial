import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { useWorkspace } from '../../shared/design/WorkspaceShell';
import { CashFlowChart } from '../finance/CashFlowChart';
import { AxConversationPane } from './AxConversationPane';
import { IntegratedReportSection } from './IntegratedReportSection';
import { cellUnits, comparisonNumber, displayNumber, humanToken, indicator, numeric, reportPrimaryColumns } from './report-presentation';
import { ArtifactBlock, ComparisonTable, FactGrid, KpiGrid, KvRows, ReviewSummary } from './AxWorkspacePane';
import { applyAxAlternative, continueAxAlternative, dismissAxQuestion, eligibleAxApproval, executeAxTurn, executeGlobalAxTurn, liveAxReview,
  restartAxReview, subscribeAxReview } from './ax-session-store';
import { AxReportChart, chartValue, chartScope, unitLabel } from './AxReportChart';
import { balancePeriodsSchema, type AxReport, type AxTable } from './live-contract';
import type { AxWorkspaceMode } from './types';

function formatValue(value: unknown, depth = 0): string {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'number') return value.toLocaleString('ko-KR', { maximumFractionDigits: 20 });
  if (typeof value === 'string') return humanToken(value);
  if (typeof value === 'boolean') return value ? '예' : '아니요';
  if (depth < 2 && Array.isArray(value)) return value.map(item => formatValue(item, depth + 1)).join(' · ') || '—';
  if (typeof value === 'object' && 'numerator' in value && 'denominator' in value) {
    return `${value.numerator}/${value.denominator}`;
  }
  if (typeof value === 'object' && !Array.isArray(value) && depth < 2) {
    const entry = value as Record<string, unknown>;
    const labels = ['label', 'name', 'title', 'source_id', 'edition', 'notice_key', 'ref', 'url', 'date',
      'published_at', 'value', 'unit', 'status', 'evidence', 'construction_start', 'construction_end',
      'sale_start', 'completion', 'base_months_p50', 'base_months_p75'];
    return labels.filter(key => entry[key] != null).map(key => formatValue(entry[key], depth + 1)).join(' · ') || '—';
  }
  return '—';
}

function safeLink(value: unknown) {
  if (typeof value !== 'string') return;
  try {
    const url = new URL(value);
    if (url.protocol === 'https:' || url.protocol === 'http:') return url.href;
  } catch { /* Plain source references are displayed as text. */ }
}

function ReportTable({ table, selectRow, compact }: { table: AxTable; compact?: boolean; selectRow?: (row: AxTable['rows'][number]) => React.ReactNode }) {
  const columns = [...(table.display_columns ?? [])];
  if (table.id === 'market_area_supply' && table.rows.some(row => Array.isArray(row.advertised_max_price_range_krw)) &&
      !columns.some(column => column.key === 'advertised_max_price_range_krw')) {
    columns.push({ key: 'advertised_max_price_range_krw', label: '공고 최고가 범위' });
  }
  return <div className={compact ? undefined : "ax-inset-box"}>
    <h4>{table.title}</h4>
    {(table.display_status || table.display_reason) && <p className="cv-small">
      {[table.display_status, table.display_reason].filter(Boolean).join(' · ')}
    </p>}
    {table.note && <p className="cv-small">{table.note}</p>}
    {table.rows.length > 0 && columns.length > 0 ? <div className="ax-live-table ax-table-wrap">
      <table className={'cv-table ax-compact-table' + (table.id === 'bilateral_economics' || table.id === 'development_conditions' ? ' ax-comparison-table' : '')}>
        <thead><tr>{selectRow && <th scope="col">비교 선택</th>}{columns.map(column => <th key={column.key} scope="col">{column.label}</th>)}</tr></thead>
        <tbody>{table.rows.map((row, index) => <tr key={index}>
          {selectRow && <td>{selectRow(row)}</td>}
          {columns.map(({ key }) => {
            const link = key === 'source_url' ? safeLink(row[key]) : undefined;
            const comparison = key === 'baseline' || key === 'alternative' || key === 'delta';
            const unit = comparison ? (row.unit === 'KRW' ? 'KRW_100M' : row.unit) : key === 'value' ? row.unit : cellUnits[key];
            const priceRange = row[key];
            const formatted = key === 'advertised_max_price_range_krw' && Array.isArray(priceRange)
              ? priceRange.map(value => displayNumber(value, 'KRW', 'price_krw') ?? '—').join(' ~ ')
              : displayNumber(row[key], unit, key === 'value' ? row.metric ?? row.field : key);
            return <td key={key}>{key === 'original_evidence' && typeof row[key] === 'string'
              ? <details><summary>원본 보기</summary><pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{row[key]}</pre></details>
              : link ? <a href={link} target="_blank" rel="noreferrer">원문</a> : formatted ?? formatValue(row[key])}</td>;
          })}
        </tr>)}</tbody>
      </table>
    </div> : <p className="cv-small">{table.rows.length ? '표시할 수 있는 항목이 없습니다.' : '현재 조회 결과가 없습니다.'}</p>}
  </div>;
}

export function DiscoveryTable({ table, busy, onCompare }: {
  table: AxTable; busy: boolean; onCompare: (ids: string[]) => void;
}) {
  const [selected, setSelected] = useState<string[]>([]);
  return <>
    <ReportTable table={table} selectRow={row => {
      const id = row.catalog_id;
      if (typeof id !== 'string' || !id) return null;
      const checked = selected.includes(id);
      return <input type="checkbox" checked={checked}
        aria-label={`${formatValue(row.project_name)} 비교 선택 (${id})`}
        disabled={busy || (!checked && selected.length >= 5)}
        onChange={() => setSelected(current => checked ? current.filter(item => item !== id) : [...current, id])} />;
    }} />
    <button type="button" className="peak-button" disabled={busy || selected.length < 2}
      onClick={() => onCompare(selected)}>선택한 사업지 비교 (2~5개)</button>
  </>;
}

function tableText(table: AxTable) {
  const lines = [table.title, ...[table.note, table.display_status, table.display_reason].filter((v): v is string => !!v)];
  if (!table.rows.length) return [...lines, '현재 조회 결과가 없습니다.'];
  const columns = table.display_columns ?? [];
  return [...lines, columns.map(column => column.label).join('\t'),
    ...table.rows.map(row => columns.map(column => formatValue(row[column.key])).join('\t'))];
}

export function WorkingDocument({ document, tables }: {
  document: { title: string; project_name?: string | null; reference_date?: string | null; note: string };
  tables: AxTable[];
}) {
  const [copyStatus, setCopyStatus] = useState('');
  const heading = [document.title, '초안', document.project_name, document.reference_date, document.note]
    .filter(Boolean).join(' · ');
  async function copy() {
    try {
      await navigator.clipboard.writeText([heading, ...tables.flatMap(tableText)].join('\n'));
      setCopyStatus('문서를 복사했습니다.');
    } catch { setCopyStatus('문서를 복사할 수 없습니다.'); }
  }
  return <>
    <p className="cv-small">{heading}</p>
    <button type="button" className="peak-button ax-chip-btn" onClick={() => void copy()}>문서 복사</button>
    {copyStatus && <span role="status" className="cv-small">{copyStatus}</span>}
    {tables.map(table => <ReportTable key={table.id} table={table} />)}
  </>;
}

export function combineAxSelections(full: AxReport, selections: AxReport[]): AxReport | undefined {
  if (!selections.length) return undefined;
  if (selections.length === 1) return selections[0];
  const tables = full.tables.flatMap(table => {
    const selected = selections.filter(report => report.tables.some(item => item.id === table.id));
    if (!selected.length) return [];
    if (selected.some(report => report.selection?.row_number == null)) return [table];
    const rows = new Set(selected.map(report => report.selection?.row_number));
    return [{ ...table, rows: table.rows.filter((_, index) => rows.has(index + 1)) }];
  });
  const tableIds = new Set(tables.map(table => table.id));
  const sections = full.sections.map(section => ({
    ...section, table_ids: section.table_ids.filter(id => tableIds.has(id)),
  })).filter(section => section.table_ids.length);
  const charts = full.charts.filter(chart => selections.some(report => report.charts.some(item => item.id === chart.id)));
  return { ...full, sections, tables, charts, selection: {
    complete: tables.length === full.tables.length && tables.every(table => full.tables.includes(table)),
    omitted_section_ids: full.sections.filter(section => !sections.some(item => item.id === section.id)).map(section => section.id),
  } };
}

function StandaloneTableView({ table, busy, onCompare }: {
  table: AxTable; busy: boolean; onCompare: (ids: string[]) => void;
}) {
  if (table.id === 'discovery_candidates') {
    return <DiscoveryTable table={table} busy={busy} onCompare={onCompare} />;
  }
  if (table.id === 'contract_benchmarks' && table.rows.length > 0) {
    return <div className="ax-standalone-section">
      <h4>{table.title}</h4>
      <KpiGrid items={table.rows.map(row => indicator(String(row.display_label ?? row.label ?? '지표'), row, true))} />
    </div>;
  }
  if ((table.id === 'contract_benchmark_cohort' || table.id === 'transactions') && table.rows.length > 0) {
    const primaryCols = reportPrimaryColumns(table) ?? table.display_columns;
    const shown = table.rows.slice(0, 5);
    return <>
      <ReportTable table={{ ...table, rows: shown, display_columns: primaryCols }} compact />
      {table.rows.length > shown.length && <details>
        <summary>{table.id === 'contract_benchmark_cohort' ? '비교 사례 더 보기' : '전체 사례 보기'} ({table.rows.length.toLocaleString('ko-KR')}건)</summary>
        <ReportTable table={table} compact />
      </details>}
    </>;
  }
  if ((table.id.startsWith('alternative_') || table.id === 'economic_search_comparison') && table.rows.length > 0
      && table.rows.some(row => 'baseline' in row || 'alternative' in row)) {
    return <div className="ax-standalone-section">
      <h4>{table.title}</h4>
      {table.note && <p className="cv-small">{table.note}</p>}
      <ComparisonTable alternativeLabel="검토용 대안" rows={table.rows.map(row => {
        const delta = numeric(row.delta);
        const formatted = comparisonNumber(row.delta, row.unit);
        const strong = row.metric === 'scoped_margin_after_finance' || row.metric === 'maximum_cash_deficit';
        const direction = ['revenue', 'scoped_margin_before_finance', 'scoped_margin_after_finance'].includes(String(row.metric)) ? 1
          : ['cost_before_finance', 'finance_cost', 'maximum_cash_deficit'].includes(String(row.metric)) ? -1 : 0;
        return {
          label: String(row.display_label ?? row.metric ?? row.label ?? '항목'),
          baseline: comparisonNumber(row.baseline, row.unit),
          alternative: comparisonNumber(row.alternative, row.unit),
          delta: delta !== undefined && delta > 0 ? '+' + formatted : formatted,
          strong,
          deltaTone: !row.reason && delta && direction ? (delta * direction > 0 ? 'positive' : 'negative') : undefined,
          note: [row.display_status, row.display_reason, row.display_scope].filter(Boolean).join(' · '),
        };
      })} />
    </div>;
  }
  if (table.id === 'economic_candidate' && table.rows.length > 0) {
    return <div className="ax-standalone-section">
      <h4>{table.title}</h4>
      <KpiGrid items={table.rows.slice(0, 6).map(row => indicator(String(row.display_label ?? row.label ?? '지표'), row, true))} />
    </div>;
  }
  if (table.id === 'development' && table.rows.length > 0) {
    const currentRows = table.rows.filter(row => row.scope === 'current_session');
    const candRows = table.rows.filter(row => row.scope === 'unadopted_preliminary_candidate' && row.value != null);
    if (currentRows.length > 0 && candRows.length === 0) {
      return <div className="ax-standalone-section">
        <h4>{table.title}</h4>
        <KvRows items={currentRows.slice(0, 6).map(row => ({
          ...indicator(String(row.display_label ?? row.label ?? '항목'), row, true),
          badge: undefined, tone: 'muted' as const,
        }))} />
      </div>;
    }
  }
  if (table.id === 'economic_search_summary' && table.rows.length > 0) {
    return <div className="ax-standalone-section">
      <h4>{table.title}</h4>
      {table.note && <p className="cv-small">{table.note}</p>}
      <FactGrid items={table.rows.map(row => ({
        label: String(row.display_label ?? row.label ?? '항목'),
        value: displayNumber(row.value, row.unit) ?? formatValue(row.value),
      }))} />
    </div>;
  }
  return <ReportTable table={table} />;
}

export function LiveAxReviewWorkspace({ id }: { id: string }) {
  const { navigate } = useWorkspace();
  const state = useSyncExternalStore(subscribeAxReview, () => liveAxReview(id));
  const [mode, setMode] = useState<AxWorkspaceMode>('split');
  const [highlight, setHighlight] = useState<string>();
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [copyStatus, setCopyStatus] = useState('');
  const scroll = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!state?.pending || state.busy) return;
    const { message, global } = state.pending;
    if (global) void executeGlobalAxTurn(id, message, global);
    else void executeAxTurn(id, message);
  }, [id, state?.pending, state?.busy]);

  const execution = state?.execution;
  const review = execution?.review;
  const selections = execution?.results.flatMap(task => task.presentation_only && task.status === 'supported' &&
    task.result?.snapshot_hash === review?.snapshot.snapshot_hash && task.result?.report ? [task.result.report] : []) ?? [];
  const selected = review ? combineAxSelections(review.report, selections) : undefined;
  const report = selected ?? review?.report;
  const updates = review?.section_updates;
  const standalone = state?.standalone ?? [];
  const questions = execution?.context_ref ? execution.results.filter(task => task.status === 'needs_clarification' &&
    !state?.dismissed?.includes(task.query_id) && task.clarification) : [];
  const question = questions[0];
  const baseline = balancePeriodsSchema.safeParse(review?.snapshot.sections.economics?.periods);
  const candidate = balancePeriodsSchema.safeParse(review?.snapshot.sections.candidate_economics?.periods);
  const integrated = !selected && !!report && report.sections.length === 8 && !report.selection;
  const reportInterpretation = execution?.report_interpretation ?? execution?.interpretation;
  const integratedInterpretation = !state?.stale && reportInterpretation?.scope === 'integrated_review'
    && reportInterpretation.snapshot_hash === review?.snapshot.snapshot_hash
    ? reportInterpretation : undefined;
  const sectionStale = (section: string) => !!(state?.stale || updates?.[section]?.stale);
  const reportHasStale = Object.values(updates ?? {}).some(update => update.stale)
    || !!review?.report.tables.some(table => table.rows.some(row => row.stale === true));
  const hasWorkspace = !!report || !!standalone.length;
  useEffect(() => {
    if (!highlight || mode === 'closed') return;
    const container = scroll.current;
    const target = Array.from(container?.querySelectorAll<HTMLElement>('[data-artifact-id]') ?? [])
      .find(element => element.dataset.artifactId === highlight);
    if (container && target) container.scrollTo({
      top: target.getBoundingClientRect().top - container.getBoundingClientRect().top + container.scrollTop - 16,
      behavior: 'smooth',
    });
  }, [highlight, mode]);

  if (!state) return <section className="ax-review-shell ax-empty-shell" data-workspace-page="ax-review">
    <div className="card peak-empty"><h1 tabIndex={-1}>검토 세션을 찾을 수 없습니다</h1>
      <p>업무 홈에서 사업지를 선택해 검토를 시작해 주세요.</p>
      <button type="button" className="peak-button" onClick={() => navigate('home')}>업무 홈</button>
    </div>
  </section>;

  function focus(section: string) {
    setMode(current => current === 'closed' ? 'split' : current);
    setCollapsed(current => ({ ...current, [section]: false }));
    setHighlight(section);
  }

  async function copyReport() {
    if (!report) return;
    const lines = [report.title];
    for (const section of report.sections) {
      lines.push('', section.title);
      if (sectionStale(section.id) || (section.id === 'summary' && (reportHasStale || integratedInterpretation?.stale)))
        lines.push('이전 결과 · 재확인 필요');
      if (section.id === 'summary' && integratedInterpretation) {
        lines.push(integratedInterpretation.conclusion.text);
        for (const [label, items] of [['주요 시사점', integratedInterpretation.insights],
          ['주요 리스크·한계', integratedInterpretation.risks], ['우선 확인', integratedInterpretation.follow_up]] as const) {
          if (items.length) lines.push(label, ...items.map(item => '- ' + item.text));
        }
      }
      for (const chart of report.charts.filter(item => section.table_ids.includes(item.table_id))) {
        lines.push(chart.title, [chartScope(chart), unitLabel(chart.x_unit), unitLabel(chart.y_unit)].filter(Boolean).join(' · '));
        for (const point of chart.points) lines.push([point.x, chartValue(point.y)].join('\t'));
      }
      for (const table of report.tables.filter(item => section.table_ids.includes(item.id))) {
        lines.push(...tableText(table));
      }
    }
    try {
      await navigator.clipboard.writeText(lines.join('\n'));
      setCopyStatus('보고서를 복사했습니다.');
    } catch { setCopyStatus('보고서를 복사할 수 없습니다.'); }
  }

  function sectionCharts(section: AxReport['sections'][number]) {
    if (!report) return null;
    const hasCashFlow = baseline.success && baseline.data.length > 0;
    const cashFlowHere = integrated ? section.id === 'risk' : section.table_ids.includes('current_economics') &&
      (!selected || report.charts.some(chart => chart.table_id === 'current_economics'));
    const charts = report.charts.filter(chart => {
      if (integrated && chart.table_id === 'current_economics') return cashFlowHere && !hasCashFlow;
      if (!section.table_ids.includes(chart.table_id)) return false;
      if (!integrated || chart.table_id !== 'macro_reference') return true;
      return new Set(chart.points.filter(point => numeric(point.y) !== undefined).map(point => point.x)).size > 1;
    });
    return <>
      {integrated && sectionStale('economics') && charts.some(chart => chart.table_id === 'current_economics') &&
        <p className="cv-small">현금흐름 재확인 필요</p>}
      {charts.map(chart => <AxReportChart chart={chart} key={chart.id} />)}
      {cashFlowHere && hasCashFlow && <div className="ax-cashflow-embed">
        {integrated && sectionStale('economics') && <p className="cv-small">현금흐름 재확인 필요</p>}
        <CashFlowChart periods={baseline.data} label={state?.appliedContext ? '적용한 대안의 현재 조건' : '기준안'}
          reference={(integrated || section.table_ids.includes('candidate_economics')) && candidate.success && candidate.data.length
            ? { label: '미채택 개발 대안', periods: candidate.data } : undefined} />
      </div>}
    </>;
  }

  const layout = hasWorkspace ? mode : 'closed';
  return <div className="ax-review-shell" data-workspace-page="ax-review">
    <header className="ax-context-bar">
      <div className="ax-context-left">
        <div className="ax-breadcrumb">
          <button type="button" className="ax-breadcrumb-link" onClick={() => navigate('home')}>← 업무 홈</button>
          <span aria-hidden="true">/</span><span>사업 검토</span>
        </div>
        <div className="ax-context-title-row"><h1 tabIndex={-1}>{state.site?.name ?? '사업지 탐색'}</h1>
          {state.appliedContext && <span className="cv-small">적용한 대안 검토</span>}
        </div>
      </div>
      <div className="ax-context-actions">
        {state.stale && <button className="peak-button" type="button" disabled={state.busy} onClick={() => restartAxReview(id)}>세션 다시 열기</button>}
        {state.alternative && <button className="peak-button" type="button" onClick={() => continueAxAlternative(id)}>적용한 대안에서 계속</button>}
        {hasWorkspace && mode === 'closed' && <button className="peak-button" type="button" onClick={() => setMode('split')}>작업 공간 열기 ↗</button>}
      </div>
    </header>
    {state.problem && <p className="cv-small" role="status">{state.problem}</p>}
    <div className="ax-layout" data-mode={layout}>
      <AxConversationPane state={state} workspaceMode={layout} activeArtifact={null}
        onSendMessage={message => void executeAxTurn(id, message, question?.query_id)}
        busy={state.busy} inputBlocked={state.stale || (!state.loadTarget && state.globalMode !== 'discover')}
        discovery={state.globalMode === 'discover'}
        inputBlockedNote={!state.loadTarget && state.globalMode !== 'discover'
          ? '이 결과에서 추가 자연어 검토는 지원하지 않습니다. 업무 홈에서 새 검토를 시작하세요.' : undefined}
        clarification={question?.clarification ? {
          question: question.clarification, onDismiss: () => dismissAxQuestion(id, question.query_id),
        } : undefined}
        onDemoAction={() => undefined} onResetDemo={() => undefined}
        onOpenWorkspace={() => setMode('split')} onOpenArtifact={focus} />
      {hasWorkspace && <section className="ax-ws-pane" aria-label="검토 작업 공간" hidden={mode === 'closed'}>
        <div className="ax-pane-head">
          <h2>검토 결과</h2>
          <div className="ax-ws-controls">
            <button type="button" className="peak-button ax-chip-btn" onClick={() => setMode(mode === 'expanded' ? 'split' : 'expanded')}>
              {mode === 'expanded' ? '← 대화 함께 보기' : '넓게 보기'}
            </button>
            <button type="button" className="peak-button ax-chip-btn" onClick={() => setMode('closed')}>접기</button>
          </div>
        </div>
        {report && <div className="ax-ws-toc-bar">
          <nav className="ax-ws-toc" aria-label="산출물 섹션 목차">{report.sections.map(section =>
            <button className="peak-button ax-chip-btn" type="button" key={section.id} onClick={() => focus(section.id)}>{section.title}</button>
          )}</nav>
          <button className="peak-button ax-chip-btn" type="button" onClick={() => void copyReport()}>보고서 복사</button>
        </div>}
        {copyStatus && <span role="status" className="cv-small">{copyStatus}</span>}
        <div className="ax-ws-scroll" ref={scroll}><div className="ax-ws-stream">
          {selected && report?.selection && !report.selection.complete && <p className="cv-small">요청한 범위만 표시합니다.</p>}
          {report?.sections.map(section => {
            const isSummary = integrated && section.id === 'summary';
            const isStale = state.stale || updates?.[section.id]?.stale || (isSummary && (reportHasStale || !!integratedInterpretation?.stale));
            return <ArtifactBlock key={section.id} id={section.id} title={isSummary ? '검토 요약 및 후속 확인' : section.title}
              badge={isStale ? '이전 결과 · 재확인 필요' : (isSummary && integratedInterpretation ? 'AI' : undefined)}
              badgeTone="sand" highlighted={highlight === section.id} collapsed={!!collapsed[section.id]}
              onToggle={() => setCollapsed(previous => ({ ...previous, [section.id]: !previous[section.id] }))}>
              {integrated ? <IntegratedReportSection report={report} section={section} stale={sectionStale}
                interpretation={isSummary ? integratedInterpretation : undefined} onFocusSection={focus}
                renderTable={(table, compact) => <ReportTable table={table} compact={compact} />}>
                {sectionCharts(section)}
              </IntegratedReportSection> : <>
                {report.tables.filter(table => section.table_ids.includes(table.id)).map(table => <ReportTable table={table} key={table.id} />)}
                {sectionCharts(section)}
              </>}
            </ArtifactBlock>;
          })}
          {standalone.filter(item => !selected || !item.prior).map(item => {
            const task = execution?.results.find(result => item.id === execution.operation_id + '-' + result.query_id);
            const activeInterp = !state.stale && !item.prior ? item.interpretation : undefined;
            return <ArtifactBlock key={item.id} id={item.id} title={item.query}
              badge={state.stale || item.prior ? '이전 검토 결과' : activeInterp?.stale ? '이전 결과 · 재확인 필요' : activeInterp ? 'AI' : undefined}
              highlighted={highlight === item.id} collapsed={!!collapsed[item.id]}
              onToggle={() => setCollapsed(previous => ({ ...previous, [item.id]: !previous[item.id] }))}>
              {activeInterp && <ReviewSummary findings={[]} checks={[]} interpretation={activeInterp} onNavigateSection={focus} />}
              {item.document ? <WorkingDocument document={item.document} tables={item.tables} /> : item.tables.map(table => <div key={table.id}>
                <StandaloneTableView table={table} busy={state.busy}
                  onCompare={ids => void executeGlobalAxTurn(id, '선택한 사업지 비교', {
                    intent: { path: 'compare_projects', projects: ids.map(catalog_id => ({ catalog_id })) },
                  })} />
                {task && !item.prior && eligibleAxApproval(state, task, table) &&
                  <button type="button" className="peak-button" disabled={state.busy}
                    aria-label={table.title + ' · 별도 검토안에 적용'}
                    onClick={() => void applyAxAlternative(id, task, table)}>별도 검토안에 적용</button>}
              </div>)}
            </ArtifactBlock>;
          })}
        </div></div>
      </section>}
    </div>
  </div>;
}
