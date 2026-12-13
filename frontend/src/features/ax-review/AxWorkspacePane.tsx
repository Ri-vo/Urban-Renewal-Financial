import { useEffect, useRef, useState } from 'react';
import { CashFlowChart } from '../finance/CashFlowChart';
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
  onOpenDecisionReport: () => void;
}

const TOC_ITEMS: { id: AxArtifactId; label: string; shortLabel: string }[] = [
  { id: 'profile', label: '사업지 개요', shortLabel: '사업지 개요' },
  { id: 'metrics', label: '핵심 사업 지표', shortLabel: '핵심 지표' },
  { id: 'market', label: '분양시장·시세 비교', shortLabel: '분양시장' },
  { id: 'comparables', label: '유사 도급 사례 및 계약 근거', shortLabel: '도급 사례' },
  { id: 'development', label: '개발 조건', shortLabel: '개발 조건' },
  { id: 'legal', label: '법규·정비계획 근거', shortLabel: '법규·계획' },
  { id: 'pf', label: '거시·PF 조달 조건', shortLabel: '거시·PF' },
  { id: 'comparison', label: '경제조건 대안 비교', shortLabel: '대안 비교' },
  { id: 'cashflow', label: '현금흐름 및 리스크', shortLabel: '현금흐름' },
  { id: 'summary', label: '검토 요약 및 후속 확인', shortLabel: '검토 요약' },
];

