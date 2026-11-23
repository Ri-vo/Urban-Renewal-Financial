
import { useState } from 'react';
import { z } from 'zod';

const fact = z.object({
  status: z.enum(['success', 'failure', 'blocked', 'untested', 'unavailable']),
  reason: z.string(),
});
const relationship = z.object({
  site_id: z.string(), site_name: z.string(), pnu: z.string().regex(/^[0-9]{19}$/),
  source_version: z.string(),
  pnu_identity: fact,
  reference_overlap: fact,
  official_schedule: fact,
  official_boundary: fact,
  official_membership: fact,
  complete_parcel_set: fact,
  provenance: z.array(z.object({ kind: z.string(), version: z.string(),
    sha256: z.string().regex(/^[a-f0-9]{64}$/), url: z.string().nullable() })),
});
export const membership = z.object({
  state: z.enum(['available', 'incomplete', 'missing', 'invalid', 'unavailable']),
  mode: z.enum(['recorded', 'synthetic']).nullable(),
  relationships: z.array(relationship),
});
export type Membership = z.infer<typeof membership>;

const evidenceLabels = {
  pnu_identity: 'PNU 확인',
  reference_overlap: '참고 경계 면적 교차',
  official_schedule: '공식 조서 기재',
  official_boundary: '독립 공식 경계 확인',
  official_membership: '공식 사업지 소속',
  complete_parcel_set: '동일 판본 전체 필지 집합',
} as const;
const statusLabels = {
  success: '확인', failure: '검증 실패', blocked: '미확정 · 선행 근거 부족',
  untested: '검증 미실행', unavailable: '자료 조회 불가',
} as const;
const reasonLabels: Record<string, string> = {
  no_positive_area_reference_intersection: '양의 면적 교차 없음',
  listed_in_official_residential_table_only: '주거용 필지 부분 조서에서 확인',
  conflicting_source_versions: '미확정 · 근거 판본 충돌',
  missing_or_mismatched_official_schedule_version: '미확정 · 경계·조서 판본 불일치 또는 누락',
  parcel_edition_unverified_or_stale: '미확정 · 지적도 판본 재확인 필요',
};
const sourceLabels: Record<string, string> = {
  r8_a_transfer_summary: 'R8-A 검증 요약',
  r8_a_request_manifest: 'R8-A 요청 기록',
  recorded_parcel_response: '지적 필지 응답 기록',
  recorded_city_response: '참고 도시계획 경계 응답 기록',
  r8_c_coverage_matrix: 'R8-C 검증 아카이브',
  r8_partial_crosscheck: 'R8 부분 조서 대조 결과',
  recorded_partial_schedule: '고시 부분 조서 기록',
  recorded_reference_response: '참고 경계 응답 기록',
  synthetic_fixture: '합성 검증 자료',
};
const evidenceKeys = Object.keys(evidenceLabels) as (keyof typeof evidenceLabels)[];

export function membershipStatus(data: Membership | undefined) {
  if (!data || data.state === 'unavailable') return '소속 근거를 조회할 수 없습니다';
  if (data.state === 'invalid') return '소속 근거의 무결성을 확인할 수 없습니다';
  return '확인된 후보 연결 근거가 없습니다';
}

export function ParcelMembership({ data, currentEdition, selectedSite, onSelectSite, disabled }: {
  data?: Membership;
  currentEdition: boolean;
  selectedSite: string;
  onSelectSite?: (siteId: string) => void;
  disabled: boolean;
}) {
  return <section aria-label="사업지 후보와 소속 근거" className="peak-atlas-membership">
    <h4>사업지 후보와 소속 근거</h4>
    {data?.mode === 'synthetic' && <p className="muted">합성 검증 자료</p>}
    {!data?.relationships.length && <p className="muted">{membershipStatus(data)}</p>}
    {data?.relationships.map(row => <section key={JSON.stringify([row.site_id, row.source_version])}
      aria-label={row.site_name + ' 소속 근거'}>
      <strong>{row.site_name}</strong> <small className="muted">· {row.source_version}</small>
      {onSelectSite && row.site_id !== selectedSite && <button type="button" className="secondary" disabled={disabled}
        onClick={() => onSelectSite(row.site_id)} aria-label={row.site_name + ' 연결 필지 보기'}>연결 필지 보기</button>}
      <dl>{evidenceKeys.map(key => {
        const value = row[key];
        const reason = key === 'official_membership' && !currentEdition && value.status === 'success'
          ? 'parcel_edition_unverified_or_stale' : value.reason;
        const success = key === 'reference_overlap' ? '양의 면적 교차 확인' : statusLabels.success;
        const label = reasonLabels[reason] ?? (value.status === 'success' ? success : statusLabels[value.status]);
        return <div key={key}><dt>{evidenceLabels[key]}</dt><dd>{label}</dd></div>;
      })}</dl>
      <details><summary>출처·판본·해시</summary>
        <ul>{row.provenance.map((source, index) => <li key={index}>
          {sourceLabels[source.kind] ?? source.kind} · {source.version} · <code>{source.sha256}</code>
          {source.url && <span> · {source.url}</span>}
        </li>)}</ul>
      </details>
    </section>)}
  </section>;
}


export function UnmappedMembership({ data, pnus, siteId }: {
  data: Membership;
  pnus: string[];
  siteId: string;
}) {
  const [selectedPnu, setSelectedPnu] = useState('');
  return <details>
    <summary>지도에 표시할 수 없는 필지 근거 {pnus.length}건</summary>
    <label>근거를 볼 PNU <select value={selectedPnu} onChange={event => setSelectedPnu(event.target.value)}>
      <option value="">필지 선택</option>
      {pnus.map(pnu => <option key={pnu} value={pnu}>{pnu}</option>)}
    </select></label>
    {pnus.includes(selectedPnu) && <ParcelMembership
      data={{ ...data, relationships: data.relationships.filter(row => row.pnu === selectedPnu) }}
      currentEdition={false} selectedSite={siteId} disabled />}
  </details>;
}
