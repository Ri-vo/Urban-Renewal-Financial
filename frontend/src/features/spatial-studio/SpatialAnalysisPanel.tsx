import { useCallback, useEffect, useRef, useState } from 'react';
import { z } from 'zod';

const edition = z.object({ edition: z.string(), region: z.string(), reference_date: z.string().nullable() });
const schema = z.object({ parcel_sources: z.array(edition).optional(), building_sources: z.array(edition).optional(),
  missing_building_regions: z.array(z.string()).optional(), parcel_count: z.number(), parcel_area_m2: z.number().nullable(), missing_pnus: z.array(z.string()),
  duplicate_geometry_pnus: z.array(z.string()), building_state: z.enum(['partial', 'unavailable', 'outside_or_missing']),
  mapped_building_count: z.number().nullable(), geometry_footprint_m2: z.number().nullable(),
  building_use_distribution: z.array(z.object({ category: z.string(), count: z.number() })) });
export type SpatialSummary = z.infer<typeof schema>;
export type ParcelAreaReference = { area: number; evidenceIds: string[] };
const format = (value: number | null) => value === null ? '미확인' : value.toLocaleString('ko-KR');

export function parcelAreaFromSummary(value: SpatialSummary, selection: string): ParcelAreaReference | null {
  const editions = new Map(value.parcel_sources?.map(ref => [ref.region, ref.edition]));
  const pnus = [...new Set(selection.split(',').filter(Boolean))].sort();
  if (!pnus.length) return null;
  const ids = pnus.map(pnu => ({ pnu, edition: editions.get(pnu.slice(0, 2)) }));
  return value.parcel_area_m2 !== null && value.parcel_area_m2 > 0 && ids.every(ref => ref.edition)
    ? { area: value.parcel_area_m2, evidenceIds: ids.map(ref => `parcel-area|${ref.edition}|${ref.pnu}`) }
    : null;
}

export async function fetchSpatialSummary(selection: string, signal?: AbortSignal): Promise<SpatialSummary> {
  const response = await fetch('/api/atlas/spatial-summary', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pnus: selection.split(',').filter(Boolean) }),
    signal,
  });
  if (!response.ok) throw new Error();
  return schema.parse(await response.json());
}

export function useSpatialSummary(selection: string, enabled: boolean) {
  const [state, setState] = useState<{
    selection: string;
    summary: SpatialSummary | null;
    area?: ParcelAreaReference;
    status: 'idle' | 'loading' | 'ready' | 'error';
  }>({ selection: '', summary: null, area: undefined, status: 'idle' });
  const sequence = useRef(0);
  const attempted = useRef('');
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!selection) {
      sequence.current++;
      attempted.current = '';
      controllerRef.current?.abort();
      controllerRef.current = null;
      setState(prev => prev.selection === '' && prev.status === 'idle' ? prev : { selection: '', summary: null, area: undefined, status: 'idle' });
      return;
    }
    if (attempted.current && attempted.current !== selection) {
      sequence.current++;
      attempted.current = '';
      controllerRef.current?.abort();
      controllerRef.current = null;
      setState({ selection, summary: null, area: undefined, status: 'idle' });
    }
    if (!enabled) return;
    const pnus = selection.split(',').filter(Boolean);
    if (!pnus.length || pnus.length > 1000 || attempted.current === selection) return;

    attempted.current = selection;
    const id = ++sequence.current;
    const controller = new AbortController();
    controllerRef.current = controller;
    setState({ selection, summary: null, area: undefined, status: 'loading' });

    void fetchSpatialSummary(selection, controller.signal)
      .then(value => {
        if (id !== sequence.current || controller.signal.aborted) return;
        const area = parcelAreaFromSummary(value, selection) ?? undefined;
        setState({ selection, summary: value, area, status: 'ready' });
      })
      .catch(() => {
        if (id !== sequence.current || controller.signal.aborted) return;
        setState({ selection, summary: null, area: undefined, status: 'error' });
      });
  }, [selection, enabled]);

  useEffect(() => () => {
    sequence.current++;
    controllerRef.current?.abort();
    controllerRef.current = null;
  }, []);

  const updateSummary = useCallback((value: SpatialSummary | null, targetSelection: string) => {
    if (!targetSelection || targetSelection !== selection) return;
    sequence.current++;
    controllerRef.current?.abort();
    controllerRef.current = null;
    attempted.current = targetSelection;
    if (value === null) {
      setState({ selection: targetSelection, summary: null, area: undefined, status: 'loading' });
      return;
    }
    const area = parcelAreaFromSummary(value, targetSelection) ?? undefined;
    setState({ selection: targetSelection, summary: value, area, status: 'ready' });
  }, [selection]);

  const current = state.selection === selection;
  return {
    summary: current ? state.summary : null,
    area: current ? state.area : undefined,
    status: current ? state.status : 'idle' as const,
    updateSummary,
  };
}

