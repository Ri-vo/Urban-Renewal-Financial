import { ComparisonTable, FactGrid, KpiGrid, KvRows, MarketRange, PfGrid } from './AxWorkspacePane';
import { comparisonNumber, displayNumber, indicator, numeric, reportNumeric, reportPrimaryColumns } from './report-presentation';
import type { AxInterpretation, AxReport, AxTable } from './live-contract';
import type { AxReportChange } from './types';

const primaryLimits: Record<string, number> = {
  market_age_area: 5, market_area_supply: 5, market_transactions: 5, contract_benchmark_cohort: 3, contract_history: 3, contract_cost_cases: 3,
  legal_constraints: 3, legal_evidence: 3, bilateral_economics: 6, association_burden: 3,
  risk_sensitivity: 5, risk_reverse: 3,
};

const evidenceColumns = /(?:^id$|_id$|_ids$|_ref$|version|revision|snapshot|binding|^status$|^state$|^reason$|^unit$|^source_check_row$)/;

export function IntegratedReportSection({ report, section, renderTable, stale, interpretation, onFocusSection, reportChanges, children }: {
  report: AxReport; section: AxReport['sections'][number];
  renderTable: (table: AxTable, compact?: boolean) => React.ReactNode;
  stale: (id: string) => boolean;
  interpretation?: AxInterpretation;
  onFocusSection?: (id: string) => void;
  reportChanges?: AxReportChange[];
  children?: React.ReactNode;
}) {
  const table = (id: string) => report.tables.find(item => item.id === id);
  const rows = (id: string) => table(id)?.rows ?? [];
  const field = (id: string, key: string) => rows(id).find(row => row.field === key);
  const current = (key: string) => {
    const items = rows('development_conditions');
    const calculated = items.find(row =>
      (row.scope === 'current_session' || row.scope === 'expected_report') && row.field === key);
    const reference = key === 'mathematical_far_percent' ? 'expected_far_percent' :
      key === 'bcr_percent' ? 'expected_bcr_percent' : undefined;
    return calculated?.value != null || !reference ? calculated :
      items.find(row => row.scope === 'expected_report' && row.field === reference) ?? calculated;
  };
  const expected = rows('development_conditions').some(row =>
    row.scope === 'expected_report' && !['expected_far_percent', 'expected_bcr_percent'].includes(String(row.field)));
  const metric = (key: string) => rows('current_economics').find(row => row.metric === key);
  const contractIndicator = (label: string, key: string) => {
    const row = field('contract_benchmark', key);
    const item = indicator(label, row, true);
    const date = row?.observation_date ?? row?.reference_date ?? row?.source_date;
    return { ...item, value: item.value.replace(/ · 참고$/, ''), note: [
      typeof date === 'string' ? date + ' 기준' : undefined,
      row?.value == null ? row?.display_reason : undefined,
    ].filter(Boolean).join(' · ') };
  };
  const total = current('total_units')?.value != null ? current('total_units') :
    { ...field('project_profile', 'total_units'), unit: 'units' };
  const units = indicator('총세대수', total);
  const general = indicator('일반분양 세대수', current('general_sale_units'), true);
  const cost = indicator('공사비(금융비용 제외)', metric('cost_before_finance'), true);
  const revenue = indicator('일반분양 수입', metric('revenue'), true);
  const balance = indicator('금융비 후 부분 차액', metric('scoped_margin_after_finance'), true);
  const shortfall = indicator('최대 자금부족액', metric('maximum_cash_deficit'), true);
  const staleItem = (item: ReturnType<typeof indicator>, source: string) => stale(source)
    ? { ...item, note: ['재확인 필요', item.note].filter(Boolean).join(' · ') } : item;
  const profile = (label: string, ...keys: string[]) => indicator(label,
    keys.map(key => rows('project_profile').find(row => row.field === key &&
      row.value != null && (typeof row.value !== 'string' || row.value.trim() !== '')))
      .find(row => row !== undefined));
  const market = table('market_transactions');
  const distribution = market?.sample?.transaction_weighted_krw_per_exclusive_m2 as
    { q1?: unknown; median?: unknown; q3?: unknown } | null | undefined;
  const quartiles = [numeric(distribution?.q1), numeric(distribution?.median), numeric(distribution?.q3)];
  const marketRange = quartiles.every((value): value is number => value !== undefined) &&
    quartiles[0] < quartiles[2] && quartiles[1] >= quartiles[0] && quartiles[1] <= quartiles[2]
    ? quartiles.map((value, index, [min, , max]) => ({
      kind: ['q1', 'median', 'q3'][index], label: ['하위 25%', '거래 기준 단가 중앙값', '하위 75%'][index],
      value: displayNumber(value, 'KRW/m2') ?? '', position: 10 + (value - min) / (max - min) * 80,
    })) : [];
  const marketStats = [
    ...(marketRange.length ? [] : [indicator('거래 기준 단가 중앙값', { value: distribution?.median, unit: 'KRW/m2' })]),
    indicator('거래 표본', { value: market?.sample?.transaction_count, unit: 'count' }),
    indicator('비교 단지', { value: market?.sample?.complex_count, unit: 'count' }),
  ];
  const rate = (key: string, label: string) => {
    const row = rows('macro_reference').find(row => row.indicator_id === key);
    const item = indicator(label, { ...row, value: row?.rate_percent, unit: 'annual_percent' });
    return { ...item, value: item.value.replace(/ · 참고$/, '') };
  };
  const summaryStale = report.sections.some(item => stale(item.id)) || report.tables.some(item => item.rows.some(row => row.stale === true));
  const tables = report.tables.filter(item => section.table_ids.includes(item.id));
  const primaryRows = (item: AxTable) => item.id === 'market_age_area'
    ? item.rows.filter(row => numeric(row.old_median_krw) !== undefined || numeric(row.new_median_krw) !== undefined)
    : item.rows;
  const visible = tables.filter(item => !['risk_sensitivity', 'risk_reverse'].includes(item.id) && primaryLimits[item.id] && primaryRows(item).length &&
    (item.id !== 'legal_evidence' || !rows('legal_constraints').length) &&
    (item.id !== 'contract_history' || !rows('contract_benchmark_cohort').length) &&
    (item.id !== 'contract_cost_cases' || !rows('contract_benchmark_cohort').length && !rows('contract_history').length));
  const details = tables.filter(item => section.id !== 'financing' && section.id !== 'summary' && !(item.id === 'association_burden' && !item.rows.some(row => ['supported', 'partial'].includes(String(row.status)))) && !['market_transactions', 'market_age_area', 'contract_benchmark', 'contract_cost_cases', 'risk_assumptions', 'risk_metric_gaps', 'risk_sensitivity', 'risk_reverse'].includes(item.id) && item.rows.length && (
    !visible.includes(item) || !!reportPrimaryColumns(item) || item.id === 'bilateral_economics' ||
    item.rows.length > primaryLimits[item.id] || primaryRows(item).length !== item.rows.length ||
    item.display_columns?.some(column => evidenceColumns.test(column.key))
  ));
  const primaryIds: Record<string, string[]> = {
    market: ['market_transactions'], contracts: ['contract_benchmark_cohort'],
    development: ['legal_constraints'], financing: ['macro_reference'],
    economics: ['current_economics'],
  };
  const notices = tables.filter(item => primaryIds[section.id]?.includes(item.id) && !item.rows.length &&
    (item.id !== 'legal_constraints' || !rows('legal_evidence').length) &&
    (item.id !== 'contract_benchmark_cohort' || !rows('contract_history').length && !rows('contract_cost_cases').length));
  const economyReason = (row?: AxTable['rows'][number]) => {
    const reason = row?.display_reason;
    return typeof reason === 'string' && !['상세 근거 및 산정 제한 확인 필요', '상세 근거에서 산정 제한 확인 필요', '산정에 필요한 자료 또는 조건 부족'].includes(reason) ? reason : undefined;
  };
  const economyIndicator = (label: string, key: string, definition: string) => {
    const row = metric(key);
    const item = indicator(label, row, true);
    return { ...item, note: [definition, row?.observation_date ?? row?.reference_date ?? row?.source_date, economyReason(row)].filter(Boolean).join(' · ') };
  };
  const summaryFacts = rows('review_highlights').filter(row => numeric(row.value) !== undefined).slice(0, 5).map(row => {
    const label = String(row.display_label ?? row.label ?? '확인 수치').replace(/^대표 /, '참고 ');
    const basis = row.source_table_id === 'candidate_economics' ? '미채택 대안' :
      row.source_table_id === 'contract_benchmark' ? '참고' :
      row.value_origin === 'assumed' && row.scope === 'expected_report' ? '예상' : row.source_table_id === 'current_economics' ? '기준안' : '사업 현황';
    return { label, result: displayNumber(row.value, row.unit, row.metric ?? row.field) ?? String(row.value),
      basis, reference_date: row.reference_date ?? row.observation_date ?? row.source_date };
  });
  const summaryChecks = rows('priority_checks').slice(0, 5).map(row => {
    const inputs = Array.isArray(row.display_missing_inputs) ? row.display_missing_inputs.filter(value => typeof value === 'string' && value !== '세부 자료 확인') : [];
    const reason = economyReason(row);
    return { label: row.display_label ?? row.label ?? row.display_action,
      check: [row.display_action, reason, inputs.length ? inputs.join(', ') : undefined].filter(Boolean).join(' · '),
      scope: row.display_scope === '현재 검토 조건(기준안)' ? '기준안' : row.display_scope };
  });
  const summaryLimits = [...new Set(rows('review_limitations').map(economyReason).filter((value): value is string => !!value))];
  const missingCore = ['revenue', 'cost_before_finance', 'finance_cost'].filter(key => numeric(metric(key)?.value) === undefined);
  const coreNames: Record<string, string> = { revenue: '일반분양 수입', cost_before_finance: '공사비', finance_cost: '금융비용' };
  const summaryConclusion = [
    summaryFacts.some(row => row.basis === '참고') ? '비교 사례에 기반한 참고 수치가 확보되었습니다.' : undefined,
    missingCore.length ? missingCore.map(key => coreNames[key]).join('·') + ' 미산정' :
      (expected ? '예상 부분 사업수지 산정 완료' : '부분 사업수지 산정 완료') + ' · 전체 사업이익과 구분',
    summaryFacts.some(row => row.basis === '미채택 대안') ? '검토 대안의 산정값은 기준안에 반영되지 않았습니다.' : undefined,
  ].filter(Boolean).join(' ');
  const riskChecks = rows('risk_assumptions').map(row => {
    const messages: Record<string, string> = {
      'Comparable benchmark reference; confirm contract scope and date.': '계약 공사비의 적용 범위와 기준일 확인',
      'Verify that construction-duration definitions and dates match.': '공사기간의 정의 및 일정 확인',
      'Total GFA, FAR GFA and allocations are distinct.': '총연면적·용적률 산입 면적·세대 배정 구분 확인',
      'Check official plan edition and scope.': '공식 개발계획의 판본 및 범위 확인',
      'Reference notice maxima are neither actual contract prices nor demand forecasts.': '공고 최고가와 실제 계약가격 구분',
      'Interest effects require eligible balance, period and rate basis.': '차입잔액·기간·금리 확인',
      'Confirm area, VAT and separation of finance costs.': '공사비 산정 면적·부가세·금융비 포함 여부 확인',
    };
    return { label: row.display_label ?? row.label, scope: row.display_scope,
      check: economyReason(row) ?? (typeof row.reason === 'string' ? messages[row.reason] : undefined) };
  }).filter(row => row.check);
  const riskGaps = rows('risk_metric_gaps').map(row => {
    const inputs = Array.isArray(row.display_missing_inputs) ? row.display_missing_inputs.filter(value =>
      typeof value === 'string' && value !== '세부 자료 확인') : [];
    return { label: row.display_label ?? row.label, scope: row.display_scope,
      check: [economyReason(row), inputs.length ? inputs.join(', ') : undefined].filter(Boolean).join(' · ') };
  }).filter(row => row.check);
  const riskFollowups = [...new Map([...riskChecks, ...riskGaps].map(row =>
    [JSON.stringify([row.label, row.scope, row.check]), row])).values()];
  const association = table('association_burden');
  const hasAssociationComparison = association?.rows.some(row => ['supported', 'partial'].includes(String(row.status))) ?? false;
  const comparison = table('bilateral_economics');
  const comparisonGroups = new Map<unknown, AxTable['rows']>();
  for (const row of comparison?.rows ?? []) {
    const key = row.alternative_id ?? row.alternative_title;
    comparisonGroups.set(key, [...(comparisonGroups.get(key) ?? []), row]);
  }
  const comparisonMetrics = ['revenue', 'cost_before_finance', 'finance_cost', 'scoped_margin_after_finance',
    'maximum_cash_deficit', 'construction_and_financing_cost_coverage_ratio'];
  const population = details.find(item => item.id === 'contract_benchmark_population');
  const development = table('development_conditions');
  const alternatives = development?.rows.filter(row => row.scope === 'unadopted_preliminary_candidate') ?? [];
  const developmentFields = ['total_units', 'general_sale_units', 'legal_site_area_m2', 'total_gfa_m2',
    'mathematical_far_percent', 'bcr_percent'];
  const developmentLabel = (key: string) => String(current(key)?.display_label ?? ({
    total_units: '총세대수', general_sale_units: '일반분양 세대수', legal_site_area_m2: '법정 대지면적',
    total_gfa_m2: '총연면적', mathematical_far_percent: '산술 용적률', bcr_percent: '건폐율',
  } as Record<string, string>)[key] ?? key);
  const developmentDate = (row?: AxTable['rows'][number]) =>
    row?.reference_date ?? row?.observation_date ?? row?.source_date;
  const developmentReason = (row?: AxTable['rows'][number]) => {
    const reason = row?.display_reason;
    return typeof reason === 'string' && !['상세 근거 및 산정 제한 확인 필요', '상세 근거에서 산정 제한 확인 필요'].includes(reason) ? reason : undefined;
  };
  const developmentValue = (label: string, row?: AxTable['rows'][number]) => {
    const value = indicator(label, row, true).value;
    const reason = developmentReason(row);
    return row?.scope === 'expected_report' ? value : [value, reason].filter(Boolean).join(' · ');
  };
  const period = Array.isArray(market?.period) ? market.period.join(' ~ ') : undefined;
  const macro = table('macro_reference');
  const appliedRate = field('expected_financing_rate', 'applied_financing_rate');
  const pfObservations = rows('pf_rates').map(row => {
    const item = row.observation as Record<string, unknown> | undefined;
    const value = item?.unit === 'percent' && !row.conflicting ? numeric(item.value) : undefined;
    return { ...row, display_label: '공시 PF 금리 후보', value, unit: 'annual_percent',
      status: 'reference_only', display_status: row.conflicting ? '상충 자료' : row.superseded ? '정정 공시 확인 필요' : value === undefined ? '미확인' : '참고',
      reference_date: item?.as_of_date, source_url: row.disclosure_url,
      original_evidence: JSON.stringify(row) };
  });
  const pfReferences = pfObservations.filter(row => row.display_status === '참고' && row.value !== undefined);
  const pfColumns = [{ key: 'value', label: '금리' }, { key: 'reference_date', label: '기준일' },
    { key: 'display_status', label: '확인 상태' }, { key: 'source_url', label: '출처' }];
  return <>
    {section.id === 'profile' && <>
      <FactGrid items={[
        profile('사업명', 'project_name', 'name', '구역명칭'), profile('소재지', 'address', '위치', '소재지', '주소', '지번주소', '사업지 주소', '대표주소'),
        profile('사업 유형', 'project_type', '사업유형'), profile('추진 단계', 'project_stage', 'stage', '추진단계', '현 사업추진단계'),
        staleItem(indicator(String(current('legal_site_area_m2')?.display_label ?? '법정 대지면적'), current('legal_site_area_m2'), true), 'development'),
        staleItem(indicator('총연면적', current('total_gfa_m2'), true), 'development'),
        profile('자료 기준일', 'reference_date'), profile('시군구', 'district', '시군구'),
      ]} />
      <h4>핵심 사업 지표</h4>
      <KpiGrid items={[staleItem(units, total === current('total_units') ? 'development' : 'profile'),
        staleItem(general, 'development'), ...[cost, revenue, balance, shortfall].map(item => staleItem(item, 'economics'))]} />
    </>}
    {section.id === 'market' && <><FactGrid items={marketStats} />
      {marketRange.length > 0 && <MarketRange items={marketRange} />}
      {(period || market?.display_status || market?.display_reason) && <p className="cv-small">
        {[period, market?.display_status, market?.display_reason].filter(Boolean).join(' · ')}
      </p>}</>}
    {section.id === 'contracts' && <>
      <FactGrid items={[
        contractIndicator('참고 공사비 단가', 'unit_rate_p50_krw_m2'),
        contractIndicator('참고 공사기간', 'base_months_p50'),
      ]} />
      {!['contract_benchmark_cohort', 'contract_history', 'contract_cost_cases'].some(id => rows(id).length) &&
        !notices.length && <p className="cv-small">표시할 개별 비교 사례가 없습니다.</p>}
    </>}
    {section.id === 'development' && (development && alternatives.some(row => row.value != null) ? renderTable({
      ...development,
      id: 'development_comparison_summary',
      title: '개발계획 비교',
      note: undefined,
      display_status: undefined,
      display_reason: undefined,
      display_columns: [
        { key: 'label', label: '항목' },
        { key: 'baseline_value', label: '기준안' },
        { key: 'baseline_date', label: '기준안 기준일' },
        { key: 'alternative_value', label: '검토 대안' },
        { key: 'alternative_date', label: '대안 기준일' },
      ],
      rows: developmentFields.map(key => {
        const baseline = current(key);
        const alternative = alternatives.find(row => row.field === key);
        const label = developmentLabel(key);
        return {
          label,
          baseline_value: developmentValue(label, baseline),
          baseline_date: developmentDate(baseline),
          alternative_value: developmentValue(label, alternative),
          alternative_date: developmentDate(alternative),
        };
      }),
    }, true) : expected ? renderTable({
      id: 'expected_development_summary', title: '예상 개발계획',
      rows: developmentFields.map(key => ({ label: developmentLabel(key), value: developmentValue(developmentLabel(key), current(key)), reference_date: developmentDate(current(key)) })),
      display_columns: [{ key: 'label', label: '항목' }, { key: 'value', label: '값' }, { key: 'reference_date', label: '자료 기준일' }],
    }, true) : <KvRows items={developmentFields.map(key => {
      const row = current(key);
      const label = developmentLabel(key);
      const item = indicator(label, row, true);
      return { ...item, note: [developmentDate(row), developmentReason(row)].filter(Boolean).join(' · '),
        badge: undefined, tone: 'muted' as const };
    })} />)}
    {section.id === 'financing' && <><PfGrid items={[
      rate('bok_base_rate', '한국은행 기준금리'), rate('cd_91_day', 'CD 91일 시장금리'),
      ...(appliedRate ? [{ ...indicator('예상 적용 금리', appliedRate, true),
        note: [appliedRate.rate_basis, appliedRate.reference_date].filter(Boolean).join(' · ') }] : []),
    ]} />
      {pfReferences.length > 0 && renderTable({
        id: 'pf_rate_references', title: '공시 PF 금리 참고 후보', rows: pfReferences.slice(0, 2),
        display_columns: pfColumns,
      }, true)}
      {macro?.note && <p className="cv-small">실제 PF 조달금리는 사업 및 금융약정 조건에 따라 다릅니다.</p>}
      <div className="ax-excluded-row"><span className="cv-small">계산 제외</span>
        <div className="ax-scope-badges">{['IRR', 'DSCR', '대출 트랜치·워터폴 약정'].map(label =>
          <span className="cv-badge cv-b-neutral" key={label}>{label}</span>)}</div>
      </div>
    </>}
    {section.id === 'economics' && <>
      <FactGrid items={[
        economyIndicator('금융비용', 'finance_cost', '검토 조건에 따른 금융비용'),
        economyIndicator('금융비 전 부분 차액', 'scoped_margin_before_finance', '일반분양 수입 − 공사비'),
        economyIndicator('공사비·금융비 충당비율', 'construction_and_financing_cost_coverage_ratio', '일반분양 수입 ÷ (공사비 + 금융비용)'),
        economyIndicator('기말 자금잔액', 'closing_cash', '산정 기간 종료 시점의 자금잔액'),
      ]} />
      {comparisonGroups.size > 0 && <>
        <h4>경제조건 비교</h4>
        {comparison?.note && <p className="cv-small">전체 사업이익 및 시공사 이익과 구분</p>}
        {[...comparisonGroups.entries()].map(([id, group], index) => {
          const selected = comparisonMetrics.flatMap(metric => group.filter(row => row.metric === metric)).slice(0, 6);
          const shown = selected.length ? selected : group.slice(0, 6);
          return <div key={index}>
            <h4>{String(group[0].alternative_title ?? id ?? '검토용 대안').replace(/미채택 개발 대안/g, '개발 대안').replace(/\s*[·(]?\s*미채택\)?$/g, '')} (미채택)</h4>
            <ComparisonTable alternativeLabel="검토용 대안" rows={shown.map(row => {
              const delta = reportNumeric(row.delta);
              const formatted = comparisonNumber(row.delta, row.unit);
              const strong = delta !== undefined && !row.reason && (row.metric === 'scoped_margin_after_finance' || row.metric === 'maximum_cash_deficit');
              // Color only metrics whose improvement direction is clear.
              const direction = ['revenue', 'scoped_margin_before_finance', 'scoped_margin_after_finance'].includes(String(row.metric)) ? 1
                : ['cost_before_finance', 'finance_cost', 'maximum_cash_deficit'].includes(String(row.metric)) ? -1 : 0;
              return { label: row.metric === 'scoped_margin_after_finance' ? '금융비 후 부분 차액' : String(row.display_label ?? row.metric ?? '항목'),
                baseline: comparisonNumber(row.baseline, row.unit), alternative: comparisonNumber(row.alternative, row.unit),
                delta: delta !== undefined && delta > 0 ? '+' + formatted : formatted, strong,
                deltaTone: !row.reason && delta && direction ? (delta * direction > 0 ? 'positive' : 'negative') : undefined,
                definition: typeof row.display_definition === 'string' ? row.display_definition : undefined,
                note: [economyReason(row), row.stale === true ? '재확인 필요' : undefined].filter(Boolean).join(' · ') };
            })} />
          </div>;
        })}
        {!!reportChanges?.length && <div className="ax-inset-box">
          <h4>보고서 변경 범위</h4>
          <div className="ax-scope-badges">{reportChanges.map(change => <span key={change.id}
            className={'cv-badge ' + (change.status === 'updated' ? 'cv-b-brown' : change.status === 'stale' ? 'cv-b-sand' : 'cv-b-muted')}>
            {change.label} · {change.status === 'updated' ? '갱신' : change.status === 'stale' ? '재확인 필요' : '유지'}</span>)}</div>
        </div>}
      </>}
    </>}
    {section.id === 'risk' && <>
      <FactGrid items={[
        staleItem(economyIndicator('첫 자금부족 시점', 'first_shortfall_month', '최초 자금부족 발생 월'), 'economics'),
        staleItem(economyIndicator('최대 자금부족 시점', 'maximum_cash_deficit_month', '자금부족액이 가장 큰 월'), 'economics'),
      ]} />
      {[['risk_sensitivity', '민감도 분석'], ['risk_reverse', '비용 충당 조건']].map(([id, title]) => {
        const item = table(id);
        const results = item?.rows.filter(row => ['supported', 'partial', 'solved', 'all_feasible', 'infeasible'].includes(String(row.analysis_status ?? row.status ?? row.state))) ?? [];
        const reasons = [...new Set((item?.rows ?? []).map(economyReason).filter(Boolean))];
        return <div key={id} className="ax-risk-subsection">
          {item && results.length ? renderTable({
            ...item, title, rows: results, display_status: undefined, display_reason: undefined,
            note: id === 'risk_reverse' ? '비용 충당을 위한 참고 조건이며 수주 승인 기준이나 시장가격 예측은 아닙니다.' : item.note,
            display_columns: item.display_columns?.filter(column =>
              !['display_assumption_origin', 'display_reason'].includes(column.key) || (column.key === 'display_reason' && results.some(row => economyReason(row)))),
          }, true) : <><h4>{title}</h4><p className="cv-small">미산정</p></>}
          {reasons.length > 0 && <p className="cv-small">{reasons.join(' · ')}</p>}
        </div>;
      })}
      {riskFollowups.length > 0 && <div className="ax-risk-subsection">{renderTable({
        id: 'risk_followups', title: '추가 확인 사항', rows: riskFollowups,
        display_columns: [{ key: 'label', label: '항목' }, { key: 'check', label: '확인 사항' },
          ...(riskFollowups.some(row => row.scope) ? [{ key: 'scope', label: '적용 범위' }] : [])],
      }, true)}</div>}
    </>} 
    {section.id === 'summary' && <>
      {(summaryStale || interpretation?.stale) && <p className="cv-small">이전 검토 결과 포함 · 재확인 필요</p>}
      <div className="ax-final-summary">
        <h4>종합 검토</h4>
        {interpretation && !interpretation.stale && !summaryStale
          ? <p>{interpretation.conclusion.text}</p>
          : <p>{summaryConclusion}</p>}
        {summaryFacts.length > 0 && <div className="ax-risk-subsection">{renderTable({
          id: 'summary_facts', title: '주요 검토 결과', rows: summaryFacts,
          display_columns: [{ key: 'label', label: '항목' }, { key: 'result', label: '검토 결과' },
            { key: 'basis', label: '구분' }, { key: 'reference_date', label: '기준일' }],
        }, true)}</div>}
        {interpretation && !interpretation.stale && !summaryStale && interpretation.insights.length > 0 &&
          <div className="ax-risk-subsection"><h4>주요 시사점</h4><ul className="ax-bullet-list">
            {interpretation.insights.map((item, index) => <li key={index}>{item.text}</li>)}
          </ul></div>}
        <div className="ax-risk-subsection">
          {summaryChecks.length > 0 ? renderTable({
            id: 'summary_checks', title: '우선 확인 사항', rows: summaryChecks,
            display_columns: [{ key: 'label', label: '확인 대상' }, { key: 'check', label: '확인할 사항' },
              { key: 'scope', label: '적용 범위' }],
          }, true) : <><h4>우선 확인 사항</h4><p className="cv-small">등록된 우선 확인 사항 없음</p></>}
          {interpretation && !interpretation.stale && !summaryStale && interpretation.follow_up.length > 0 &&
            <ul className="ax-bullet-list">{interpretation.follow_up.map((item, index) => <li key={index}>{item.text}</li>)}</ul>}
        </div>
        {(summaryLimits.length > 0 || (interpretation && !interpretation.stale && !summaryStale && interpretation.risks.length > 0)) &&
          <div className="ax-risk-subsection"><h4>검토 한계</h4><ul className="ax-bullet-list">
            {[...new Set([...summaryLimits, ...(interpretation && !interpretation.stale && !summaryStale ? interpretation.risks.map(item => item.text) : [])])].map((item, index) => <li key={index}>{item}</li>)}
          </ul></div>}
        {interpretation && !interpretation.stale && !summaryStale && onFocusSection && <div className="ax-scope-badges">
          {[...new Set(Object.values(interpretation.evidence_map ?? {}).map(item => item.section_id))]
            .filter((id): id is string => typeof id === 'string' && id !== 'summary')
            .map(id => <button key={id} type="button" className="peak-button ax-chip-btn" onClick={() => onFocusSection(id)}>
              {report.sections.find(item => item.id === id)?.title ?? id}
            </button>)}
        </div>}
        <p className="cv-small ax-summary-boundary">검토 결과는 최종 사업 판단과 구분됩니다.</p>
      </div>
    </>}
    {section.id === 'economics' && association && !hasAssociationComparison && <div><h4>조합 사업부담 변화</h4><p className="cv-small">비교 가능한 대안 없음</p></div>}
    {visible.filter(item => item.id !== 'bilateral_economics' && (item.id !== 'association_burden' || hasAssociationComparison)).map(item => <div key={item.id}>{item.id === 'market_age_area' ? renderTable({
      ...item,
      title: '전용면적별 노후·신축 실거래가 비교',
      display_status: undefined,
      note: '거래가격 중앙값 기준 · —는 자료 부족 또는 비교 불가를 의미합니다. 감정평가액이나 미래 가치는 아닙니다.',
      rows: primaryRows(item).slice(0, primaryLimits[item.id]).map(row => ({
        ...row,
        area_range: numeric(row.area_min_m2) !== undefined && numeric(row.area_max_exclusive_m2) !== undefined
          ? `${row.area_min_m2}–${row.area_max_exclusive_m2}㎡` : '—',
      })),
      display_columns: [
        { key: 'area_range', label: '전용면적 구간' },
        { key: 'old_median_krw', label: '노후 주택' },
        { key: 'new_median_krw', label: '신축 주택' },
        { key: 'median_difference_krw', label: '가격 차이' },
        { key: 'median_difference_pct', label: '증감률' },
      ],
    }, true) : renderTable({
      ...item, title: item.id === 'market_transactions' ? item.title.replace(/\s*\(일부 조회 결과\)/g, '') : item.id === 'contract_benchmark_cohort' ? '유사 도급 사례' : item.id === 'contract_cost_cases' ? '별도 유사사업 공사비 비교' : item.id === 'association_burden' ? '조합 사업부담 변화' : item.title, rows: primaryRows(item).slice(0, primaryLimits[item.id]),
      note: item.id === 'contract_cost_cases' ? '참고 공사비 산정 표본과 별도' : item.id === 'association_burden' ? '다른 조건을 고정한 부분 부담 변화이며, 실제 분담금·전체 사업수지와는 다릅니다.' : item.note,
      display_columns: (reportPrimaryColumns(item) ?? item.display_columns?.filter(column => !evidenceColumns.test(column.key)))?.map(column => item.id === 'contract_cost_cases' && column.key === 'adj_2026_10_krw_m2' ? { ...column, label: '물가 보정 단가' } : column),
    }, true)}{item.id !== 'legal_evidence' && item.id !== 'market_transactions' && item.id !== 'market_age_area' && item.id !== 'contract_cost_cases' && item.rows.length > Math.min(primaryRows(item).length, primaryLimits[item.id]) && <p className="cv-small">
      반환된 {item.rows.length.toLocaleString('ko-KR')}건 중 {Math.min(primaryRows(item).length, primaryLimits[item.id])}건
    </p>}</div>)}
    {notices.length > 0 && <p className="cv-small">{notices.map(item =>
      [item.title, item.display_reason ?? item.display_status ?? '미확인'].join(' · ')).join(' / ')}</p>}
    {children}
    {details.length > 0 && <details>
      <summary>{population ? '전체 산정 표본 보기 (' + (population.sample_count ?? population.rows.length).toLocaleString('ko-KR') + '건)' : '상세 근거'}</summary>
      {details.map(item => <div key={item.id}>{renderTable(item.id === 'pf_rates' ? {
        ...item, rows: pfObservations,
        display_columns: [...pfColumns, ...(item.display_columns ?? []).filter(column => !pfColumns.some(pf => pf.key === column.key)),
          { key: 'original_evidence', label: '원본 근거' }],
      } : item.id === 'project_profile' ? {
        ...item,
        display_columns: item.display_columns?.filter(column => column.key !== 'evidence_status' && column.label !== '자료 유형'),
        rows: item.rows.map(row => {
          const labels: Record<string, string> = { 시도: '시도', 시군구: '시군구', 구역명칭: '사업명', 사업유형: '사업 유형', '현 사업추진단계': '추진 단계', '공급 예정 세대수': '공급 예정 세대수', 위치: '소재지', 소재지: '소재지' };
          return { ...row,
            display_label: row.display_label === '세부 자료 확인' && typeof row.field === 'string' ? labels[row.field] ?? row.display_label : row.display_label,
            display_status: row.display_status === '자료 확보' ? '확인' : row.display_status === '자료 부족 또는 미산정' ? '미확인' : row.display_status,
          };
        }),
      } : section.id === 'development' ? {
        ...item,
        display_columns: item.display_columns?.filter(column =>
          !['evidence_ids', 'evidence_refs', 'source', 'source_ref', 'source_url', 'source_version', 'snapshot_id'].includes(column.key) &&
          !['근거 식별자', '출처', '자료 판본'].includes(column.label)),
        rows: item.rows.map(row => ({
          ...row,
          display_scope: row.display_scope === '현재 검토 조건(기준안)' ? '기준안' : row.display_scope,
          display_reason: developmentReason(row),
        })),
      } : item, true)}</div>)}
    </details>}
  </>;
}
