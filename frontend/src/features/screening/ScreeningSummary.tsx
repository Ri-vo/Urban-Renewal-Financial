import type { Session } from '../../contracts';
import { StageStepper } from '../site-selection/RedevelopmentStage';
import { EvidenceReader } from '../evidence/EvidenceReader';
import { reviewState } from '../../state';
import { ClaimBoundary } from './ClaimBoundary';
import { RegulationTooltip } from './RegulationTooltip';
import { regulationLayerDescription, regulationMatchDescription } from './regulation-glossary';
import { buildScreeningModel, formatDotDate, summarizeScreeningDocuments, type ScreeningRatioSummaryItem } from './screening-presentation';

function RatioCard({ item }: { item: ScreeningRatioSummaryItem }) {
  return (
    <div className={`cv-screening-ratio-item${item.status === 'conflict_unresolved' || item.status === 'conflict_with_verified' || item.status === 'binding_conflict' || item.discrepancyNote ? ' has-warning' : ''}`}>
      <span className="cv-screening-ratio-label">{item.label}</span>
      {item.publishedPercent != null ? (
        <>
          <strong className="cv-screening-ratio-value cv-num">{item.publishedPercent}%</strong>
          <p className="cv-screening-ratio-meta">
            {item.referenceDateText}
            {item.applicabilityText && <> · {item.applicabilityText}</>}
          </p>
          {item.historicalNote && <p className="cv-screening-ratio-sub">{item.historicalNote}</p>}
          {item.limitNote && <p className="cv-screening-ratio-sub">{item.limitNote}</p>}
          {item.discrepancyNote && (
            <p className="cv-screening-warning" role="status">{item.discrepancyNote}</p>
          )}
          {item.conflictSummary && (
            <p className="cv-screening-warning" role="status">
              일부 고시 판본·수치 충돌 확인 ({item.conflictSummary})
            </p>
          )}
        </>
      ) : item.registryFallback ? (
        <>
          <strong className="cv-screening-ratio-value cv-num">{item.registryFallback.percent}%</strong>
          <p className="cv-screening-ratio-meta">{item.registryFallback.note}</p>
        </>
      ) : (
        <>
          <p className="cv-screening-ratio-empty">{item.applicabilityText ?? '확인 가능한 고시 수치 없음'}</p>
          {item.conflictSummary && (
            <p className="cv-screening-warning" role="status">충돌 대상: {item.conflictSummary}</p>
          )}
        </>
      )}
    </div>
  );
}