export function SpatialAnalysisPanel({ selection, initialSummary, onArea, onSummary }: {
  selection: string;
  initialSummary?: SpatialSummary | null;
  onArea?: (area: ParcelAreaReference | null, selection: string) => void;
  onSummary?: (summary: SpatialSummary | null, selection: string) => void;
}) {
  const [summary, setSummary] = useState<SpatialSummary | null>(initialSummary ?? null);
  const [message, setMessage] = useState('');
  const sequence = useRef(0);
  useEffect(() => {
    setSummary(initialSummary ?? null);
    setMessage('');
    return () => { sequence.current++; };
  }, [selection]);
  useEffect(() => {
    if (initialSummary !== undefined) setSummary(initialSummary);
  }, [initialSummary]);
  async function load() {
    const id = ++sequence.current;
    onArea?.(null, selection);
    onSummary?.(null, selection);
    setMessage('공간 집계 조회 중');
    try {
      const value = await fetchSpatialSummary(selection);
      if (id === sequence.current) {
        setSummary(value);
        onSummary?.(value, selection);
        onArea?.(parcelAreaFromSummary(value, selection), selection);
        setMessage('');
      }
    } catch {
      if (id === sequence.current) setMessage('공간 집계를 사용할 수 없습니다. 선택은 유지됩니다.');
    }
  }
  if (!selection) return null;
  const count = selection.split(',').length;
  return <section aria-label="선택 필지 공간 분석" className="cv-panel cv-parcel-analysis">
    <p>Atlas에서 선택한 필지 {count}건 · 사업지 공식 범위와 별도</p>
    <button type="button" className="peak-button" disabled={count > 1000} onClick={() => void load()}>공간 집계 조회</button>
    {message && <p role="status">{message}</p>}
    {summary && <div>
      <p>집계된 필지 {summary.parcel_count}건 · 면적 {format(summary.parcel_area_m2)} m² · 미조회 {summary.missing_pnus.length}건</p>
      {summary.duplicate_geometry_pnus.length > 0 && <p>같은 도형을 가진 필지가 있어 면적 합계를 확인할 수 없습니다.</p>}
      {summary.building_state === 'partial' ? <>
        <p>지도 건물 도형 {summary.mapped_building_count}건 · 도형 전체 면적 {format(summary.geometry_footprint_m2)} m²</p>
        <p>용도 분류 {summary.building_use_distribution.map(row => `${row.category} ${row.count}건`).join(', ') || '교차 도형 없음'}</p>
      </> : <p>선택 범위의 건물 도형을 확인할 수 없습니다.</p>}
      {!!summary.missing_building_regions?.length && <p>건물 판본 미포함 지역 코드 {summary.missing_building_regions.join(', ')}</p>}
      <details><summary>공간 자료 판본</summary>
        <ul>{[...(summary.parcel_sources ?? []), ...(summary.building_sources ?? [])].map(ref =>
          <li key={ref.edition}>{ref.edition} · 기준일 {ref.reference_date ?? '미확인'}</li>)}</ul>
      </details>
      <p>겹치는 도형은 전체 면적으로 한 번씩 집계합니다. 건물 도형의 수집 범위와 등록 건물 수는 별도 확인이 필요합니다.</p>
    </div>}
  </section>;
}
