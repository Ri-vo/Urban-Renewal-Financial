import { useEffect, useState } from 'react';
import { LatestRequest, type createApiClient } from '../../api';
import type { CatalogQuery } from './catalog-contract';

type Reply = Awaited<ReturnType<ReturnType<typeof createApiClient>['catalog']>>;
export function NationwideCatalog({ api, selected, linked, onSelect }: { api: ReturnType<typeof createApiClient>; selected: string; linked: boolean; onSelect: (id: string) => void }) {
  const [request] = useState(() => new LatestRequest());
  const [draft, setDraft] = useState<CatalogQuery>({});
  const [query, setQuery] = useState<CatalogQuery>({});
  const [result, setResult] = useState<Reply | null>(null);
  const [status, setStatus] = useState('전국 자료를 검색하세요.');
  useEffect(() => () => request.invalidate(), [request]);
  function load(next: CatalogQuery) {
    setQuery(next); setResult(null); onSelect(''); setStatus('검색 중');
    void request.run(signal => api.catalog(next, signal), outcome => {
      if ('error' in outcome) { setStatus('전국 자료를 불러올 수 없습니다.'); return; }
      setResult(outcome.value);
      setStatus(outcome.value.state === 'stale' ? '오래된 스냅샷 · 현재 상태 미확인' : outcome.value.state === 'empty' ? '검색 결과 없음' : '검색 완료 · 현재 상태 미확인');
    });
  }
  const item = result?.records.find(record => record.catalog_id === selected);
  const labels = [['q', '사업명 또는 지역'], ['province', '시도'], ['city', '시군구'], ['type', '사업 유형'], ['stage', '사업 단계']] as const;
  return <details className="peak-inset"><summary>전국 정비사업 카탈로그 검색 · 읽기 전용</summary>
    <p>과거 원천 관측입니다. 사업지 식별, 위치, 법적 적용 및 투자 가능 여부를 보장하지 않습니다.</p>
    <form onSubmit={event => { event.preventDefault(); load({ ...draft, page: 1 }); }}>
      {labels.map(([key, label]) => <label key={key}>{label}<input value={draft[key] ?? ''} maxLength={100} onChange={event => setDraft({ ...draft, [key]: event.target.value })} /></label>)}
      <button type="submit">전국 검색</button>
    </form>
    <p role="status">{status}</p>
    {result && <><p>총 {result.total}건 · 기준일 {result.source.reference_date} · 수집일 {result.source.retrieved_at} · 출처 {result.source.url} · SHA-256 {result.source.sha256}</p>
      <ul>{result.records.map(record => <li key={record.catalog_id}><button type="button" aria-pressed={selected === record.catalog_id} onClick={() => onSelect(record.catalog_id)}>{record.raw_fields['구역명칭']} · {record.raw_fields['시도']} {record.raw_fields['시군구']} · 행 {record.source_row}</button></li>)}</ul>
      <button type="button" disabled={result.page <= 1} onClick={() => load({ ...query, page: result.page - 1 })}>이전</button>
      <span> {result.page} 페이지 </span><button type="button" disabled={result.page * result.page_size >= result.total} onClick={() => load({ ...query, page: result.page + 1 })}>다음</button>
      {item && <section aria-label="전국 카탈로그 후보 상세"><h3>{item.raw_fields['구역명칭']}</h3><p>카탈로그 전용 · {item.verification} · {linked ? '화면 내 참고 경계 연결' : '지도 참고 경계 연결 미확인'} · 위치·필지·법정 면적 미확인 · 법률 판단 needs_expert</p>
        <dl>{Object.entries(item.raw_fields).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value.trim() || '미확인'}</dd></div>)}</dl>
        <p>식별자 {item.catalog_id} · {item.review_basis ?? '별도 검토 없음'}</p>{item.review_evidence && <pre>{JSON.stringify(item.review_evidence, null, 2)}</pre>}<p>원천 수치는 금융 입력에 연결되지 않습니다.</p></section>}
    </>}
  </details>;
}
