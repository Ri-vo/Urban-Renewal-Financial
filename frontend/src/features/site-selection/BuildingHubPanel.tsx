import { useEffect, useRef, useState } from 'react';
import { z } from 'zod';

const record = z.object({
  pnu: z.string().nullable(), record_id: z.string().nullable(), level: z.string(),
  use: z.string().nullable(), values: z.record(z.string(), z.string().nullable()),
  dates: z.record(z.string(), z.string()), building_age_years: z.number().nullable(),
  floor_counts: z.record(z.string(), z.number().nullable()).optional(),
  floor_reference: z.record(z.string(), z.string().nullable()).optional(),
  floor_area_m2: z.string().nullable().optional(),
  provenance: z.object({ endpoint: z.string(), retrieved_at: z.string().nullable(), row_sha256: z.string(),
    response_sha256: z.string().nullable().optional(), row_hash_kind: z.string().optional() }),
  observation_kind: z.string(),
});
const responseSchema = z.object({ results: z.array(z.object({ pnu: z.string(), outcomes: z.array(z.string()),
  complete: z.boolean(), conflicting_records: z.boolean(), cache: z.string(), records: z.array(record) })),
  recorded_evidence: z.array(z.object({ snapshot_id: z.string(), pnu: z.string(), record })),
  recorded_evidence_state: z.string(), age_as_of: z.string() });
type Result = z.infer<typeof responseSchema>;
const operations = [
  ['register_title', '건축물대장 표제부'], ['register_recap', '건축물대장 총괄표제부'],
  ['register_floor', '건축물대장 층별 개요'], ['housing_approval', '주택 인허가 개요'],
  ['housing_building', '주택 인허가 동별'], ['building_permit', '건축 인허가 개요'],
  ['permit_building', '건축 인허가 동별'],
] as const;

export function BuildingHubPanel({ selection }: { selection: string }) {
  const [operation, setOperation] = useState<string>('register_title');
  const [data, setData] = useState<Result | null>(null);
  const [message, setMessage] = useState('');
  const sequence = useRef(0);
  useEffect(() => { sequence.current++; setData(null); setMessage(''); }, [selection, operation]);
  async function load(refresh: boolean) {
    const id = ++sequence.current;
    setMessage('건축물 정보 조회 중');
    try {
      const reply = await fetch('/api/atlas/buildinghub', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pnus: selection.split(','), operation, refresh }) });
      if (!reply.ok) throw new Error();
      const result = responseSchema.parse(await reply.json());
      if (sequence.current === id) { setData(result); setMessage(''); }
    } catch {
      if (sequence.current === id) setMessage('조회 실패 · 공간 분석은 계속 사용할 수 있습니다.');
    }
  }
  const count = selection ? selection.split(',').length : 0;
  return <section aria-label="건축물 공공자료" className="cv-panel">
    <h3>건축물 공공자료</h3>
    <p>선택 필지의 원천 기록을 요청할 때 조회합니다. 한 번에 최대 5필지, 필지별 최대 2페이지입니다.</p>
    <label>조회 자료 <select value={operation} onChange={e => setOperation(e.target.value)}>
      {operations.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
    </select></label>{' '}
    <button type="button" className="peak-button" disabled={!count || count > 5} onClick={() => void load(false)}>자료 조회</button>{' '}
    <button type="button" className="peak-button" disabled={!count || count > 5} onClick={() => void load(true)}>원천 새로고침</button>
    {count > 5 && <p>5필지 이하로 선택해 조회하세요.</p>}
    {message && <p role="status">{message}</p>}
    {data && <><p>건물·총괄·층별·인허가 기록은 서로 다른 범위입니다. 등록 면적과 지도 도형 면적을 합산하지 않습니다.</p>
      {data.results.map(result => <div key={result.pnu}>
        <h4>{result.pnu}</h4>
        <p>원천 응답 {result.outcomes.join(', ')} · {result.complete ? '페이지 수신 완료' : '부분 또는 조회 실패'} · {result.cache === 'hit' ? '캐시 사용' : '원천 조회'}{result.conflicting_records ? ' · 동일 식별자 충돌' : ''}</p>
        {result.records.map((row, index) => <dl key={`${row.record_id ?? 'unknown'}-${row.provenance.row_sha256}-${index}`}>
          <dt>레코드</dt><dd>{row.record_id ?? '미확인'} · {row.level} · {row.observation_kind}</dd>
          <dt>등록 건축면적 / 연면적 / 용적률 산정 연면적</dt><dd>{row.values.archArea ?? '미확인'} / {row.values.totArea ?? '미확인'} / {row.values.vlRatEstmTotArea ?? '미확인'} m²</dd>
          <dt>용도</dt><dd>{row.use ?? '미확인'}</dd>
          <dt>지상 / 지하 층수</dt><dd>{row.floor_counts?.grndFlrCnt ?? '미확인'} / {row.floor_counts?.ugrndFlrCnt ?? '미확인'}</dd>
          {row.level === 'floor' && <><dt>층별 레코드 식별 · 면적</dt><dd>{row.floor_reference?.flrGbCd ?? '미확인'} / {row.floor_reference?.flrNo ?? '미확인'} · {row.floor_area_m2 ?? '미확인'} m²</dd></>}
          <dt>사용승인 / 경과 연수</dt><dd>{row.dates.useAprDay ?? '미확인'} / {row.building_age_years === null ? '미확인' : `${row.building_age_years}년 (${data.age_as_of} 기준)`}</dd>
          <dt>출처와 조회 시각</dt><dd>{row.provenance.endpoint} · {row.provenance.retrieved_at ?? '미확인'} · 응답 SHA-256 {row.provenance.response_sha256 ?? '미확인'} · 행 SHA-256 {row.provenance.row_sha256}</dd>
        </dl>)}
      </div>)}
      {data.recorded_evidence.length > 0 && <details><summary>기존 저장 관측 {data.recorded_evidence.length}건 · 별도 판본</summary>
        {data.recorded_evidence.map((item, index) => <dl key={`${item.snapshot_id}-${item.record.record_id}-${index}`}>
          <dt>필지 · 레코드</dt><dd>{item.pnu} · {item.record.record_id ?? '미확인'} · {item.record.level}</dd>
          <dt>등록 건축면적 / 연면적 / 용적률 산정 연면적</dt><dd>{item.record.values.archArea ?? '미확인'} / {item.record.values.totArea ?? '미확인'} / {item.record.values.vlRatEstmTotArea ?? '미확인'} m²</dd>
          <dt>용도 · 사용승인 · 경과 연수</dt><dd>{item.record.use ?? '미확인'} · {item.record.dates.useAprDay ?? '미확인'} · {item.record.building_age_years ?? '미확인'}</dd>
          <dt>판본 · 출처</dt><dd>{item.snapshot_id} · {item.record.provenance.endpoint} · {item.record.provenance.retrieved_at ?? '미확인'} · 응답 SHA-256 {item.record.provenance.response_sha256 ?? '미확인'}</dd>
        </dl>)}
      </details>}
      {data.recorded_evidence_state !== 'available' && <p>기존 DB 관측 조회 상태: {data.recorded_evidence_state}</p>}
    </>}
  </section>;
}
