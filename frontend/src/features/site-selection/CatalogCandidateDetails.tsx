import { useEffect, useRef, useState } from 'react';
import type { CatalogRecord } from './catalog-contract';
import { loadCatalogMembership } from './parcel-data';

const verificationLabels = {
  confirmed_identity_only: '사업지 식별만 확인',
  ambiguous: '사업지 식별 충돌',
  unverified: '미확인',
};

type Membership = Awaited<ReturnType<typeof loadCatalogMembership>>;

export function CatalogCandidateDetails({ record, onBack }: { record: CatalogRecord; onBack: () => void }) {
  const heading = useRef<HTMLHeadingElement>(null);
  const [membership, setMembership] = useState<Membership>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    heading.current?.focus();
    const request = new AbortController();
    void loadCatalogMembership(record.catalog_id, request.signal).then(
      reply => { if (!request.signal.aborted) setMembership(reply); },
      () => { if (!request.signal.aborted) setFailed(true); },
    );
    return () => request.abort();
  }, [record.catalog_id]);

  const relationships = membership?.mode === 'recorded' ? membership.relationships : [];
  const referenceCount = new Set(relationships.filter(row =>
    row.pnu_identity.status === 'success' && row.reference_overlap?.status === 'success').map(row => row.pnu)).size;
  const official = relationships.filter(row =>
    row.pnu_identity.status === 'success' && row.official_membership.status === 'success');
  const source = record.source_snapshot;
  return <section className="cv-surface cv-atlas-detail" aria-label="전국 카탈로그 후보 상세">
    <h3 ref={heading} tabIndex={-1}>{record.raw_fields['구역명칭']}</h3>
    <p className="cv-note-sand">참고 열람 전용 · 이 상세 화면에서는 개발안이나 사업수지 검토를 시작할 수 없습니다.</p>
    <button type="button" className="secondary" onClick={onBack}>목록으로 돌아가기</button>
    <dl>
      <dt>지역</dt><dd>{record.raw_fields['시도']} {record.raw_fields['시군구']}</dd>
      <dt>사업 유형</dt><dd>{record.raw_fields['사업유형']?.trim() || '미확인'}</dd>
      <dt>원천 기록의 사업 단계</dt><dd>{record.raw_fields['현 사업추진단계']?.trim() || '미확인'}</dd>
      <dt>원천</dt><dd><a href={source.url}>국토교통부 전국 도시정비사업 CSV</a> · {record.source_row}행</dd>
      <dt>자료 기준일</dt><dd>{source.reference_date}</dd>
      <dt>후보 ID</dt><dd style={{ overflowWrap: 'anywhere' }}>{record.catalog_id}</dd>
      <dt>검토 상태</dt><dd>{verificationLabels[record.verification]}</dd>
      <dt>검토 근거</dt><dd>{record.review_basis ?? '별도 검토 근거 없음'}</dd>
      <dt>공급 예정 세대수</dt><dd>{record.households === null ? '미확인' : `${record.households.toLocaleString('ko-KR')}세대`}</dd>
      <dt>후보 좌표</dt><dd>{record.coordinates ?? '미확인'}</dd>
      <dt>법적 사업지 면적</dt><dd>{record.legal_site_area ?? '미확인'}</dd>
    </dl>
    <p role="status">{failed ? '필지 근거를 조회하지 못했습니다.'
      : !membership ? '필지 근거를 확인하는 중입니다.'
      : referenceCount > 0 ? `참고 경계와 교차한 필지 ${referenceCount}건`
      : '검증된 참고 경계 교차 근거를 확인할 수 없습니다.'}</p>
    <p>{official.length > 0 ? '공식 소속이 확인된 필지' : '공식 사업지·필지 소속 미확인'}</p>
    {official.length > 0 && <ul>{official.map(row => <li key={`${row.pnu}:${row.source_version}`}>
      필지번호 {row.pnu} · 근거 판본 {row.source_version}
    </li>)}</ul>}
    <p>현재 사업 상태와 경제성은 미확인입니다. 사업지 검토는 등록 후보 목록에서 시작할 수 있습니다.</p>
  </section>;
}