export function CandidateSummary({ session }: { session: Session | null }) {
  if (!session) return <ClaimBoundary session={null} />;

  const model = buildScreeningModel(session);
  const { permitted, gateNotice, context, regulations, ratios, documents, requirements } = model;

  // Collapse only the identical, explicitly location-missing state; preserve mixed, failed and conflicting results.
  const regulatory = permitted && regulations && !regulations.conflict ? reviewState.regulatoryEvaluations(session) : null;
  const spatialLayers = regulatory?.state === 'bound' ? Object.values(regulatory.evaluations.spatial) : [];
  const allLocationMissing = spatialLayers.length === 4 && spatialLayers.every(layer =>
    layer.status === 'missing_evidence' && layer.reasons.includes('location_missing')
    && layer.reasons.every(reason => reason === 'location_missing' || reason === 'project_extent_unverified' || reason === 'query_coverage_unverified')
    && layer.queries.every(query => query.status === 'missing_evidence' && query.matches.length === 0 && !query.pnu && !query.dataset_edition && !query.references.length
      && query.reasons.every(reason => reason === 'location_missing' || reason === 'project_extent_unverified' || reason === 'query_coverage_unverified')));
  const bothRatiosMissing = permitted && ratios?.BCR.status === 'missing' && ratios.FAR.status === 'missing';

  const laterChangeWarning = ratios
    ? (ratios.BCR.laterChangeNote ?? ratios.FAR.laterChangeNote)
    : null;

  return (
    <div className="cv-screening-overview">
      {/* 1. Project context and unified evidence access */}
      <section className="cv-surface cv-screening-card cv-screening-project" aria-label="사업지 개요 및 근거 열람">
        <div className="cv-screening-project-head">
          <div className="cv-screening-project-title">
            <h3>{context.siteName ?? (permitted ? '사업지 정보 확인' : '사업지 근거 열람 제한')}</h3>
            <span
              className="cv-axis-status"
              data-tone={
                context.officialIdentity.status === 'verified' ? 'recorded'
                  : context.officialIdentity.status === 'conflict' ? 'review'
                  : 'neutral'
              }
            >
              {context.officialIdentity.label}
              {context.officialIdentity.officialId && (
                <> · {context.officialIdentity.url
                  ? <a href={context.officialIdentity.url} target="_blank" rel="noopener noreferrer">{context.officialIdentity.officialId}</a>
                  : context.officialIdentity.officialId}</>
              )}
            </span>
          </div>
          <div className="cv-screening-project-actions">
            <EvidenceReader session={session} entry="screening" />
          </div>
        </div>

        {!permitted && gateNotice && (
          <p className="cv-screening-gate-notice" role="status">{gateNotice}</p>
        )}

        {permitted && context.attributes.length > 0 && (
          <dl className="cv-screening-facts">
            {context.attributes.map(attr => (
              <div key={attr.label}>
                <dt>{attr.label}</dt>
                <dd>{attr.value}</dd>
              </div>
            ))}
          </dl>
        )}
        {permitted && <StageStepper raw={context.stage} />}
      </section>

      {/* 2 & 3. Land-use regulations and BCR/FAR */}
      {(regulations || ratios) && (
        <div className="cv-screening-grid-two">
          {regulations && (
            <section className="cv-surface cv-screening-card" aria-labelledby="screening-regulatory">
              <div className="cv-screening-card-head">
                <h3 id="screening-regulatory">토지이용 규제</h3>
              </div>

              {regulations.conflict && regulations.conflictNotice && (
                <p className="peak-notice peak-error" role="status">{regulations.conflictNotice}</p>
              )}

              {!regulations.conflict && regulations.sharedScopeNotice && (
                <p className="cv-screening-scope-note">{regulations.sharedScopeNotice}</p>
              )}

              {allLocationMissing ? (
                <p className="cv-small">{regulations.rows.map(row => row.label).join(' · ')}</p>
              ) : <>
                <table className="cv-table cv-screening-reg-table" aria-label="토지이용 규제 요약">
                  <thead>
                    <tr>
                      <th scope="col">항목</th>
                      <th scope="col">조회 결과</th>
                    </tr>
                  </thead>
                  <tbody>
                    {regulations.rows.map(row => (
                      <tr key={row.key}>
                        <th scope="row"><RegulationTooltip label={row.label} description={regulationLayerDescription(row.key)} /></th>
                        <td>
                          <span className="cv-screening-reg-result" data-tone={row.tone}>
                            {row.matchLabels?.length ? <>
                              {row.matchLabels.map((label, index) => <span key={`${index}:${label}`}>
                                {index > 0 && ' · '}
                                <RegulationTooltip label={label} description={regulationMatchDescription(row.key, label)} />
                              </span>)}
                              {row.partialMatch && ' (일부 범위만 확인됨)'}
                            </> : row.resultText}
                          </span>
                          {row.qualifier && <span className="cv-screening-reg-qualifier">{row.qualifier}</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>

                <div className="cv-screening-card-foot">
                  <span className="cv-small">
                    {regulations.sources.length > 0
                      ? regulations.sources.join(' · ')
                      : permitted ? '조회 출처 미확인' : '표시 제한'}
                  </span>
                  <span className="cv-small">현재 법적 적용 여부는 별도 확인 필요</span>
                </div>
              </>}
            </section>
          )}

          {ratios && (
            <section className="cv-surface cv-screening-card" aria-labelledby="screening-ratios">
              <div className="cv-screening-card-head">
                <h3 id="screening-ratios">건폐율 · 용적률</h3>
              </div>

              {ratios.hasBindingConflict ? (
                <p className="peak-notice peak-error" role="status">
                  사업지 또는 자료 판본 불일치로 인가 고시 비율을 표시하지 않습니다.
                </p>
              ) : (
                <>
                  {bothRatiosMissing ? (
                    <p className="cv-screening-ratio-empty">확인 가능한 인가·고시 수치가 없습니다.</p>
                  ) : (
                    <div className="cv-screening-ratios">
                      <RatioCard item={ratios.BCR} />
                      <RatioCard item={ratios.FAR} />
                    </div>
                  )}
                  {laterChangeWarning && (
                    <p className="cv-note-sand cv-screening-later-change" role="status">
                      {laterChangeWarning}
                    </p>
                  )}
                </>
              )}
            </section>
          )}
        </div>
      )}

      {/* 4 & 5. Major available documents and material outstanding verification requirements */}
      <section className="cv-screening-materials" aria-label="확보 자료 및 확인 사항">
        <section className="cv-surface cv-screening-card" aria-labelledby="screening-documents">
          <div className="cv-screening-card-head">
            <h3 id="screening-documents">주요 확보 자료</h3>
          </div>
          {documents.length > 0 ? (
            <ul className="cv-screening-documents">
              {summarizeScreeningDocuments(documents).map(doc => (
                <li key={doc.title}>
                  <strong>{doc.title}</strong>
                  <span className="cv-screening-doc-meta">
                    {doc.referenceDate
                      ? <time dateTime={doc.referenceDate}>{formatDotDate(doc.referenceDate)}</time>
                      : '기준일 미확인'}
                    {doc.originalStatus !== '출처 링크 있음' && <> · {doc.originalStatus}</>}
                    {doc.links.map(link => (
                      <a key={link.url} className="cv-screening-source-link" href={link.url}
                        target="_blank" rel="noopener noreferrer" title={link.label}
                        aria-label={`출처 열기: ${link.label} (새 탭)`}>
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                          strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                          <path d="M13 5h6v6M19 5l-9 9M19 13v5a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5" />
                        </svg>
                      </a>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">{gateNotice ?? '연결된 주요 문서가 없습니다.'}</p>
          )}
        </section>

        <section className="cv-surface cv-screening-card" aria-labelledby="screening-unverified">
          <div className="cv-screening-card-head">
            <h3 id="screening-unverified">추가 확인 사항</h3>
          </div>
          {requirements.length > 0 ? (
            <ul className="cv-screening-checks">
              {requirements.map(item => (
                <li key={item.id} data-severity={item.severity} data-critical={item.id === 'identity-conflict' ? 'true' : undefined}>
                  <div>
                    <strong>{item.title}</strong>
                    <span>{item.detail}</span>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">현재 단계에서 추가로 확인이 필요한 주요 항목이 없습니다.</p>
          )}
        </section>
      </section>

      {/* 6. Proceeding to development plan assessment */}
      <section className="cv-surface cv-screening-card cv-screening-proceed" aria-labelledby="screening-next">
        <div>
          <h3 id="screening-next">개발안 검토 진행</h3>
          <p className="cv-small">확인된 근거와 미확인 범위의 한계를 고려해 가정 기반 물량·사업성 검토를 진행합니다.</p>
        </div>
        <a className="peak-button primary" href="#/spatial">
          개발안 물량 확인 <span aria-hidden="true">→</span>
        </a>
      </section>

      <p className="cv-tech">
        공개 자료에 기록된 수치이며, 현재 법적 적용 여부는 별도 확인이 필요합니다. 자료 부족만으로 사업 적격성을 판단할 수 없으며, 금융 분석은 별도 가정에 따릅니다.
      </p>
    </div>
  );
}
