import { useEffect, useId, useImperativeHandle, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type {
  ProjectReview, RatioEvaluation, RatioMetricKey, RegulatoryEvaluations, Session, SiteSource,
} from '../../contracts';
import {
  arithmeticStatusLabels, limitRelationLabels, modeLabel, observationLabel, plainText,
  projectCoverageLabels, queryScopeLabels, ratioDefinitionLabels,
  ratioFieldLabels, ratioMetricLabels, reasonLabel, regulatoryReasonLabel, rightsLabel,
  sourceName, spatialEvalStatusLabels, spatialLayerLabels, spatialRelationLabels,
} from '../screening/evidence-copy';
import { formatDotDate } from '../screening/screening-presentation';
import { RegulationTooltip } from '../screening/RegulationTooltip';
import { regulationLayerDescription, regulationMatchDescription } from '../screening/regulation-glossary';
import { evidenceProblem, sourceProblem } from '../site-selection/candidate-copy';
import {
  isFinanceEvidenceApplied, isSpatialEvidenceApplied,
} from '../site-selection/ProjectReviewEvidence';
import { ConstructionObservation } from '../finance/RetainedConstructionEvidence';
import {
  candidateEvidenceContext, computeEvidenceCategories, evidenceContext,
  evidenceRightsRestricted, evidenceSourceIssue, evidenceUrl, groupObservedFields,
  groupSpatialDisplayScopes, groupSpatialQueries, projectCandidateEvidence, projectCandidateRegulatoryEvaluations,
  projectEvidence, projectRegulatoryEvaluations, selectedEvidenceRow, sessionEvidence,
  type EvidenceCategory, type EvidenceContext, type EvidenceEntry,
} from './evidence-reader';
import { RegionalEvidence } from './RegionalEvidence';

const staleNotice = '열람 중 후보·판본·입력 또는 자료 상태가 바뀌었습니다. 닫고 현재 근거를 다시 여세요.';
const entries = { inspector: '후보 상세', screening: '자료 확인', brief: '판단 보고서' };
const fieldLabels: Record<string, string> = {
  site_name: '사업지 이름', bcr: '자료에 나온 건폐율', far: '자료에 나온 용적률',
  jurisdiction: '관할 지역', district: '관할 지역', sigungu: '시군구', project_type: '사업 유형',
  business_type: '사업 유형', project_stage: '추진 단계', stage: '추진 단계',
  housing_total: '기록 총세대', lot_address: '기록 주소',
};
const RATIO_KEYS: readonly RatioMetricKey[] = ['BCR', 'FAR'];
const availabilityLabels = {
  reference: '참고',
  unavailable: '조회 실패',
  missing: '미확보',
} as const;

const won = new Intl.NumberFormat('ko-KR');
const displayNum = (value: number | string) => /^\d+(?:\.\d+)?$/.test(String(value))
  ? Number(value).toLocaleString('ko-KR', { maximumFractionDigits: 4 }) : String(value);

function formatNoticeLocator(locator: string | Record<string, unknown> | null | undefined): string | null {
  if (!locator) return null;
  if (typeof locator === 'string') return locator;
  const parts = [
    locator.pdf_page != null ? `PDF p. ${locator.pdf_page}` : null,
    locator.section != null ? `§${locator.section}` : null,
  ].filter(Boolean);
  return parts.length ? parts.join(' · ') : null;
}

const originalAccess = {
  attachment_unavailable: ['첨부파일 열람 불가', '공고 본문에서 대체 게시 위치를 확인하거나 발행 기관에 첨부파일을 요청하세요.'],
  not_found: ['원문을 찾을 수 없음 (404)', '발행 기관의 고시·인가 목록에서 문서 번호로 최신 주소를 확인하세요.'],
  access_denied: ['원문 접근 권한 없음', '발행 기관에 열람 권한이나 공개본 제공을 요청하세요.'],
  not_verified: ['원문 접근 미확인', '발행 기관에서 원문 주소와 첨부 여부, 열람 조건을 확인하세요.'],
} as const;

type NoticeEvidence = NonNullable<Extract<ReturnType<typeof projectEvidence>, { state: 'available' }>['notices']>;
const publishedRows = [
  ['site_area_m2', '대지면적', '㎡'],
  ['building_footprint_m2', '건축면적', '㎡'],
  ['gross_floor_area_m2', '총연면적', '㎡'],
  ['building_coverage_ratio_pct', '건폐율', '%'],
  ['floor_area_ratio_pct', '용적률', '%'],
] as const;

function matchesPublishedNotice(
  obs: RatioEvaluation['observations'][number],
  notice: NoticeEvidence['notices'][number] & { edition?: string },
): boolean {
  if (obs.evidence.source_sha256 && notice.sha256 && obs.evidence.source_sha256 !== notice.sha256) {
    return false;
  }
  if (notice.edition && obs.evidence.edition && obs.evidence.edition !== notice.edition) {
    return false;
  }
  if (obs.evidence.reference_date && obs.evidence.reference_date !== notice.publication_date) {
    return false;
  }
  if (obs.evidence.source_url && obs.evidence.source_url !== notice.official_url) {
    return false;
  }
  if (notice.edition && (obs.evidence.edition === notice.edition || obs.evidence.document_id === notice.edition)) {
    return true;
  }
  if (obs.evidence.document_id === notice.number || obs.evidence.edition === notice.number) {
    return true;
  }
  if (obs.evidence.source_sha256 && notice.sha256 && obs.evidence.source_sha256 === notice.sha256) {
    return true;
  }
  return Boolean(
    obs.evidence.reference_date === notice.publication_date
    && obs.evidence.source_url === notice.official_url,
  );
}

type ApprovalCandidate =
  | NonNullable<ProjectReview['notices']>[number]
  | NonNullable<ProjectReview['external_evidence']>['approvals'][number];

function matchesApprovalWithPublishedNotice(
  item: ApprovalCandidate,
  notice: NoticeEvidence['notices'][number] & { edition?: string },
): boolean {
  const sha = 'source_sha256' in item ? item.source_sha256 : null;
  if (sha && notice.sha256 && sha !== notice.sha256) return false;
  if (notice.edition && item.edition && item.edition !== notice.edition) return false;
  const itemDate = ('publication_date' in item ? item.publication_date : null) ?? item.reference_date;
  if (itemDate && itemDate !== notice.publication_date) return false;
  if (item.source_url && item.source_url !== notice.official_url) return false;
  if (sha && notice.sha256 && sha === notice.sha256) return true;
  if (notice.edition && (item.edition === notice.edition || item.document_id === notice.edition)) return true;
  return item.document_id === notice.number;
}

function RatioArithmeticDetails({
  metric,
  obs,
  showPublished = true,
}: {
  showPublished?: boolean;
  metric: RatioMetricKey;
  obs: RatioEvaluation['observations'][number];
}) {
  const url = evidenceUrl(obs.evidence.source_url);
  const limitUrl = evidenceUrl(obs.limit_comparison.evidence?.source_url);
  const locator = formatNoticeLocator(obs.evidence.locator);
  const numeratorLabel = metric === 'BCR' ? '건축면적' : '용적률 산정 연면적';
  const numeratorVal = metric === 'BCR' ? obs.arithmetic.building_footprint : obs.arithmetic.far_floor_area;
  const mismatch = obs.arithmetic.arithmetic_status === 'differs_from_published';
  const statusLabel = arithmeticStatusLabels[obs.arithmetic.arithmetic_status];

  return (
    <div className={`peak-reader-ratio-detail${mismatch ? ' is-mismatch' : ''}`}>
      <h6>
        <span>{ratioMetricLabels[metric]}</span>
        {showPublished && <strong>{obs.published_percent}%</strong>}
        <span className="cv-axis-status" data-tone={mismatch ? 'review' : obs.arithmetic.arithmetic_status === 'matches_published' ? 'recorded' : 'neutral'}>
          {statusLabel}
        </span>
        <span className="peak-reader-muted">
          {obs.limit_comparison.state === 'comparable' && obs.limit_comparison.relation
            ? limitRelationLabels[obs.limit_comparison.relation]
            : '적용 상한 미확인'}
        </span>
      </h6>
      <div className="peak-reader-ratio-body">
        <dl className="peak-reader-provenance">
          <div><dt>산식 검산</dt><dd>{obs.arithmetic.calculated_percent ? `${obs.arithmetic.calculated_percent}%` : statusLabel}</dd></div>
          <div><dt>산정 정의</dt><dd>{ratioDefinitionLabels[obs.definition] ?? obs.definition}</dd></div>
          {locator && <div><dt>문서 위치</dt><dd>{locator}</dd></div>}
          {url && <div><dt>고시 원문</dt><dd><a href={url} target="_blank" rel="noopener noreferrer">원문 열람 ↗</a></dd></div>}
        </dl>
        {obs.arithmetic.calculated_percent && obs.arithmetic.legal_site_area && numeratorVal && (
          <p className="peak-reader-muted">
            산출 근거: {numeratorLabel} {displayNum(numeratorVal)}㎡ / 법정 대지면적 {displayNum(obs.arithmetic.legal_site_area)}㎡
          </p>
        )}
        {obs.arithmetic.reason && (
          <p className="peak-reader-muted">검산 보류 사유: {regulatoryReasonLabel(obs.arithmetic.reason)}</p>
        )}
        {obs.limit_comparison.state === 'comparable' && obs.limit_comparison.relation ? (
          <p className="peak-reader-muted">
            상한 비교: <strong>{limitRelationLabels[obs.limit_comparison.relation]}</strong> (차이 {obs.limit_comparison.delta}%p
            {obs.limit_comparison.evidence && (
              <> · 기준 {limitUrl
                ? <a href={limitUrl} target="_blank" rel="noopener noreferrer">{obs.limit_comparison.evidence.document_id}</a>
                : obs.limit_comparison.evidence.document_id}</>
            )}
            · 법적 준수 판정 아님)
          </p>
        ) : (
          <p className="peak-reader-muted">상한 비교 보류: {regulatoryReasonLabel(obs.limit_comparison.reason)}</p>
        )}
      </div>
    </div>
  );
}

function NoticesCategory({
  notices,
  evaluations,
  bindingConflict,
  bindingReason,
  project,
}: {
  notices?: NoticeEvidence | null;
  evaluations?: RegulatoryEvaluations;
  bindingConflict: boolean;
  bindingReason?: string;
  project?: ProjectReview;
}) {
  if (bindingConflict) {
    return (
      <section className="peak-reader-section" aria-label="인가·고시">
        <h3>인가·고시 및 비율 검증</h3>
        <p className="peak-notice peak-error" role="status">
          사업지 또는 자료 판본 불일치 ({regulatoryReasonLabel(bindingReason)}) — 현재 사업지와 일치하지 않아 고시·비율 결과를 표시하지 않습니다.
        </p>
      </section>
    );
  }

  const noticeList = notices?.comparison === 'available'
    ? (notices.history?.notices.length ? notices.history.notices : notices.notices)
    : [];
  const authorities = [...new Set(noticeList.map(n => n.authority))];
  const priorAmendment = noticeList.find(n => n.cites_prior_amendment);
  const change = notices?.change_record;
  const changeUrl = change ? evidenceUrl(change.official_url) : null;
  const latestDate = noticeList.reduce((acc, n) => (n.publication_date > acc ? n.publication_date : acc), '');
  const laterChange = Boolean(latestDate && change && change.record_date > latestDate);

  const bcr = evaluations?.ratios.BCR;
  const far = evaluations?.ratios.FAR;
  const allObs: { metric: RatioMetricKey; obs: RatioEvaluation['observations'][number]; matched: boolean }[] = [];
  for (const metric of RATIO_KEYS) {
    const ratio = evaluations?.ratios[metric];
    if (!ratio) continue;
    for (const obs of ratio.observations) {
      const matched = noticeList.some(n => matchesPublishedNotice(obs, n));
      allObs.push({ metric, obs, matched });
    }
  }
  const matchedObs = allObs.filter(item => item.matched);
  const unmatchedObs = allObs.filter(item => !item.matched);
  const ratioExceptions = allObs.filter(({ obs }) =>
    obs.arithmetic.arithmetic_status === 'differs_from_published' || obs.limit_comparison.relation === 'above_limit',
  );
  const noticeRatios = noticeList.map(notice => ({
    notice,
    entries: matchedObs.filter(({ obs }) => matchesPublishedNotice(obs, notice)),
  })).filter(({ entries }) => entries.length > 0);
  const sharedFar = noticeRatios.length > 1 && noticeRatios.every(({ entries }) => (
    entries.filter(item => item.metric === 'FAR').length === 1
  )) ? noticeRatios[0].entries.find(item => item.metric === 'FAR')?.obs.published_percent : undefined;
  const commonFar = sharedFar && noticeRatios.every(({ entries }) => entries.some(({ metric, obs }) =>
    metric === 'FAR' && obs.published_percent === sharedFar && !ratioExceptions.some(item => item.obs === obs),
  )) ? sharedFar : undefined;

  const conflicts = [
    ...(bcr?.conflicts.map(c => ({ metric: 'BCR' as const, entry: c })) ?? []),
    ...(far?.conflicts.map(c => ({ metric: 'FAR' as const, entry: c })) ?? []),
  ];
  const hasConflictStatus = bcr?.status === 'evidence_conflict' || far?.status === 'evidence_conflict' || conflicts.length > 0;
  const registryRows = [
    ...(bcr?.registry_observations.map(r => ({ metric: 'BCR' as const, reg: r })) ?? []),
    ...(far?.registry_observations.map(r => ({ metric: 'FAR' as const, reg: r })) ?? []),
  ];

  // Collect historical changes that are comparable or informative without duplicating notice tables.
  const comparableHistory = RATIO_KEYS.flatMap(metric => {
    const ratio = evaluations?.ratios[metric];
    if (!ratio) return [];
    return ratio.historical_changes
      .filter((c): c is Extract<typeof c, { before: unknown }> => 'before' in c && c.state === 'comparable')
      .map(c => ({ metric, change: c }));
  });

  // Deduplicate retained project.notices / external_evidence.approvals against PublishedNotices without merging conflicts.
  const rawApprovals: ApprovalCandidate[] = [
    ...(project?.notices ?? []),
    ...(project?.external_evidence?.approvals ?? []),
  ];
  const extraApprovals: ApprovalCandidate[] = [];
  const seenApprovalKeys = new Set<string>();
  for (const item of rawApprovals) {
    if (noticeList.some(n => matchesApprovalWithPublishedNotice(item, n))) continue;
    const sha = 'source_sha256' in item ? item.source_sha256 : null;
    const itemDate = ('publication_date' in item ? item.publication_date : null) ?? item.reference_date ?? '';
    const key = [sha ?? '', item.document_id, item.edition, itemDate, item.source_url ?? ''].join('|');
    if (seenApprovalKeys.has(key)) continue;
    seenApprovalKeys.add(key);
    extraApprovals.push(item);
  }

  const hasAnyContent = noticeList.length > 0 || allObs.length > 0 || hasConflictStatus
    || registryRows.length > 0 || extraApprovals.length > 0 || Boolean(notices?.history);

  if (!hasAnyContent) {
    const failed = project?.external_evidence?.approval_state === 'unavailable'
      || bcr?.status === 'source_failure' || far?.status === 'source_failure';
    return (
      <section className="peak-reader-section" aria-label="인가·고시">
        <h3>인가·고시 및 비율 검증</h3>
        <div className="peak-reader-applicability">
          <p>{failed
            ? '인가·고시 자료를 조회하지 못했습니다.'
            : '연결된 고시 비교 자료가 없습니다. 현재 적용 인가판본과 법적 상한은 별도 확인이 필요합니다.'}</p>
        </div>
      </section>
    );
  }

  return (
    <div className="peak-reader-section-stack">
      {notices?.comparison === 'available' && (
        <div className="peak-reader-overview">
          <section className="peak-reader-comparison">
            <h3>고시별 공개 수치 비교</h3>
            <p className="peak-reader-muted">{authorities.join(' · ')}</p>
            <div className="evidence-table">
              <table aria-label="고시별 공개된 수치" style={noticeList.length > 3 ? { minWidth: 120 + noticeList.length * 150 } : undefined}>
                <thead>
                  <tr>
                    <th scope="col">항목</th>
                    {noticeList.map(n => <th scope="col" key={n.number}>{n.number}</th>)}
                  </tr>
                </thead>
                <tbody>
                  <tr className="peak-reader-table-date">
                    <th scope="row">고시일</th>
                    {noticeList.map(n => (
                      <td key={n.number}><time dateTime={n.publication_date}>{n.publication_date.replaceAll('-', '.')}</time></td>
                    ))}
                  </tr>
                  {publishedRows.map(([key, label, unit]) => (
                    <tr key={key}>
                      <th scope="row">{label}</th>
                      {noticeList.map(n => {
                        const val = n.observations[key];
                        const [integer, fraction] = val?.split('.') ?? [];
                        return (
                          <td key={n.number}>
                            {integer === undefined ? '미확인' : (
                              <span className="peak-reader-quantity">
                                <span>{integer.replace(/\B(?=(\d{3})+$)/g, ',')}</span>
                                <span>{fraction === undefined ? '' : `.${fraction}`}</span>
                                <span>{` ${unit}`}</span>
                              </span>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                  <tr className="peak-reader-table-links">
                    <th scope="row">고시 원문</th>
                    {noticeList.map(n => {
                      const url = evidenceUrl(n.official_url);
                      return (
                        <td key={n.number}>
                          {url
                            ? <a href={url} aria-label={`${n.number} 원문 열람 (새 탭)`} target="_blank" rel="noopener noreferrer">원문 열람 ↗</a>
                            : '주소 미확인'}
                        </td>
                      );
                    })}
                  </tr>
                </tbody>
              </table>
            </div>
            <p className="peak-reader-muted">각 고시에 기록된 공개 수치입니다. 현재 법적 적용 여부는 미확인입니다.</p>
          </section>

          <aside className="peak-reader-applicability">
            <h3>현재 적용 고시 확인 필요</h3>
            <p>
              {laterChange
                ? `${latestDate.slice(0, 4)}년 고시 이후에도 변경 기록이 있어, 비교표의 최신 수치가 현재도 유효한지는 확인되지 않았습니다.`
                : '확보한 고시만으로 현재 적용할 판본과 효력일을 확인할 수 없습니다.'}
            </p>
            {change && (
              <>
                <h4>후속 변경 기록</h4>
                <p>{change.authority} · {change.number} · <time dateTime={change.record_date}>{change.record_date}</time></p>
                {change.document_access === 'contents_unavailable' && (
                  <p>변경 기록은 확인했으나 문서 내용, 효력 발생일, 현재 공개 여부는 미확인입니다.</p>
                )}
                {changeUrl && <a className="peak-button" href={changeUrl} target="_blank" rel="noopener noreferrer">변경 기록 열람 ↗</a>}
              </>
            )}
            {priorAmendment && (
              <p className="peak-reader-muted">{priorAmendment.number}는 이전 변경 고시 {priorAmendment.cites_prior_amendment}을 인용합니다.</p>
            )}
          </aside>
        </div>
      )}

      {hasConflictStatus && (
        <section className="cv-regulatory-conflict" role="status" aria-label="고시 판본 및 수치 충돌">
          <p>
            {allObs.length > 0
              ? '일부 고시 판본·수치 충돌이 확인되었습니다. 상충 이력은 제외하고 독립적으로 검증된 관측만 표시합니다.'
              : '고시 판본·수치 충돌이 확인되어 해당 고시 이력을 단일 관측값으로 채택하지 않습니다.'}
          </p>
          {conflicts.length > 0 && (
            <ul>
              {conflicts.map(({ metric, entry }, idx) => {
                const url = evidenceUrl(entry.evidence.source_url);
                return (
                  <li key={idx}>
                    {ratioMetricLabels[metric]} ·{' '}
                    {url ? <a href={url} target="_blank" rel="noopener noreferrer">{entry.evidence.document_id}</a> : entry.evidence.document_id}
                    {' · '}{entry.evidence.reference_date ?? '기준일 미확인'}
                    {' · 충돌: '}{entry.fields.map(f => ratioFieldLabels[f] ?? f).join(', ')}
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}

      {ratioExceptions.length > 0 && (
        <section className="cv-regulatory-conflict" role="status" aria-label="비율 검산 및 상한 비교 주의">
          <ul className="peak-reader-clean-list">
            {ratioExceptions.map(({ metric, obs }, idx) => (
              <li key={idx}>
                {obs.evidence.document_id} ({obs.evidence.reference_date ?? '기준일 미확인'}) · {ratioMetricLabels[metric]} {obs.published_percent}%
                {obs.arithmetic.arithmetic_status === 'differs_from_published' && <> · 산식 불일치 {obs.arithmetic.calculated_percent && ' (' + obs.arithmetic.calculated_percent + '%)'}</>}
                {obs.limit_comparison.relation === 'above_limit' && <> · 기록 상한 초과 (법적 준수 판정 아님)</>}
              </li>
            ))}
          </ul>
        </section>
      )}

      {allObs.length > 0 && (
        <details className="peak-reader-details" aria-label="비율 산식 검산 및 상한 비교">
          <summary>고시별 비율 검산 및 상한 비교</summary>
          <div className="peak-reader-ratio-list">
            {commonFar && <p>비교표 내 검산 자료의 용적률 공통 고시값 · {commonFar}%</p>}
            {noticeRatios.map(({ notice, entries }) => (
              <section key={notice.number} className="peak-reader-ratio-notice">
                <h5>{notice.number} · {formatDotDate(notice.publication_date)}</h5>
                {entries.map(({ metric, obs }, idx) => (
                  <RatioArithmeticDetails key={idx} metric={metric} obs={obs} showPublished={!(commonFar && metric === 'FAR')} />
                ))}
              </section>
            ))}
            {unmatchedObs.length > 0 && noticeRatios.length > 0 && <h5>비교표 외 독립 고시 관측</h5>}
            {unmatchedObs.map(({ metric, obs }, idx) => (
              <section key={idx} className="peak-reader-ratio-notice">
                <h5>{obs.evidence.document_id} · {formatDotDate(obs.evidence.reference_date) ?? '기준일 미확인'}</h5>
                <RatioArithmeticDetails metric={metric} obs={obs} />
              </section>
            ))}
          {comparableHistory.length > 0 && (
            <ul className="peak-reader-history-list">
              {comparableHistory.map(({ metric, change: c }, idx) => (
                <li key={idx} className="peak-reader-muted">
                  {ratioMetricLabels[metric]} 이력 비교: {c.before.edition} ({c.before.reference_date ?? '미확인'}) → {c.after.edition} ({c.after.reference_date ?? '미확인'}) · 변화 {c.delta}%p
                </li>
              ))}
            </ul>
          )}
          </div>
        </details>
      )}

      {registryRows.length > 0 && (
        <section className="peak-reader-section" aria-label="BuildingHUB 보존 기록">
          <h4>BuildingHUB 보존 기록</h4>
          <p className="peak-reader-muted">개별 필지 기록 범위이며 사업 전역 인가판본과 별개입니다.</p>
          <ul className="peak-reader-clean-list">
            {registryRows.map(({ metric, reg }, idx) => {
              const regUrl = evidenceUrl(reg.provenance?.source_url ?? reg.provenance?.endpoint);
              return (
                <li key={idx}>
                  <strong>{ratioMetricLabels[metric]} {reg.published_percent}%</strong> · {reg.operation} · PNU {reg.pnu} · 기록 {reg.record_id}
                  {regUrl && <> · <a href={regUrl} target="_blank" rel="noopener noreferrer">출처 ↗</a></>}
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {extraApprovals.length > 0 && (
        <section className="peak-reader-section" aria-label="연결된 인가·고시 기록">
          <h4>연결된 인가·고시 기록</h4>
          <ul className="peak-reader-clean-list">
            {extraApprovals.map((item, idx) => {
              const url = evidenceUrl(item.source_url);
              const date = ('publication_date' in item ? item.publication_date : null) ?? item.reference_date;
              const statusText = item.status === 'original_obtained' ? '원문 확보'
                : item.status === 'contents_unavailable' || item.status === 'observed_metadata' ? '원문 미확보'
                : '참고 기록';
              return (
                <li key={idx}>
                  <strong>{item.document_id}</strong> · {formatDotDate(date) ?? '기준일 미확인'} · {statusText}
                  {url && item.status !== 'contents_unavailable' && (
                    <> · <a href={url} target="_blank" rel="noopener noreferrer">원문 ↗</a></>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {notices?.history && (notices.history.events.length > 0 || notices.history.explicit_changes.length > 0) && (
        <details className="peak-reader-details">
          <summary>고시 변경 이력 및 행정 경과 ({notices.history.events.length}건)</summary>
          <ul className="peak-reader-clean-list">
            {notices.history.events.map((ev, idx) => {
              const url = evidenceUrl(ev.official_url);
              return (
                <li key={idx}>
                  <time dateTime={ev.date}>{formatDotDate(ev.date)}</time> · {ev.kind}
                  {ev.id && <> ({ev.id})</>} · {ev.locator}
                  {ev.document_status === 'official_nonpublic' && ' · 비공개'}
                  {ev.document_status === 'original_not_obtained' && ' · 원문 미확보'}
                  {url && <> · <a href={url} target="_blank" rel="noopener noreferrer">출처 ↗</a></>}
                </li>
              );
            })}
          </ul>
        </details>
      )}
    </div>
  );
}

function SpatialCategory({
  evaluations,
  bindingConflict,
  bindingReason,
  project,
  regionalPermitted,
}: {
  evaluations?: RegulatoryEvaluations;
  bindingConflict: boolean;
  bindingReason?: string;
  project?: ProjectReview;
  regionalPermitted: boolean;
}) {
  if (bindingConflict) {
    return (
      <section className="peak-reader-section" aria-label="공간 규제 조회 근거">
        <h3>공간 규제 조회 근거</h3>
        <p className="peak-notice peak-error" role="status">
          사업지 또는 자료 판본 불일치 ({regulatoryReasonLabel(bindingReason)}) — 현재 사업지와 일치하지 않아 공간 규제 결과를 표시하지 않습니다.
        </p>
      </section>
    );
  }

  if (!evaluations) {
    const loc = regionalPermitted ? project?.regional_evidence?.address?.location?.location : null;
    return (
      <section className="peak-reader-section" aria-label="공간 규제 조회 근거">
        <h3>공간 규제 조회 근거</h3>
        {loc ? (
          <p className="peak-reader-muted">
            지역 대표 필지 위치 참고: PNU {loc.pnu} · 사업지 전체 경계 및 규제 도형 교차는 별도 확인이 필요합니다.
          </p>
        ) : (
          <p className="peak-reader-muted">연결된 공간 규제 조회 근거가 없습니다.</p>
        )}
      </section>
    );
  }

  const groups = groupSpatialQueries(evaluations);
  // Only collapse an evidence-free, common location-missing group; retain all queried evidence and differing reasons.
  const locationMissingGroup = groups.length === 1 && groups[0].layers.length === 4
    && !groups[0].pnu && !groups[0].datasetEdition && !groups[0].parcelEdition && !groups[0].source
    && !groups[0].sourceUrl && !groups[0].referenceDate && !groups[0].references.length
    && groups[0].layers.every(layer => layer.status === 'missing_evidence'
      && layer.matches.length === 0 && layer.reasons.includes('location_missing')
      && layer.reasons.every(reason => reason === 'location_missing' || reason === 'project_extent_unverified' || reason === 'query_coverage_unverified'));
  if (locationMissingGroup) {
    return (
      <section className="peak-reader-section" aria-label="공간 규제 조회 근거">
        <h3>공간 규제 조회 근거</h3>
        <strong>조회 가능한 위치 근거가 없습니다.</strong>
        <p className="peak-reader-muted">사업지 위치 및 필지 근거 미확인으로 규제 자료를 조회하지 못했습니다.</p>
        <p className="peak-reader-muted">{groups[0].layers.map(layer => spatialLayerLabels[layer.key]).join(' · ')}</p>
      </section>
    );
  }

  const scopes = groupSpatialDisplayScopes(groups);

  return (
    <div className="peak-reader-section-stack">
      <div className="peak-reader-section-head">
        <h3>공간 규제 조회 근거</h3>
        <p className="peak-reader-muted">법적 적합성·사업 전역 확정 판정이 아닙니다.</p>
      </div>
      {scopes.map(groups => {
        const group = groups[0];
        if (!group.queried) {
          return (
            <section key={group.groupKey} className="peak-reader-group">
              <div className="peak-reader-group-head">
                <strong>미조회 또는 조회 실패 항목</strong>
                <span className="peak-reader-muted">{projectCoverageLabels[group.projectCoverage]}</span>
              </div>
              <table className="cv-table peak-reader-compact-table" aria-label="미조회 공간 규제 항목">
                <thead><tr><th scope="col">규제 항목</th><th scope="col">상태</th><th scope="col">사유</th></tr></thead>
                <tbody>
                  {group.layers.map(layer => (
                    <tr key={layer.key}>
                      <th scope="row"><RegulationTooltip label={spatialLayerLabels[layer.key]} description={regulationLayerDescription(layer.key)} /></th>
                      <td>{spatialEvalStatusLabels[layer.status]}</td>
                      <td>{layer.reasons.map(regulatoryReasonLabel).join(' · ') || '근거 없음'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          );
        }

        const scopeLabel = group.scope ? (queryScopeLabels[group.scope] ? queryScopeLabels[group.scope] + ' 기준' : group.scope) : '조회 범위';
        return (
          <section key={group.groupKey} className="peak-reader-group" aria-label={`${scopeLabel} 공간 규제 조회 근거`}>
            <div className="peak-reader-group-head">
              <div>
                <strong>{scopeLabel}{group.pnu && <> · {group.pnu}</>}</strong>
                <p className="peak-reader-muted">
                  {projectCoverageLabels[group.projectCoverage]}
                  {group.coverage === 'partial' && ' · 부분 조회'}
                  {group.coverage === 'unknown' && ' · 조회 범위 미확인'}
                </p>
              </div>
              {group.source && <span className="peak-reader-muted">{group.source}</span>}
            </div>

            <table className="cv-table peak-reader-compact-table" aria-label="공간 규제 조회 결과">
              <thead><tr><th scope="col">규제 항목</th><th scope="col">결과</th></tr></thead>
              {groups.map(query => (
                <tbody key={query.groupKey}>
                  {query.layers.map((layer, idx) => {
                      let resultNode;
                      if (layer.status === 'confirmed_observation' || (layer.status === 'partial_coverage' && layer.matches.length > 0)) {
                        resultNode = (
                          <ul className="peak-reader-match-list">
                            {layer.matches.map((m, idx) => {
                              const noticeUrl = evidenceUrl(m.notice?.url);
                              return (
                                <li key={idx}>
                                  <strong><RegulationTooltip label={m.label || spatialLayerLabels[layer.key]} description={m.label ? regulationMatchDescription(layer.key, m.label) : regulationLayerDescription(layer.key)} /></strong>
                                  {m.code && <span> ({m.code})</span>}
                                  {m.relation && m.relation !== 'overlap' && <span> · {spatialRelationLabels[m.relation] ?? m.relation}</span>}
                                  {layer.status === 'partial_coverage' && <span> · 부분 범위 관측</span>}
                                  {m.notice?.label && (
                                    <span> · {noticeUrl
                                      ? <a href={noticeUrl} target="_blank" rel="noopener noreferrer">{m.notice.label}</a>
                                      : m.notice.label}</span>
                                  )}
                                  {m.plan_notices?.related?.map((rel, rIdx) => {
                                    const relUrl = evidenceUrl(rel.url);
                                    return (
                                      <span key={rIdx}> · {relUrl
                                        ? <a href={relUrl} target="_blank" rel="noopener noreferrer">{rel.label ?? '관련 고시'}</a>
                                        : rel.label}</span>
                                    );
                                  })}
                                </li>
                              );
                            })}
                            {layer.matches.length === 0 && <li>{spatialEvalStatusLabels[layer.status]}</li>}
                          </ul>
                        );
                      } else if (layer.status === 'verified_absence') {
                        resultNode = <span>조회 범위 내 교차 관측 없음</span>;
                      } else if (layer.status === 'partial_coverage') {
                        resultNode = <span>일부 범위만 확인됨 (빈 결과를 부재로 보지 않음)</span>;
                      } else {
                        const reasonsText = layer.reasons.filter(r => r !== 'project_extent_unverified').map(regulatoryReasonLabel).join(' · ');
                        resultNode = <span>{spatialEvalStatusLabels[layer.status]}{reasonsText && ` · ${reasonsText}`}</span>;
                      }

                      return (
                        <tr key={idx}>
                          <th scope="row"><RegulationTooltip label={spatialLayerLabels[layer.key]} description={regulationLayerDescription(layer.key)} /></th>
                          <td>
                            {resultNode}
                          </td>
                        </tr>
                      );
                    })}
                </tbody>
              ))}
            </table>

            {groups.map(query => {
              const urls = [...new Set([evidenceUrl(query.sourceUrl), ...query.references.map(ref =>
                evidenceUrl(ref.source_document_url ?? ref.source_url))].filter((url): url is string => Boolean(url)))];
              return (
                <div key={query.groupKey} className="peak-reader-muted">
                  {[...new Set(query.layers.map(layer => spatialLayerLabels[layer.key]))].join(' · ')}
                  {urls.map((url, index) => (
                    <span key={url}> · <a href={url} target="_blank" rel="noopener noreferrer"
                      aria-label={`규제 자료 출처 ${index + 1} 열기 (새 탭)`}>출처{urls.length > 1 ? ` ${index + 1}` : ''} ↗</a></span>
                  ))}
                  {!urls.length && ' · 출처 미제공'}
                  {query.partialReasons.length > 0 && (
                    <p>조회 제한: {query.partialReasons.map(regulatoryReasonLabel).join(' · ')}</p>
                  )}
                  {query.truncated && (
                    <p>일부 결과 생략{query.omittedFeatures != null && ' · ' + query.omittedFeatures + '건'}</p>
                  )}
                </div>
              );
            })}
          </section>
        );
      })}
    </div>
  );
}

function PlanningCategory({
  project,
  session,
  regionalPermitted,
}: {
  project?: ProjectReview;
  session?: Session;
  regionalPermitted: boolean;
}) {
  const spatialRows = project?.spatial ?? [];
  const obsRows = project?.observations?.filter(o => o.field === 'development_plan' || o.field === 'post_development_buildings') ?? [];
  const regionalAssumptions = regionalPermitted ? project?.regional_evidence?.assumptions : undefined;
  const regionalSourceUrl = regionalPermitted ? evidenceUrl(project?.regional_evidence?.source.source_url) : null;
  const regionalReferenceDate = regionalPermitted ? project?.regional_evidence?.source.reference_date : null;

  if (!spatialRows.length && !obsRows.length && !regionalAssumptions?.total_units && !regionalAssumptions?.assumed_far_percent) {
    return (
      <section className="peak-reader-section" aria-label="개발 계획">
        <h3>개발 계획 근거</h3>
        <p className="peak-reader-muted">
          {project?.assessment?.planning?.status === 'unavailable'
            ? '개발 계획 자료를 조회하지 못했습니다.'
            : '연결된 개발 계획 문서 수치가 없습니다.'}
        </p>
      </section>
    );
  }

  return (
    <div className="peak-reader-section-stack">
      <div className="peak-reader-section-head">
        <h3>개발 계획 근거</h3>
        <p className="peak-reader-muted">문서에 기록된 물량과 현재 개발안의 적용 여부를 구분해 표시합니다.</p>
      </div>
      {spatialRows.length > 0 && (
        <table className="cv-table peak-reader-compact-table" aria-label="개발 계획 관측 수치">
          <thead><tr><th scope="col">항목</th><th scope="col">수치</th><th scope="col">상태</th><th scope="col">출처·기준일</th></tr></thead>
          <tbody>
            {spatialRows.map((row, idx) => {
              const url = evidenceUrl(row.url);
              const applied = isSpatialEvidenceApplied(row, session);
              return (
                <tr key={`${row.label}-${row.version}-${idx}`}>
                  <th scope="row">{row.label}</th>
                  <td>{displayNum(row.value)}{row.unit ? ` ${row.unit}` : ''}</td>
                  <td>{applied ? '현재 개발안 적용' : '문서 참고'}</td>
                  <td>
                    {url ? <a href={url} target="_blank" rel="noopener noreferrer">{row.version}</a> : row.version}
                    {' · '}{row.date}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {obsRows.length > 0 && (
        <ul className="peak-reader-clean-list">
          {obsRows.map((o, idx) => {
            const url = evidenceUrl(o.source_url);
            return (
              <li key={idx}>
                <strong>{o.label}</strong>: {displayNum(o.value)} {o.unit} · {o.document_id}
                {o.reference_date && ` (${o.reference_date})`}
                {url && <> · <a href={url} target="_blank" rel="noopener noreferrer">원문 ↗</a></>}
              </li>
            );
          })}
        </ul>
      )}
      {(regionalAssumptions?.total_units || regionalAssumptions?.assumed_far_percent) && (
        <div className="peak-reader-group">
          <div className="peak-reader-group-head">
            <strong>사업 계획 참고 자료</strong>
            <span className="peak-reader-muted">
              {regionalSourceUrl && <a href={regionalSourceUrl} target="_blank" rel="noopener noreferrer">원천 자료 ↗</a>}
              {regionalSourceUrl && regionalReferenceDate && ' · '}
              {regionalReferenceDate && formatDotDate(regionalReferenceDate)}
            </span>
          </div>
          <ul className="peak-reader-clean-list">
            {regionalAssumptions.total_units && <li>공급 예정 세대수: {regionalAssumptions.total_units.value.toLocaleString('ko-KR')}세대</li>}
            {regionalAssumptions.assumed_far_percent && <li>신축 용적률 참고치: {regionalAssumptions.assumed_far_percent.value}%</li>}
          </ul>
        </div>
      )}
    </div>
  );
}

function ConstructionCategory({ project, session }: { project?: ProjectReview; session?: Session }) {
  const contracts = project?.external_evidence?.contracts ?? [];
  const costObs = project?.observations?.filter(o => o.field === 'construction_contract' || o.field === 'construction_cost_amendment') ?? [];
  const financeCostRows = project?.finance.filter(r =>
    ['construction_contract', 'construction_cost_amendment', 'construction_period_months'].includes(r.field ?? ''),
  ) ?? [];

  if (!contracts.length && !costObs.length && !financeCostRows.length) {
    return (
      <section className="peak-reader-section" aria-label="공사비·도급">
        <h3>공사비·도급 근거</h3>
        <p className="peak-reader-muted">
          {project?.external_evidence?.contract_state === 'unavailable'
            ? '도급 공시 연결 근거를 조회하지 못했습니다.'
            : '연결된 공사비·도급 공시 자료가 없습니다.'}
        </p>
      </section>
    );
  }

  return (
    <div className="peak-reader-section-stack">
      <div className="peak-reader-section-head">
        <h3>공사비·도급 근거</h3>
        <p className="peak-reader-muted">공시된 계약 금액 및 수주상황 보고 범위를 구분해 표시합니다.</p>
      </div>
      {contracts.map(item => {
        const url = evidenceUrl(item.observation.source_url ?? item.observation.public_disclosure_url);
        return (
          <section key={`${item.edition}:${item.record_id}`} className="peak-reader-group">
            <div className="peak-reader-group-head">
              <div>
                <strong>{item.project_name ?? '사업명 미확인'}</strong>
                <p className="peak-reader-muted">
                  {item.issuer ?? '제출자 미확인'} · {item.publication_date ?? '공시일 미확인'}
                  {item.receipt_no && <> · 접수번호 {item.receipt_no}</>}
                </p>
              </div>
              {url && <a href={url} target="_blank" rel="noopener noreferrer">원문 보기 ↗</a>}
            </div>
            {typeof item.observation.disclosed_amount_krw === 'number' && (
              <p className="peak-reader-muted">공시액: {won.format(item.observation.disclosed_amount_krw)}원</p>
            )}
          </section>
        );
      })}
      {costObs.length > 0 && (
        <div className="peak-reader-group">
          <strong>검토된 도급·공사비 기록</strong>
          {costObs.map((item, idx) => <ConstructionObservation key={idx} item={item} />)}
        </div>
      )}
      {financeCostRows.length > 0 && (
        <ul className="peak-reader-clean-list">
          {financeCostRows.map((row, idx) => {
            const url = evidenceUrl(row.url);
            const applied = isFinanceEvidenceApplied(row, session, project);
            return (
              <li key={idx}>
                <strong>{row.label}</strong>: {displayNum(row.value)} {row.unit} · {applied ? '현재 적용' : '참고'}
                {' · '}{url ? <a href={url} target="_blank" rel="noopener noreferrer">{row.version}</a> : row.version} · {row.date}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function pfDisplayItem(link: NonNullable<ProjectReview['identification']>['relationships'][number]) {
  const raw = link as Record<string, unknown>;
  const receiptNo = typeof raw.receipt_no === 'string' && raw.receipt_no.trim() ? raw.receipt_no.trim() : null;
  const obs = raw.observation && typeof raw.observation === 'object' && !Array.isArray(raw.observation)
    ? raw.observation as Record<string, unknown>
    : null;
  const prov = raw.provenance && typeof raw.provenance === 'object' && !Array.isArray(raw.provenance)
    ? raw.provenance as Record<string, unknown>
    : null;
  const borrower = typeof obs?.borrower === 'string' && obs.borrower.trim() ? obs.borrower.trim() : null;
  const site = typeof obs?.source_site === 'string' && obs.source_site.trim() ? obs.source_site.trim() : null;
  const asOf = typeof obs?.as_of_date === 'string' && obs.as_of_date.trim() ? obs.as_of_date.trim() : null;
  const url = evidenceUrl(prov?.source_url ?? obs?.source_url);
  if (!receiptNo && !borrower && !site && !asOf && !url) return null;
  return { receiptNo, label: borrower ?? site ?? 'PF 공시 참고', asOf, url };
}

function FinanceCategory({ project, session }: { project?: ProjectReview; session?: Session }) {
  const rows = project?.finance.filter(r =>
    !['construction_contract', 'construction_cost_amendment', 'construction_period_months'].includes(r.field ?? ''),
  ) ?? [];
  const schedule = project?.published_sale_schedule;
  const pfItems = (project?.identification?.relationships.filter(r => r.dataset.startsWith('pf:') && r.status !== 'missing') ?? [])
    .map(pfDisplayItem)
    .filter((item): item is NonNullable<typeof item> => item !== null);

  if (!rows.length && !schedule && !pfItems.length) {
    return (
      <section className="peak-reader-section" aria-label="금융·PF">
        <h3>금융·PF 근거</h3>
        <p className="peak-reader-muted">
          {project?.assessment?.finance?.status === 'unavailable'
            ? '금융 관련 자료를 조회하지 못했습니다.'
            : '연결된 금융·PF 공시 자료가 없습니다. 실제 차입 약정은 별도 확인이 필요합니다.'}
        </p>
      </section>
    );
  }

  return (
    <div className="peak-reader-section-stack">
      <div className="peak-reader-section-head">
        <h3>금융·PF 근거</h3>
        <p className="peak-reader-muted">공고 가격과 참고 공시는 해당 문서 범위를 표시하며 실제 수납·차입 약정 승인이 아닙니다.</p>
      </div>
      {rows.length > 0 && (
        <table className="cv-table peak-reader-compact-table" aria-label="금융 관련 기록">
          <thead><tr><th scope="col">항목</th><th scope="col">수치</th><th scope="col">적용</th><th scope="col">출처·기준일</th></tr></thead>
          <tbody>
            {rows.map((row, idx) => {
              const url = evidenceUrl(row.url);
              const applied = isFinanceEvidenceApplied(row, session, project);
              return (
                <tr key={`${row.label}-${idx}`}>
                  <th scope="row">{row.label}</th>
                  <td>{displayNum(row.value)}{row.unit ? ` ${row.unit}` : ''}</td>
                  <td>{applied ? '현재 적용' : '참고'}</td>
                  <td>{url ? <a href={url} target="_blank" rel="noopener noreferrer">{row.version}</a> : row.version} · {row.date}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {schedule && (
        <div className="peak-reader-group">
          <strong>분양공고 대금 납부 일정 (참고)</strong>
          <p className="peak-reader-muted">
            분양 개시 {formatDotDate(schedule.sale_start) ?? '미확인'} · 입주 예정 {formatDotDate(schedule.expected_occupancy_month) ?? '미확인'} · 실제 수납 실적 미확인
          </p>
        </div>
      )}
      {pfItems.length > 0 && (
        <div className="peak-reader-group">
          <strong>연결된 PF 참조 공시</strong>
          <ul className="peak-reader-clean-list">
            {pfItems.map((item, idx) => (
              <li key={idx}>
                {item.label}
                {item.receiptNo && <> · 접수번호 {item.receiptNo}</>}
                {item.asOf && <> · {formatDotDate(item.asOf)}</>}
                {item.url && <> · <a href={item.url} target="_blank" rel="noopener noreferrer">원문 ↗</a></>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function MarketCategory({ project }: { project?: ProjectReview }) {
  const fields = project?.basic_information?.fields;
  const region = [fields?.['시도'], fields?.['시군구']].filter(Boolean).join(' ');
  const pnu = project?.regional_evidence?.address?.location?.location?.pnu;
  return (
    <section className="peak-reader-section" aria-label="시장 자료">
      <h3>시장 자료</h3>
      <p className="peak-reader-muted">
        {project?.assessment?.market?.status === 'queryable'
          ? `지역 기준(${region || '사업지 관할'}) 시장 시세·공급 자료를 조회할 수 있습니다. 상세 시세 비교와 분양가 가정 채택은 상단 '시장 근거' 탭에서 확인하세요.`
          : '시장 자료 조회에 필요한 지역 정보가 확인되지 않았습니다.'}
      </p>
      {pnu && <p className="peak-reader-muted">대표 필지 PNU {pnu} 주변 시장 조회 지원</p>}
    </section>
  );
}

const effectiveStatus = {
  effective: '효력 있음',
  not_yet_effective: '효력 발생 전',
  superseded: '대체됨',
  unknown: '미확인',
} as const;

function RecordsCategory({
  groupedFields,
  notices,
  project,
  session,
  regionalPermitted,
}: {
  groupedFields: ReturnType<typeof groupObservedFields>;
  notices?: NoticeEvidence | null;
  project?: ProjectReview;
  session?: Session;
  regionalPermitted: boolean;
}) {
  const officialId = !project?.identity_conflict
    ? (notices?.official_project_id ?? project?.official_project_id ?? project?.registry_identity?.official_project_id)
    : undefined;
  const identityUrl = !project?.identity_conflict
    ? evidenceUrl(project?.identity_url ?? project?.registry_identity?.source_url)
    : null;

  return (
    <div className="peak-reader-section-stack">
      <div className="peak-reader-section-head">
        <h3>사업지 기록 및 출처</h3>
        <p className="peak-reader-muted">동일한 출처·판본에서 확인된 항목을 묶어 표시합니다.</p>
      </div>

      {(officialId || project?.identity_conflict || project?.catalog_date) && (
        <section className="peak-reader-group" aria-label="공식 사업 식별">
          <strong>공식 사업 식별</strong>
          <p>
            {project?.identity_conflict ? '공식 사업 식별 자료 충돌'
              : officialId ? (identityUrl
                ? <a href={identityUrl} target="_blank" rel="noopener noreferrer">공식 사업 번호 {officialId} ↗</a>
                : `공식 사업 번호 ${officialId}`)
              : '공식 사업 번호 미확인'}
            {project?.catalog_date && <> · 목록 기준일 {formatDotDate(project.catalog_date)}</>}
          </p>
        </section>
      )}

      {groupedFields.groups.map(group => {
        const accessInfo = originalAccess[group.originalAccess];
        const hasConflicts = group.items.some(i => i.original.conflicts.length > 0);
        return (
          <section key={group.groupKey} className="peak-reader-group" data-testid="source-observation-group">
            <div className="peak-reader-group-head">
              <div>
                <strong>{sourceName(group.source.id)}</strong>
                <p className="peak-reader-muted">
                  기준일 {group.source.referenceDate ?? '미확인'}
                  {group.source.version && <> · 판본 {group.source.version}</>}
                </p>
              </div>
              {group.source.url && (
                <a href={group.source.url} target="_blank" rel="noopener noreferrer">출처 참고 주소 열기 ↗</a>
              )}
            </div>
            <p className="peak-reader-muted">
              {plainText(group.source.scope, '자료의 적용 범위는 미확인입니다. 자세한 내용은 원문에서 확인해 주세요.')}
              {' · '}<strong>{accessInfo[0]}</strong>
            </p>
            {hasConflicts && (
              <>
                <p className="peak-reader-warning">상충 판본이 있습니다. 발행 기관의 변경 고시와 효력일을 대조해 적용 판본을 확인하세요.</p>
                <details className="peak-reader-metadata">
                  <summary>상충 판본 비교</summary>
                  {group.items.filter(i => i.original.conflicts.length > 0).map(item => (
                    <div key={item.field} className="evidence-table">
                      <table>
                        <caption>{item.label} 상충 판본 · 적용 판본 미확정</caption>
                        <thead>
                          <tr>
                            <th scope="col">비교 항목</th>
                            {item.original.conflicts.map((v, i) => (
                              <th scope="col" key={i}>{v.version ?? '판본 미확인'}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          <tr>
                            <th scope="row">출처</th>
                            {item.original.conflicts.map((v, i) => <td key={i}>{sourceName(v.sourceId)}</td>)}
                          </tr>
                          <tr>
                            <th scope="row">기준일</th>
                            {item.original.conflicts.map((v, i) => <td key={i}>{v.referenceDate ?? '미확인'}</td>)}
                          </tr>
                          <tr>
                            <th scope="row">효력 상태</th>
                            {item.original.conflicts.map((v, i) => <td key={i}>{effectiveStatus[v.effectiveStatus]}</td>)}
                          </tr>
                        </tbody>
                      </table>
                    </div>
                  ))}
                </details>
              </>
            )}
            <table className="cv-table peak-reader-compact-table" aria-label={`${sourceName(group.source.id)} 기록 항목`}>
              <thead><tr><th scope="col">항목</th><th scope="col">기록 값</th><th scope="col">구분</th></tr></thead>
              <tbody>
                {group.items.map(item => (
                  <tr key={item.field}>
                    <th scope="row">{item.label}</th>
                    <td data-testid="reader-observation">
                      <strong>{item.observation.value == null ? '미확인' : String(item.observation.value)}</strong>
                      {item.observation.value != null && item.observation.unit ? ` ${item.observation.unit}` : ''}
                      {item.original.locator && <span className="peak-reader-muted"> ({item.original.locator})</span>}
                    </td>
                    <td>{observationLabel(item.observation.status)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <details className="peak-reader-metadata">
              <summary>자료 상세 정보</summary>
              <dl className="peak-reader-provenance">
                <div><dt>자료 조회일</dt><dd>{group.source.retrievedAt ?? '미확인'}</dd></div>
                <div><dt>자료 수집 방식 / 상태</dt><dd>{modeLabel(group.source.mode)} / {reasonLabel(group.source.state)}</dd></div>
                <div><dt>자료 이용권</dt><dd>{rightsLabel(group.rightsStatus)} · 문서 열람·복제 권한 미확인</dd></div>
                <div><dt>원문 접근 안내</dt><dd>{accessInfo[1]}</dd></div>
              </dl>
            </details>
          </section>
        );
      })}

      {groupedFields.restrictedFields.length > 0 && (
        <section className="peak-reader-group" role="status">
          <strong>이용 제한 항목</strong>
          <p className="peak-reader-muted">
            {groupedFields.restrictedFields.map(f => f.label).join(', ')}: 이용 제한으로 이 항목의 근거를 표시할 수 없습니다.
          </p>
        </section>
      )}

      {regionalPermitted && project?.regional_evidence && (
        <RegionalEvidence project={project} session={session} />
      )}
    </div>
  );
}

export interface EvidenceReaderHandle {
  open: (category?: EvidenceCategory, openerEl?: HTMLElement | null) => void;
  close: () => void;
}

type CandidateContext = ReturnType<typeof candidateEvidenceContext>;
type ReaderProps = (
  | { entry: EvidenceEntry; session: Session }
  | {
    entry: 'inspector';
    source: SiteSource | undefined;
    candidate: CandidateContext | null;
    openerContainer: HTMLElement | null;
    focusFallback: () => HTMLElement | null;
  }
) & {
  readerRef?: { current: EvidenceReaderHandle | null };
};

export function EvidenceReader(props: ReaderProps) {
  const { entry } = props;
  const [context, setContext] = useState<EvidenceContext | CandidateContext | null>(null);
  const [activeCategory, setActiveCategory] = useState<EvidenceCategory>('notices');
  const [expanded, setExpanded] = useState(false);
  const [invalidated, setInvalidated] = useState<string | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const customOpener = useRef<HTMLElement | null>(null);
  const title = useId();

  const current = 'session' in props ? evidenceContext(props.session, entry) : props.candidate;
  const source = 'session' in props ? props.session.view.source : props.source;
  const row = current && source && selectedEvidenceRow(source, current.siteId, current.siteVersion);
  const fields = row ? Object.keys(fieldLabels).filter(key => Object.hasOwn(row.fields, key)) : [];
  const sourceIssue = source
    ? evidenceSourceIssue(source.state, source.freshness, ...('session' in props ? [props.session.view.freshness] : []))
    : null;

  const sessionGate = 'session' in props ? sessionEvidence(props.session) : null;
  const regionalPermitted = 'session' in props ? sessionGate?.state === 'available'
    : !!source && !!row && !evidenceRightsRestricted(source.usage_rights) && !evidenceRightsRestricted(row.usage_rights);
  const globalRightsRestricted = 'session' in props
    ? sessionGate?.state === 'unavailable' && sessionGate.reason === 'rights_restricted'
    : Boolean(source && row && (evidenceRightsRestricted(source.usage_rights) || evidenceRightsRestricted(row.usage_rights)));

  const project = (key: string) => !context || invalidated ? null : 'sessionId' in context
    ? ('session' in props ? projectEvidence(props.session, context, key) : null)
    : ('source' in props ? projectCandidateEvidence(props.source, props.candidate, context, key) : null);

  const regulatoryProjection = !context || invalidated ? null : 'sessionId' in context
    ? ('session' in props ? projectRegulatoryEvaluations(props.session, context) : null)
    : ('source' in props ? projectCandidateRegulatoryEvaluations(props.source, props.candidate, context) : null);

  const probeKey = fields[0] ?? 'site_name';
  const probe = project(probeKey);
  const site = probeKey === 'site_name' ? probe : project('site_name');
  const siteName = site?.state === 'available' && typeof site.observation.value === 'string'
    ? site.observation.value : null;
  const overview = site?.state === 'available' ? site : probe?.state === 'available' ? probe : null;
  const notices = overview?.notices;

  const invalidation = (probe?.state === 'stale' || regulatoryProjection?.state === 'stale') ? staleNotice
    : probe?.state === 'unavailable' && probe.reason !== 'field_unavailable' && probe.reason !== 'rights_restricted'
      ? evidenceProblem(probe.reason, probe.reason === 'source_unavailable' ? sourceIssue : null)
    : regulatoryProjection?.state === 'unavailable' && regulatoryProjection.reason !== 'regulatory_evaluations_missing' && regulatoryProjection.reason !== 'rights_restricted'
      ? evidenceProblem(regulatoryProjection.reason, regulatoryProjection.reason === 'source_unavailable' ? sourceIssue : null)
    : null;
  const notice = invalidated ?? invalidation;

  const categories = computeEvidenceCategories({
    source,
    hasNotices: notices?.comparison === 'available',
    hasRegulatory: Boolean(source?.project_review?.regulatory_evaluations),
    hasFields: fields.length > 0,
    regionalPermitted,
  });

  function pickDefaultCategory(): EvidenceCategory {
    for (const preferred of ['notices', 'spatial', 'records'] as const) {
      const match = categories.find(c => c.id === preferred && c.availability === 'available');
      if (match) return match.id;
    }
    return categories.find(c => c.availability === 'available')?.id ?? categories[0]?.id ?? 'records';
  }

  const selectedCategory = categories.some(c => c.id === activeCategory)
    ? activeCategory
    : pickDefaultCategory();

  useLayoutEffect(() => {
    if (invalidation && !invalidated) setInvalidated(invalidation);
  }, [invalidation, invalidated]);

  useEffect(() => {
    if (context && !dialog.current?.open) dialog.current?.showModal();
  }, [context]);

  function reset() {
    setContext(null);
    setExpanded(false);
    setInvalidated(null);
  }

  function close() {
    dialog.current?.close();
    reset();
    const target = customOpener.current ?? opener.current;
    customOpener.current = null;
    if (target?.isConnected && !(target as HTMLButtonElement).disabled) target.focus();
    else if ('focusFallback' in props) props.focusFallback()?.focus();
  }

  function openReader(category?: EvidenceCategory, openerEl?: HTMLElement | null) {
    customOpener.current = openerEl ?? null;
    setActiveCategory(category ?? pickDefaultCategory());
    setContext(current);
  }

  useImperativeHandle(props.readerRef, () => ({
    open: openReader,
    close,
  }));

  const groupedFields = context && !notice && !globalRightsRestricted
    ? groupObservedFields(fields, project, fieldLabels)
    : { groups: [], restrictedFields: [] };

  const regEvaluations = regulatoryProjection?.state === 'available' ? regulatoryProjection.evaluations : undefined;
  const regConflict = regulatoryProjection?.state === 'available' && (
    regulatoryProjection.bindingState === 'binding_conflict'
    || (regEvaluations?.binding.status !== 'verified' && regEvaluations?.binding.status !== 'missing')
  );
  const regConflictReason = regulatoryProjection?.state === 'available'
    ? (regulatoryProjection.bindingReason ?? regEvaluations?.binding.status)
    : undefined;

  const canOpen = fields.length > 0 || !!(row && source?.project_review?.regulatory_evaluations);
  const trigger = (
    <button type="button" className="secondary" ref={opener} disabled={!canOpen}
      onClick={() => openReader()}>
      {entry === 'screening' ? '검토 자료 열람' : `${'openerContainer' in props ? '선택 후보' : entries[entry]} 근거·판본 열람`}
    </button>
  );

  return (
    <>
      {'openerContainer' in props
        ? props.openerContainer && createPortal(trigger, props.openerContainer)
        : <>{trigger}{!canOpen && <p className="muted">{sourceIssue ? sourceProblem(sourceIssue) : evidenceProblem('selected_site_unavailable', null)}</p>}</>}
      <dialog
        ref={dialog}
        className={`product-evidence-reader peak-evidence-reader${expanded ? ' is-expanded' : ''}`}
        aria-labelledby={title}
        onCancel={event => { event.preventDefault(); close(); }}
      >
        <div className="peak-reader-head">
          <div><h2 id={title}>근거·판본 열람</h2>{siteName && <p>{siteName}</p>}</div>
          <div className="peak-reader-tools">
            <button
              type="button"
              autoFocus
              aria-label="전체 화면으로 읽기"
              title={expanded ? '기본 크기로 돌아가기' : '전체 화면으로 읽기'}
              aria-pressed={expanded}
              onClick={() => setExpanded(value => !value)}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                <path d={expanded ? 'M4 9h5V4m11 5h-5V4M4 15h5v5m11-5h-5v5' : 'M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5'} />
              </svg>
            </button>
            <button type="button" aria-label="근거 열람 닫기" onClick={close}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </button>
          </div>
        </div>

        <div className="peak-reader-body">
          {context && notice ? (
            <p role="status">{notice}</p>
          ) : context && globalRightsRestricted ? (
            <p role="status">이용 제한으로 이 항목의 근거를 표시할 수 없습니다.</p>
          ) : context && (
            <div className="peak-reader-workspace">
              <nav className="peak-reader-nav" aria-label="근거 분류">
                {categories.map(cat => (
                  <button
                    type="button"
                    key={cat.id}
                    className="cv-list-button"
                    aria-pressed={selectedCategory === cat.id}
                    onClick={() => setActiveCategory(cat.id)}
                  >
                    <span>{cat.label}</span>
                    {cat.availability !== 'available' && (
                      <span className="cv-axis-status" data-tone={
                        cat.availability === 'reference' ? 'limited'
                          : cat.availability === 'unavailable' ? 'review' : 'neutral'
                      }>
                        {availabilityLabels[cat.availability]}
                      </span>
                    )}
                  </button>
                ))}
              </nav>

              <div className="peak-reader-content" aria-live="polite">
                {selectedCategory === 'notices' && (
                  <NoticesCategory
                    notices={notices}
                    evaluations={regEvaluations}
                    bindingConflict={Boolean(regConflict)}
                    bindingReason={regConflictReason}
                    project={source?.project_review}
                  />
                )}
                {selectedCategory === 'spatial' && (
                  <SpatialCategory
                    evaluations={regEvaluations}
                    bindingConflict={Boolean(regConflict)}
                    bindingReason={regConflictReason}
                    project={source?.project_review}
                    regionalPermitted={regionalPermitted}
                  />
                )}
                {selectedCategory === 'planning' && (
                  <PlanningCategory
                    project={source?.project_review}
                    session={'session' in props ? props.session : undefined}
                    regionalPermitted={regionalPermitted}
                  />
                )}
                {selectedCategory === 'construction' && (
                  <ConstructionCategory
                    project={source?.project_review}
                    session={'session' in props ? props.session : undefined}
                  />
                )}
                {selectedCategory === 'finance' && (
                  <FinanceCategory
                    project={source?.project_review}
                    session={'session' in props ? props.session : undefined}
                  />
                )}
                {selectedCategory === 'market' && (
                  <MarketCategory project={source?.project_review} />
                )}
                {selectedCategory === 'records' && (
                  <RecordsCategory
                    groupedFields={groupedFields}
                    notices={notices}
                    project={source?.project_review}
                    session={'session' in props ? props.session : undefined}
                    regionalPermitted={regionalPermitted}
                  />
                )}
              </div>
            </div>
          )}
        </div>

        <div className="peak-reader-footer">
          <button type="button" className="primary" onClick={close}>검토 화면으로 돌아가기</button>
        </div>
      </dialog>
    </>
  );
}
