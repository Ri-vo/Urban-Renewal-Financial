import { useEffect, useRef, useState } from 'react';
import { z } from 'zod';

const schema = z.object({ parcel_count: z.number(), parcel_area_m2: z.number().nullable(), missing_pnus: z.array(z.string()),
  duplicate_geometry_pnus: z.array(z.string()), building_state: z.enum(['partial', 'unavailable', 'outside_or_missing']),
  mapped_building_count: z.number().nullable(), geometry_footprint_m2: z.number().nullable(),
  building_use_distribution: z.array(z.object({ category: z.string(), count: z.number() })) });
type Summary = z.infer<typeof schema>;
const format = (value: number | null) => value === null ? '미확인' : value.toLocaleString('ko-KR');

export function SpatialAnalysisPanel({ selection, onArea }: {
  selection: string; onArea?: (area: number | null, selection: string) => void;
}) {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [message, setMessage] = useState('');
  const sequence = useRef(0);
  useEffect(() => {
    setSummary(null);
    setMessage('');
    return () => { sequence.current++; };
  }, [selection]);
  async function load() {
    const id = ++sequence.current;
    onArea?.(null, selection);
    setMessage('공간 집계 조회 중');
    try {
      const response = await fetch('/api/atlas/spatial-summary', { method: 'POST',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pnus: selection.split(',') }) });
      if (!response.ok) throw new Error();
      const value = schema.parse(await response.json());
      if (id === sequence.current) {
        setSummary(value);
        onArea?.(value.parcel_area_m2, selection);
        setMessage('');
      }
    } catch {
      if (id === sequence.current) setMessage('공간 집계를 사용할 수 없습니다. 선택은 유지됩니다.');
    }
  }
  return <section aria-label="선택 필지 공간 분석" className="cv-panel">
    <h3>선택 필지 공간 분석</h3>
    <p>Atlas에서 선택한 필지 {selection ? selection.split(',').length : 0}건 · 사업지 공식 범위와 별도</p>
    <button type="button" className="peak-button" disabled={!selection || selection.split(',').length > 1000} onClick={() => void load()}>공간 집계 조회</button>
    {message && <p role="status">{message}</p>}
    {summary && <div>
      <p>집계된 필지 {summary.parcel_count}건 · 면적 {format(summary.parcel_area_m2)} m² · 미조회 {summary.missing_pnus.length}건</p>
      {summary.duplicate_geometry_pnus.length > 0 && <p>같은 도형을 가진 필지가 있어 면적 합계를 확인할 수 없습니다.</p>}
      {summary.building_state === 'partial' ? <>
        <p>지도 건물 도형 {summary.mapped_building_count}건 · 도형 전체 면적 {format(summary.geometry_footprint_m2)} m²</p>
        <p>용도 분류 {summary.building_use_distribution.map(row => `${row.category} ${row.count}건`).join(', ') || '교차 도형 없음'}</p>
      </> : <p>선택 범위의 건물 도형을 확인할 수 없습니다.</p>}
      <p>선택 필지와 면적이 겹치는 도형을 한 번씩 전체 면적으로 집계합니다. 등록 건물 수와 공식 건축면적은 별도이며 원천 범위와 누락은 미확인입니다.</p>
    </div>}
  </section>;
}