export function AxWorkspacePane({
  workspace,
  mode,
  highlightedArtifact,
  scrollTrigger,
  onSelectArtifact,
  onToggleExpand,
  onCollapse,
  onActivateAlternative,
  onOpenDecisionReport,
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
        const containerTop = container.getBoundingClientRect().top;
        const targetTop = target.getBoundingClientRect().top;
        container.scrollTo({
          top: container.scrollTop + (targetTop - containerTop) - 16,
          behavior: 'smooth',
        });
      }
    });
    return () => cancelAnimationFrame(raf);
  }, [scrollTrigger, mode]);

  function toggleSection(id: AxArtifactId) {
    setCollapsed(prev => ({ ...prev, [id]: !prev[id] }));
  }

  return (
    <section
      className="ax-ws-pane"
      aria-label="검토 작업 공간"
      hidden={mode === 'closed'}
    >
      <div className="ax-pane-head">
        <div>
          <h2>검토 결과</h2>
          <span className="ax-pane-meta">대화와 연동되는 작업 공간</span>
        </div>
        <div className="ax-ws-controls">
          <button type="button" className="ax-subtle-btn" onClick={onToggleExpand}>
            {mode === 'expanded' ? '← 대화 함께 보기' : '넓게 보기'}
          </button>
          <button type="button" className="ax-subtle-btn" onClick={onCollapse}>
            접기
          </button>
        </div>
      </div>

      <div className="ax-ws-toc-bar">
        <nav className="ax-ws-toc" aria-label="산출물 섹션 목차">
          {TOC_ITEMS.map(item => (
            <button
              key={item.id}
              type="button"
              className={`ax-toc-pill${highlightedArtifact === item.id ? ' is-active' : ''}`}
              onClick={() => onSelectArtifact(item.id)}
            >
              {item.shortLabel}
            </button>
          ))}
        </nav>
        <button
          type="button"
          className="ax-report-link"
          onClick={onOpenDecisionReport}
        >
          ▤ 전체 보고서
        </button>
      </div>

      <div className="ax-ws-scroll" ref={scrollRef}>
        <div className="ax-ws-stream">
          {/* 1. 사업지 개요 */}
          <ArtifactBlock
            id="profile"
            title="사업지 개요"
            subtitle={`${workspace.siteName} · ${workspace.region}`}
            badge="기본 정보"
            highlighted={highlightedArtifact === 'profile'}
            collapsed={!!collapsed.profile}
            onToggle={() => toggleSection('profile')}
          >
            <dl className="ax-fact-grid">
              {workspace.profileFacts.map(fact => (
                <div key={fact.label} className="ax-fact-cell">
                  <dt>{fact.label}</dt>
                  <dd>{fact.value}</dd>
                  <small>{fact.source}</small>
                </div>
              ))}
            </dl>
          </ArtifactBlock>

          {/* 2. 핵심 사업 지표 */}
          <ArtifactBlock
            id="metrics"
            title="핵심 사업 지표"
            subtitle={
              workspace.alternativeActive
                ? '대안 A 반영 기준 · #427 양식의 시연 예시 수치'
                : '기준안(가정) · #427 양식의 시연 예시 수치'
            }
            badge={workspace.alternativeActive ? '대안 A 비교 중' : '기준안'}
            badgeTone={workspace.alternativeActive ? 'brown' : 'neutral'}
            highlighted={highlightedArtifact === 'metrics'}
            collapsed={!!collapsed.metrics}
            onToggle={() => toggleSection('metrics')}
          >
            <div className="ax-kpi-grid">
              {workspace.metrics.map(metric => (
                <article key={metric.label} className="ax-kpi-card">
                  <span className="ax-kpi-label">{metric.label}</span>
                  <strong className="ax-kpi-value cv-num">
                    {workspace.alternativeActive ? metric.altValue : metric.baselineValue}
                  </strong>
                  {workspace.alternativeActive && metric.deltaLabel ? (
                    <span className={`ax-kpi-delta is-${metric.deltaTone ?? 'neutral'}`}>
                      {metric.deltaLabel}
                    </span>
                  ) : (
                    <span className="ax-kpi-note">{metric.note}</span>
                  )}
                </article>
              ))}
            </div>
          </ArtifactBlock>

          {/* 3. 분양시장·시세 비교 */}
          <ArtifactBlock
            id="market"
            title="분양시장·시세 비교"
            subtitle={`${workspace.marketRange.areaName} · ${workspace.marketRange.sampleCount}`}
            badge="시장 비교"
            highlighted={highlightedArtifact === 'market'}
            collapsed={!!collapsed.market}
            onToggle={() => toggleSection('market')}
          >
            <div className="ax-market-range">
              <div className="ax-market-track-wrap">
                <div className="ax-market-track">
                  <span className="ax-market-band" />
                  <span className="ax-market-dot is-q1" title="하단 25%" />
                  <span className="ax-market-dot is-median" title="중앙값" />
                  <span className="ax-market-dot is-assumed" title="현재 분양가 가정" />
                  <span className="ax-market-dot is-q3" title="상단 75%" />
                </div>
                <dl className="ax-market-legend">
                  <div>
                    <dt>하단 (Q1)</dt>
                    <dd>{workspace.marketRange.q1WonPerM2}</dd>
                  </div>
                  <div>
                    <dt>참고 중앙값</dt>
                    <dd>{workspace.marketRange.medianWonPerM2}</dd>
                  </div>
                  <div>
                    <dt>현재 분양가 가정</dt>
                    <dd className="is-accent">{workspace.marketRange.assumedWonPerM2}</dd>
                  </div>
                  <div>
                    <dt>상단 (Q3)</dt>
                    <dd>{workspace.marketRange.q3WonPerM2}</dd>
                  </div>
                </dl>
              </div>
            </div>
            <div className="ax-table-wrap">
              <table className="ax-table">
                <thead>
                  <tr>
                    <th scope="col">비교 단지</th>
                    <th scope="col">거리</th>
                    <th scope="col">중위 단가</th>
                    <th scope="col">거래 표본</th>
                  </tr>
                </thead>
                <tbody>
                  {workspace.marketRange.complexes.map(row => (
                    <tr key={row.name}>
                      <th scope="row">{row.name}</th>
                      <td>{row.distance}</td>
                      <td className="cv-num">{row.medianPy}</td>
                      <td className="cv-num">{row.recentCount}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ArtifactBlock>

          {/* 4. 유사 도급 사례 및 계약 근거 */}
          <ArtifactBlock
            id="comparables"
            title="유사 도급 사례 및 계약 근거"
            subtitle={`최근 정비사업 도급 공시 비교 (${workspace.comparables.length}건)`}
            badge={workspace.evidenceRefined ? '근거 보완됨' : '도급 비교'}
            badgeTone={workspace.evidenceRefined ? 'brown' : 'neutral'}
            highlighted={highlightedArtifact === 'comparables'}
            collapsed={!!collapsed.comparables}
            onToggle={() => toggleSection('comparables')}
          >
            <div className="ax-table-wrap">
              <table className="ax-table">
                <thead>
                  <tr>
                    <th scope="col">사업지</th>
                    <th scope="col">지역</th>
                    <th scope="col">시공사</th>
                    <th scope="col">도급단가</th>
                    <th scope="col">공사기간</th>
                    <th scope="col">출처·기준</th>
                  </tr>
                </thead>
                <tbody>
                  {workspace.comparables.map(row => (
                    <tr key={row.project} className={row.addedByRefinement ? 'is-refined-row' : undefined}>
                      <th scope="row">{row.project}</th>
                      <td>{row.region}</td>
                      <td>{row.contractor}</td>
                      <td className="cv-num">{row.unitCost}</td>
                      <td className="cv-num">{row.duration}</td>
                      <td>{row.sourceDate}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ArtifactBlock>

          {/* 5. 개발 조건 */}
          <ArtifactBlock
            id="development"
            title="개발 조건"
            subtitle="면적·세대수·공사비 기준 선언"
            badge="가정 포함"
            highlighted={highlightedArtifact === 'development'}
            collapsed={!!collapsed.development}
            onToggle={() => toggleSection('development')}
          >
            <ul className="ax-kv-list">
              {workspace.developmentConditions.map(item => (
                <li key={item.label}>
                  <span>{item.label}</span>
                  <strong className="cv-num">{item.value}</strong>
                  <span className="cv-badge cv-b-muted">{item.status}</span>
                </li>
              ))}
            </ul>
          </ArtifactBlock>

          {/* 6. 법규·정비계획 근거 */}
          <ArtifactBlock
            id="legal"
            title="법규·정비계획 근거"
            subtitle="공식 고시 확인 및 미확인 항목 구분"
            badge={workspace.legalEvidence.statusLabel}
            badgeTone="sand"
            highlighted={highlightedArtifact === 'legal'}
            collapsed={!!collapsed.legal}
            onToggle={() => toggleSection('legal')}
          >
            <p className="ax-legal-notice" role="status">
              {workspace.legalEvidence.notice}
            </p>
            <ul className="ax-kv-list">
              {workspace.legalEvidence.items.map(item => (
                <li key={item.label}>
                  <span>{item.label}</span>
                  <strong>{item.value}</strong>
                  <span
                    className={`cv-badge ${
                      item.state === '확인'
                        ? 'cv-b-brown'
                        : item.state === '법적 판단 비활성' || item.state === '미확인'
                          ? 'cv-b-sand'
                          : 'cv-b-neutral'
                    }`}
                  >
                    {item.state}
                  </span>
                </li>
              ))}
            </ul>
          </ArtifactBlock>

          {/* 7. 거시·PF 조달 조건 */}
          <ArtifactBlock
            id="pf"
            title="거시·PF 조달 조건"
            subtitle="자금조달 가정과 미지원 지표 경계"
            badge="금융 가정"
            highlighted={highlightedArtifact === 'pf'}
            collapsed={!!collapsed.pf}
            onToggle={() => toggleSection('pf')}
          >
            <div className="ax-pf-grid">
              {workspace.pfConditions.items.map(item => (
                <div key={item.label} className="ax-pf-card">
                  <span>{item.label}</span>
                  <strong>{item.value}</strong>
                  <small>{item.note}</small>
                </div>
              ))}
            </div>
            <div className="ax-excluded-row">
              <span>계산 제외 항목</span>
              <div>
                {workspace.pfConditions.excludedMetrics.map(metric => (
                  <span key={metric} className="cv-badge cv-b-muted">
                    {metric}
                  </span>
                ))}
              </div>
            </div>
          </ArtifactBlock>

          {/* 8. 경제조건 대안 비교 */}
          <ArtifactBlock
            id="comparison"
            title="경제조건 대안 비교"
            subtitle={
              workspace.alternativeActive
                ? '기준안과 대안 A의 조건별 비교 (단위: 억 원)'
                : '기준안 수치 요약 · 대안 조건 입력 시 나란히 비교합니다'
            }
            badge={workspace.alternativeActive ? '대안 A · 미채택' : '기준안 유지'}
            badgeTone={workspace.alternativeActive ? 'brown' : 'neutral'}
            highlighted={highlightedArtifact === 'comparison'}
            collapsed={!!collapsed.comparison}
            onToggle={() => toggleSection('comparison')}
          >
            <div className="ax-table-wrap">
              <table className="ax-table ax-comparison-table">
                <thead>
                  <tr>
                    <th scope="col">항목</th>
                    <th scope="col">기준안</th>
                    <th scope="col">{workspace.alternativeActive ? '대안 A' : '대안 (미적용)'}</th>
                    <th scope="col">증감</th>
                  </tr>
                </thead>
                <tbody>
                  {workspace.comparisonRows.map(row => (
                    <tr key={row.label} className={row.strong ? 'is-strong-row' : undefined}>
                      <th scope="row">{row.label}</th>
                      <td className="cv-num">{row.baseline}</td>
                      <td className="cv-num">
                        {workspace.alternativeActive ? row.alternative : '—'}
                      </td>
                      <td className={`cv-num ${workspace.alternativeActive ? `is-${row.deltaTone ?? 'neutral'}` : ''}`}>
                        {workspace.alternativeActive ? row.delta : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {workspace.alternativeActive ? (
              <div className="ax-scope-card">
                <div className="ax-scope-head">
                  <strong>보고서 변경 범위</strong>
                  <span>자금·위험: 실제 종속 결과에 따름 · 승인 전 기존 기준안은 변경되지 않습니다.</span>
                </div>
                <div className="ax-scope-badges">
                  {workspace.changedScopes.map(scope => (
                    <span
                      key={scope.label}
                      className={`cv-badge ${scope.updated ? 'cv-b-brown' : 'cv-b-muted'}`}
                    >
                      {scope.label}
                    </span>
                  ))}
                </div>
              </div>
            ) : (
              <div className="ax-alt-cta">
                <span>공사비나 분양가 조건을 바꾼 대안을 기준안과 바로 비교할 수 있습니다.</span>
                <button type="button" className="peak-button" onClick={onActivateAlternative}>
                  대안 A 비교 예시 보기
                </button>
              </div>
            )}
          </ArtifactBlock>

          {/* 9. 현금흐름 및 리스크 */}
          <ArtifactBlock
            id="cashflow"
            title="현금흐름 및 리스크"
            subtitle="월별 누적 자금수지 및 주요 가정 민감도"
            badge="자금·리스크"
            highlighted={highlightedArtifact === 'cashflow'}
            collapsed={!!collapsed.cashflow}
            onToggle={() => toggleSection('cashflow')}
          >
            <div className="ax-cashflow-embed">
              <CashFlowChart
                periods={
                  workspace.alternativeActive
                    ? workspace.cashflowAlternative
                    : workspace.cashflowBaseline
                }
                reference={
                  workspace.alternativeActive
                    ? { label: '기준안', periods: workspace.cashflowBaseline }
                    : undefined
                }
                label={workspace.alternativeActive ? '대안 A' : '기준안 (시연 예시)'}
                title="월별 누적 자금수지 (시연 예시)"
              />
            </div>

            <div className="ax-table-wrap">
              <table className="ax-table">
                <thead>
                  <tr>
                    <th scope="col">민감도 요인</th>
                    <th scope="col">변동 가정</th>
                    <th scope="col">최대 월말 부족액</th>
                    <th scope="col">비고</th>
                  </tr>
                </thead>
                <tbody>
                  {workspace.riskSensitivities.map(item => (
                    <tr key={item.factor}>
                      <th scope="row">{item.factor}</th>
                      <td>{item.change}</td>
                      <td className="cv-num">{item.peakShortfall}</td>
                      <td>{item.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {workspace.extraInvestigations.map(extra => (
              <div key={extra.id} className="ax-extra-investigation">
                <h4>{extra.title}</h4>
                <p>{extra.summary}</p>
                <ul className="ax-kv-list">
                  {extra.rows.map(row => (
                    <li key={row.label}>
                      <span>{row.label}</span>
                      <strong>{row.value}</strong>
                      <small>{row.note}</small>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </ArtifactBlock>

          {/* 10. 검토 요약 및 후속 확인 */}
          <ArtifactBlock
            id="summary"
            title="검토 요약 및 후속 확인"
            subtitle="누적 분석 정리 및 공식 판단 보고서 분리 안내"
            badge="요약"
            highlighted={highlightedArtifact === 'summary'}
            collapsed={!!collapsed.summary}
            onToggle={() => toggleSection('summary')}
          >
            <div className="ax-summary-cols">
              <div>
                <h4>주요 검토 결과</h4>
                <ul className="ax-bullet-list">
                  {workspace.summaryFindings.map(item => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h4>후속 확인 필요</h4>
                <ul className="ax-bullet-list">
                  {workspace.summaryPending.map(item => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>

            <div className="ax-report-separation">
              <div>
                <strong>작업 공간과 판단 보고서는 분리되어 있습니다</strong>
                <p>
                  이 화면은 자연어 질의에 따라 근거와 대안을 누적 탐색하는 작업 공간입니다. 공식 판단과 메모를 저장하거나 투자검토 엑셀 보고서를 내보내려면 판단 보고서를 이용하세요.
                </p>
              </div>
              <button
                type="button"
                className="peak-button peak-button--primary"
                onClick={onOpenDecisionReport}
              >
                판단 보고서로 이동 →
              </button>
            </div>
          </ArtifactBlock>
        </div>
      </div>
    </section>
  );
}

function ArtifactBlock({
  id,
  title,
  subtitle,
  badge,
  badgeTone = 'neutral',
  highlighted,
  collapsed,
  onToggle,
  children,
}: {
  id: AxArtifactId;
  title: string;
  subtitle: string;
  badge: string;
  badgeTone?: 'neutral' | 'brown' | 'sand';
  highlighted: boolean;
  collapsed: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}) {
  const badgeClass =
    badgeTone === 'brown' ? 'cv-b-brown' : badgeTone === 'sand' ? 'cv-b-sand' : 'cv-b-neutral';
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
            <span className={`cv-badge ${badgeClass}`}>{badge}</span>
          </div>
          <p className="ax-artifact-sub">{subtitle}</p>
        </div>
        <button
          type="button"
          className="ax-collapse-btn"
          aria-expanded={!collapsed}
          onClick={onToggle}
        >
          {collapsed ? '펼치기' : '접기'}
        </button>
      </div>
      {!collapsed && <div className="ax-artifact-body">{children}</div>}
    </section>
  );
}
