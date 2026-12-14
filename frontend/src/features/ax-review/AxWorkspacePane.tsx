import { useEffect, useRef, useState } from 'react';
import { CashFlowChart } from '../finance/CashFlowChart';
import { RegulationTooltip } from '../screening/RegulationTooltip';
import type { AxInterpretation } from './live-contract';
import type { AxArtifactId, AxWorkspaceMode, AxWorkspaceSnapshot } from './types';

interface Props {
  workspace: AxWorkspaceSnapshot;
  mode: AxWorkspaceMode;
  highlightedArtifact: AxArtifactId | null;
  scrollTrigger: { artifactId: AxArtifactId; seq: number } | null;
  onSelectArtifact: (artifactId: AxArtifactId) => void;
  onToggleExpand: () => void;
  onCollapse: () => void;
  onActivateAlternative: () => void;
}

const TOC_ITEMS: { id: AxArtifactId; label: string }[] = [
  { id: 'profile', label: '사업지 개요' },
  { id: 'metrics', label: '핵심 지표' },
  { id: 'market', label: '분양시장' },
  { id: 'comparables', label: '도급 사례' },
  { id: 'development', label: '개발 조건' },
  { id: 'legal', label: '법규·계획' },
  { id: 'pf', label: '거시·PF' },
  { id: 'comparison', label: '대안 비교' },
  { id: 'cashflow', label: '현금흐름' },
  { id: 'summary', label: '검토 요약' },
];

export function AxWorkspaceControls({ mode, onToggleExpand, onCollapse }: Pick<Props, 'mode' | 'onToggleExpand' | 'onCollapse'>) {
  const expanded = mode === 'expanded';
  const label = expanded ? '대화 함께 보기' : '넓게 보기';
  return <div className="ax-ws-controls">
    <button type="button" className="ax-ws-icon-btn" onClick={onToggleExpand} title={label} aria-label={label} aria-pressed={expanded}>
      <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
        {expanded ? <path d="M4 9h5V4M20 15h-5v5M9 9 4 4m11 11 5 5" /> : <path d="M9 4H4v5m11 11h5v-5M4 4l6 6m10 10-6-6" />}
      </svg>
    </button>
    <button type="button" className="ax-ws-icon-btn" onClick={onCollapse} title="접기" aria-label="접기">
      <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
        <rect x="3" y="4" width="18" height="16" rx="2" /><path d="M15 4v16m-6-11 3 3-3 3" />
      </svg>
    </button>
  </div>;
}

export function AxWorkspacePane({
  workspace,
  mode,
  highlightedArtifact,
  scrollTrigger,
  onSelectArtifact,
  onToggleExpand,
  onCollapse,
  onActivateAlternative,
}: Props) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (!scrollTrigger || mode === 'closed') return;
    const id = scrollTrigger.artifactId;
    setCollapsed(prev => (prev[id] ? { ...prev, [id]: false } : prev));
    const raf = requestAnimationFrame(() => {
      const container = scrollRef.current;
      const target = container?.querySelector<HTMLElement>(`[data-artifact-id="${id}"]`);
      if (container && target) {
        const offset = target.getBoundingClientRect().top - container.getBoundingClientRect().top;
        container.scrollTo({ top: container.scrollTop + offset - 16, behavior: 'smooth' });
      }
    });
    return () => cancelAnimationFrame(raf);
  }, [scrollTrigger, mode]);

  const toggle = (id: AxArtifactId) => setCollapsed(prev => ({ ...prev, [id]: !prev[id] }));

  return (
    <section className="ax-ws-pane" aria-label="검토 작업 공간" hidden={mode === 'closed'}>
      <div className="ax-pane-head">
        <div>
          <h2>검토 결과</h2>
          <span className="cv-small">대화와 연동되는 작업 공간</span>
        </div>
        <AxWorkspaceControls mode={mode} onToggleExpand={onToggleExpand} onCollapse={onCollapse} />
      </div>

      <div className="ax-ws-toc-bar">
        <nav className="ax-ws-toc" aria-label="산출물 섹션 목차">
          {TOC_ITEMS.map(item => (
            <button
              key={item.id}
              type="button"
              className={`peak-button ax-chip-btn${highlightedArtifact === item.id ? ' is-active' : ''}`}
              onClick={() => onSelectArtifact(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>
      </div>

      <div className="ax-ws-scroll" ref={scrollRef}>
        <div className="ax-ws-stream">
          <ArtifactBlock id="profile" title="사업지 개요" subtitle={`${workspace.siteName} · ${workspace.region}`}
            badge="시연 예시" highlighted={highlightedArtifact === 'profile'} collapsed={!!collapsed.profile} onToggle={() => toggle('profile')}>
            <FactGrid items={workspace.profileFacts.map(f => ({ ...f, note: f.source }))} />
          </ArtifactBlock>

          <ArtifactBlock id="metrics" title="핵심 사업 지표"
            subtitle={workspace.alternativeActive ? '대안 A 반영 · 시연 예시 수치' : '기준안(가정) · 시연 예시 수치'}
            badge={workspace.alternativeActive ? '대안 A 비교 중' : '기준안'}
            badgeTone={workspace.alternativeActive ? 'brown' : 'neutral'}
            highlighted={highlightedArtifact === 'metrics'} collapsed={!!collapsed.metrics} onToggle={() => toggle('metrics')}>
            <KpiGrid items={workspace.metrics.map(m => ({
              label: m.label, value: workspace.alternativeActive ? m.altValue : m.baselineValue,
              note: workspace.alternativeActive ? m.deltaLabel : m.note,
              deltaTone: workspace.alternativeActive ? m.deltaTone : undefined,
            }))} />
          </ArtifactBlock>

          <ArtifactBlock id="market" title="분양시장·시세 비교"
            subtitle={`${workspace.marketRange.areaName} · ${workspace.marketRange.sampleCount}`}
            badge="시장 비교" highlighted={highlightedArtifact === 'market'} collapsed={!!collapsed.market} onToggle={() => toggle('market')}>
            <MarketRange items={[
              { kind: 'q1', label: '하위 25%', value: workspace.marketRange.q1WonPerM2 },
              { kind: 'median', label: '참고 중앙값', value: workspace.marketRange.medianWonPerM2 },
              { kind: 'assumed', label: '현재 분양가 가정', value: workspace.marketRange.assumedWonPerM2 },
              { kind: 'q3', label: '하위 75%', value: workspace.marketRange.q3WonPerM2 },
            ]} />
            <div className="ax-table-wrap">
              <table className="cv-table ax-compact-table">
                <thead><tr><th scope="col">비교 단지</th><th scope="col">거리</th><th scope="col">중위 단가</th><th scope="col">거래 표본</th></tr></thead>
                <tbody>
                  {workspace.marketRange.complexes.map(row => (
                    <tr key={row.name}><th scope="row">{row.name}</th><td>{row.distance}</td><td>{row.medianPy}</td><td>{row.recentCount}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ArtifactBlock>

          <ArtifactBlock id="comparables" title="유사 도급 사례 및 계약 근거"
            subtitle={`최근 정비사업 도급 공시 비교 (${workspace.comparables.length}건)`}
            badge={workspace.evidenceRefined ? '근거 보완됨' : '도급 비교'}
            badgeTone={workspace.evidenceRefined ? 'brown' : 'neutral'}
            highlighted={highlightedArtifact === 'comparables'} collapsed={!!collapsed.comparables} onToggle={() => toggle('comparables')}>
            <div className="ax-table-wrap">
              <table className="cv-table ax-compact-table">
                <thead><tr><th scope="col">사업지</th><th scope="col">지역</th><th scope="col">시공사</th><th scope="col">도급단가</th><th scope="col">공사기간</th><th scope="col">출처·기준</th></tr></thead>
                <tbody>
                  {workspace.comparables.map(row => (
                    <tr key={row.project} className={row.addedByRefinement ? 'is-strong' : undefined}>
                      <th scope="row">{row.project}</th><td>{row.region}</td><td>{row.contractor}</td>
                      <td>{row.unitCost}</td><td>{row.duration}</td><td>{row.sourceDate}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ArtifactBlock>

          <ArtifactBlock id="development" title="개발 조건" subtitle="면적·세대수·공사비 기준 선언"
            badge="가정 포함" highlighted={highlightedArtifact === 'development'} collapsed={!!collapsed.development} onToggle={() => toggle('development')}>
            <KvRows items={workspace.developmentConditions.map(i => ({ label: i.label, value: i.value, badge: i.status, tone: 'muted' }))} />
          </ArtifactBlock>

          <ArtifactBlock id="legal" title="법규·정비계획 근거" subtitle="공식 고시 확인 및 미확인 항목 구분"
            badge={workspace.legalEvidence.statusLabel} badgeTone="sand"
            highlighted={highlightedArtifact === 'legal'} collapsed={!!collapsed.legal} onToggle={() => toggle('legal')}>
            <p className="peak-notice ax-legal-notice" role="status">{workspace.legalEvidence.notice}</p>
            <KvRows items={workspace.legalEvidence.items.map(i => ({ label: i.label, value: i.value, badge: i.state, tone: i.tone }))} />
          </ArtifactBlock>

          <ArtifactBlock id="pf" title="거시·PF 조달 조건" subtitle="자금조달 가정과 미지원 지표 경계"
            badge="금융 가정" highlighted={highlightedArtifact === 'pf'} collapsed={!!collapsed.pf} onToggle={() => toggle('pf')}>
            <PfGrid items={workspace.pfConditions.items} />
            <div className="ax-excluded-row">
              <span>계산 제외 항목</span>
              <div>{workspace.pfConditions.excludedMetrics.map(m => <span key={m} className="cv-badge cv-b-muted">{m}</span>)}</div>
            </div>
          </ArtifactBlock>

          <ArtifactBlock id="comparison" title="경제조건 대안 비교"
            subtitle={workspace.alternativeActive ? '기준안과 대안 A 비교 (단위: 억 원)' : '기준안 요약 · 대안 시연 시 나란히 비교'}
            badge={workspace.alternativeActive ? '대안 A · 미채택' : '기준안 유지'}
            badgeTone={workspace.alternativeActive ? 'brown' : 'neutral'}
            highlighted={highlightedArtifact === 'comparison'} collapsed={!!collapsed.comparison} onToggle={() => toggle('comparison')}>
            <ComparisonTable alternativeLabel={workspace.alternativeActive ? '대안 A' : '대안 (미적용)'}
              rows={workspace.comparisonRows.map(row => ({
                ...row, alternative: workspace.alternativeActive ? row.alternative : '—',
                delta: workspace.alternativeActive ? row.delta : '—',
                deltaTone: workspace.alternativeActive ? row.deltaTone : undefined,
              }))} />
            {workspace.alternativeActive ? (
              <div className="ax-inset-box ax-scope-card">
                <div className="cv-head-row">
                  <strong>보고서 변경 범위</strong>
                  <span className="cv-small">승인 전 기존 기준안은 변경되지 않습니다.</span>
                </div>
                <div className="ax-scope-badges">
                  {workspace.changedScopes.map(s => <span key={s.label} className={`cv-badge ${s.updated ? 'cv-b-brown' : 'cv-b-muted'}`}>{s.label}</span>)}
                </div>
              </div>
            ) : (
              <div className="ax-inset-box ax-alt-cta">
                <span className="cv-small">공사비·분양가 변동 대안을 기준안과 나란히 비교할 수 있습니다.</span>
                <button type="button" className="peak-button ax-chip-btn" onClick={onActivateAlternative}>대안 A 비교 보기</button>
              </div>
            )}
          </ArtifactBlock>

          <ArtifactBlock id="cashflow" title="현금흐름 및 리스크" subtitle="월별 누적 자금수지 및 주요 가정 민감도"
            badge="자금·리스크" highlighted={highlightedArtifact === 'cashflow'} collapsed={!!collapsed.cashflow} onToggle={() => toggle('cashflow')}>
            <div className="ax-cashflow-embed">
              <CashFlowChart
                periods={workspace.alternativeActive ? workspace.cashflowAlternative : workspace.cashflowBaseline}
                reference={workspace.alternativeActive ? { label: '기준안', periods: workspace.cashflowBaseline } : undefined}
                label={workspace.alternativeActive ? '대안 A' : '기준안 (시연 예시)'}
                title="월별 누적 자금수지 (시연 예시)"
              />
            </div>
            <div className="ax-table-wrap">
              <table className="cv-table ax-compact-table">
                <thead><tr><th scope="col">민감도 요인</th><th scope="col">변동 가정</th><th scope="col">최대 월말 부족액</th><th scope="col">비고</th></tr></thead>
                <tbody>
                  {workspace.riskSensitivities.map(item => (
                    <tr key={item.factor}><th scope="row">{item.factor}</th><td>{item.change}</td><td>{item.peakShortfall}</td><td>{item.note}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
            {workspace.extraInvestigationAdded && (
              <div className="ax-extra-investigation">
                <h4>{workspace.extraInvestigation.title}</h4>
                <p className="cv-small">{workspace.extraInvestigation.summary}</p>
                <KvRows items={workspace.extraInvestigation.rows.map(r => ({ label: r.label, value: r.value, badge: r.status, tone: 'sand' }))} />
              </div>
            )}
          </ArtifactBlock>

          <ArtifactBlock id="summary" title="검토 요약 및 후속 확인" subtitle="누적 분석 정리 및 보고서 분리 원칙"
            badge="AI" highlighted={highlightedArtifact === 'summary'} collapsed={!!collapsed.summary} onToggle={() => toggle('summary')}>
            <ReviewSummary findings={workspace.summaryFindings} checks={workspace.summaryPending} />
            <div className="cv-panel ax-report-separation">
              <div>
                <strong>판단 기록은 별도로 관리합니다</strong>
                <p className="cv-small">
                  실제 사업지 판단 기록은 상단 내비게이션의 <strong>판단 기록</strong> 메뉴에서 별도로 수행합니다.
                </p>
              </div>
            </div>
          </ArtifactBlock>
        </div>
      </div>
    </section>
  );
}

// Keep the qualification in the displayed text while separating its visual weight.
export function AxDisplayValue({ value }: { value: string }) {
  const suffix = ' (예상)';
  if (!value.endsWith(suffix) || value.length === suffix.length) return <>{value}</>;
  return <>{value.slice(0, -suffix.length)}{' '}<span className="ax-expected-suffix">(예상)</span></>;
}

type Indicator = { label: string; value: string; note?: string; deltaTone?: string };

export function FactGrid({ items }: { items: Indicator[] }) {
  return <dl className={`ax-fact-grid${items.length === 2 || items.length === 4 ? ' ax-fact-grid-two' : ''}`}>{items.map(item => <div key={item.label} className="ax-inset-box ax-fact-cell">
    <dt>{item.label}</dt><dd><AxDisplayValue value={item.value} /></dd>{item.note && <small>{item.note}</small>}
  </div>)}</dl>;
}

export function KpiGrid({ items }: { items: Indicator[] }) {
  return <div className={items.length === 6 ? "ax-kpi-grid ax-kpi-grid-six" : "ax-kpi-grid"}>{items.map(item => <article key={item.label} className="ax-inset-box ax-kpi-card">
    <span className="ax-kpi-label">{item.label}</span><strong className="ax-kpi-value cv-num"><AxDisplayValue value={item.value} /></strong>
    {item.note && <span className={item.deltaTone ? 'ax-kpi-delta is-' + item.deltaTone : 'cv-small'}>{item.note}</span>}
  </article>)}</div>;
}

export function PfGrid({ items }: { items: Indicator[] }) {
  return <div className="ax-pf-grid">{items.map(item => <div key={item.label} className="ax-inset-box ax-pf-card">
    <span className="cv-small">{item.label}</span><strong><AxDisplayValue value={item.value} /></strong>{item.note && <small>{item.note}</small>}
  </div>)}</div>;
}

export function MarketRange({ items }: { items: { kind: string; label: string; value: string; position?: number }[] }) {
  const q1 = items.find(item => item.kind === 'q1')?.position;
  const q3 = items.find(item => item.kind === 'q3')?.position;
  return <div className="ax-inset-box ax-market-range">
    <div className="ax-market-track">
      <span className="ax-market-band" style={q1 === undefined || q3 === undefined
        ? undefined : { left: q1 + '%', width: (q3 - q1) + '%' }} />
      {items.map(item => <span key={item.kind} className={'ax-market-dot is-' + item.kind} title={item.label}
        style={item.position === undefined ? undefined : { left: item.position + '%' }} />)}
    </div>
    <dl className="ax-market-legend">{items.map(item => <div key={item.kind}><dt>{item.label}</dt>
      <dd className={item.kind === 'assumed' ? 'is-accent' : undefined}><AxDisplayValue value={item.value} /></dd></div>)}</dl>
  </div>;
}

export function ComparisonTable({ rows, alternativeLabel = '대안' }: {
  alternativeLabel?: string;
  rows: { label: string; baseline: string; alternative: string; delta: string; strong?: boolean; deltaTone?: string; note?: string; definition?: string }[];
}) {
  return <div className="ax-table-wrap"><table className="cv-table ax-compact-table ax-comparison-table">
    <thead><tr><th scope="col">항목</th><th scope="col">기준안</th><th scope="col">{alternativeLabel}</th><th scope="col">증감</th></tr></thead>
    <tbody>{rows.map((row, index) => <tr key={index} className={row.strong ? 'is-strong' : undefined}>
      <th scope="row"><RegulationTooltip label={row.label} description={row.definition} footnote={null} />{row.note && <div className="cv-small">{row.note}</div>}</th>
      <td><AxDisplayValue value={row.baseline} /></td><td><AxDisplayValue value={row.alternative} /></td><td className={row.deltaTone ? 'is-' + row.deltaTone : undefined}><AxDisplayValue value={row.delta} /></td>
    </tr>)}</tbody>
  </table></div>;
}

const SECTION_LABELS: Record<string, string> = {
  profile: '사업지 개요', market: '분양시장', contracts: '도급·공사비',
  development: '개발 조건', financing: '거시·PF', economics: '경제성', risk: '리스크', summary: '검토 요약',
};

export function ReviewSummary({ findings, checks, interpretation, onNavigateSection }: {
  findings: string[]; checks: string[];
  interpretation?: AxInterpretation; onNavigateSection?: (sectionId: string) => void;
}) {
  if (!interpretation) {
    return <div className="ax-summary-cols">
      {([['주요 검토 결과', findings], ['후속 확인 필요', checks]] as const).map(([label, items]) => items.length > 0 &&
        <div key={label}><h4>{label}</h4><ul className="ax-bullet-list">
          {items.map((item, index) => <li key={index}>{item}</li>)}
        </ul></div>)}
    </div>;
  }
  const refSections = onNavigateSection ? Array.from(new Set(
    Object.values(interpretation.evidence_map ?? {}).map(item => item.section_id).filter((id): id is string => !!id && id !== 'summary')
  )) : [];
  const groups = [
    ['주요 시사점', interpretation.insights],
    ['주요 리스크·한계', interpretation.risks],
    ['우선 확인', interpretation.follow_up],
  ] as const;
  return <div className="ax-interpretation-summary">
    <p>{interpretation.conclusion.text}</p>
    <div className="ax-summary-cols">
      {groups.map(([label, items]) => items.length > 0 && <div key={label}>
        <h4>{label}</h4>
        <ul className="ax-bullet-list">{items.map((item, index) => <li key={index}>{item.text}</li>)}</ul>
      </div>)}
    </div>
    {refSections.length > 0 && <div className="ax-scope-badges">
      <span className="cv-small">근거 섹션</span>
      {refSections.map(sec => <button key={sec} type="button" className="peak-button ax-chip-btn"
        onClick={() => onNavigateSection?.(sec)}>{SECTION_LABELS[sec] ?? sec}</button>)}
    </div>}
    {(findings.length > 0 || checks.length > 0) && <details>
      <summary>정량 요약 및 우선 확인 근거</summary>
      <div className="ax-summary-cols">
        {([['주요 검토 결과', findings], ['후속 확인 필요', checks]] as const).map(([label, items]) => items.length > 0 &&
          <div key={label}><h4>{label}</h4><ul className="ax-bullet-list">
            {items.map((item, index) => <li key={index}>{item}</li>)}
          </ul></div>)}
      </div>
    </details>}
  </div>;
}

export function KvRows({ items }: { items: { label: string; value: string; badge?: string; note?: string; tone: 'brown' | 'sand' | 'neutral' | 'muted' }[] }) {
  return (
    <ul className="ax-kv-list">
      {items.map(item => (
        <li key={item.label} className="ax-inset-box">
          <span className="cv-muted">{item.label}</span>
          <strong><AxDisplayValue value={item.value} /></strong>
          <span>{item.badge && <span className={`cv-badge cv-b-${item.tone}`}>{item.badge}</span>}{item.note && <small className="cv-small">{item.note}</small>}</span>
        </li>
      ))}
    </ul>
  );
}

export function ArtifactBlock({
  id, title, subtitle, badge, badgeTone = 'neutral', highlighted, collapsed, onToggle, children,
}: {
  id: string; title: string; subtitle?: string; badge?: string; badgeTone?: 'neutral' | 'brown' | 'sand';
  highlighted: boolean; collapsed: boolean; onToggle: () => void; children: React.ReactNode;
}) {
  return (
    <section
      id={`ax-artifact-${id}`}
      data-artifact-id={id}
      className={`card ax-artifact-block${highlighted ? ' is-highlighted' : ''}`}
      aria-labelledby={`ax-heading-${id}`}
    >
      <div className="ax-artifact-head">
        <div>
          <div className="ax-artifact-title-row">
            <h3 id={`ax-heading-${id}`}>{title}</h3>
            {badge === 'AI' ? (
              <span className="cv-badge" style={{ display: 'inline-flex', alignItems: 'center', gap: 4, background: '#eeebf8', color: '#6250a4', fontWeight: 500 }}>
                <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">
                  <path d="M10 2c1.2 5.2 2.8 6.8 8 8-5.2 1.2-6.8 2.8-8 8-1.2-5.2-2.8-6.8-8-8 5.2-1.2 6.8-2.8 8-8Z" />
                  <path d="M19 2c.5 2 1 2.5 3 3-2 .5-2.5 1-3 3-.5-2-1-2.5-3-3 2-.5 2.5-1 3-3Z" />
                </svg>
                AI
              </span>
            ) : badge && <span className={`cv-badge cv-b-${badgeTone}`}>{badge}</span>}
          </div>
          {subtitle && <p className="cv-small ax-artifact-sub">{subtitle}</p>}
        </div>
        <button type="button" className="peak-button ax-chip-btn" aria-expanded={!collapsed} onClick={onToggle}>
          {collapsed ? '펼치기' : '접기'}
        </button>
      </div>
      {!collapsed && <div className="ax-artifact-body">{children}</div>}
    </section>
  );
}
