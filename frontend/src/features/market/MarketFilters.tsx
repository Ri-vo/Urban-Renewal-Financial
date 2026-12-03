import type { FormEvent } from 'react';

export const defaultFilters = {
  scope: 'primary', months: '12', radius_m: '', area_min: '', area_max: '',
  age_min: '', age_max: '', property_type: 'apartment', area_m2: '',
};
export type Filters = typeof defaultFilters;

export function FilterForm({ draft, setDraft, submit, reset, loading, districtOnly = false, geographic = false }: {
  draft: Filters; setDraft: (next: Filters) => void; submit: (e: FormEvent) => void; reset: () => void; loading: boolean; districtOnly?: boolean; geographic?: boolean;
}) {
  return <form onSubmit={submit}><fieldset className="p32-filter" disabled={loading}>
    <label>공간 기준<select value={draft.scope} onChange={e => setDraft({ ...draft, scope: e.target.value, radius_m: '' })}>
      {!districtOnly && <><option value="primary">기본 반경</option><option value="relaxed">완화 반경</option></>}<option value="district">행정구</option>
    </select></label>
    <label>거래 기간<select value={draft.months} onChange={e => setDraft({ ...draft, months: e.target.value })}>
      <option value="6">6개월</option><option value="12">12개월</option><option value="24">24개월</option>
    </select></label>
    {!geographic && <label>주택 유형<select value={draft.property_type} onChange={e => setDraft({ ...draft, property_type: e.target.value })}>
      <option value="apartment">아파트</option><option value="officetel">오피스텔 · 미지원</option>
      <option value="other">기타 · 미지원</option>
    </select></label>}
    {([
      ['radius_m', '반경 (m)', 1, 1],
      ['area_min', '최소 전용면적 (㎡)', 0.0001, 0.0001], ['area_max', '최대 전용면적 (㎡)', 0.0001, 0.0001],
      ['age_min', '최소 건축연령 (년)', 0, 1], ['age_max', '최대 건축연령 (년)', 0, 1],
      ['area_m2', '가정 전용면적 (㎡)', 10, 0.0001],
    ] as const).filter(([key]) => !geographic || key !== 'area_m2').map(([key, label, min, step]) =>
      <label key={key}>{label}<input type="number" min={min} step={step} value={draft[key]}
        disabled={key === 'radius_m' && draft.scope === 'district'} max={key === 'area_m2' ? 500 : undefined}
        placeholder={key === 'area_min' ? '기본 59' : key === 'area_max' ? '기본 85'
          : key === 'radius_m' && draft.scope !== 'district' ? (draft.scope === 'relaxed' ? '기본 1500' : '기본 1000') : undefined}
        onChange={e => setDraft({ ...draft, [key]: e.target.value })} /></label>)}
    <button type="submit" data-testid="market-filter-submit" disabled={loading}>필터 적용</button>
    <button type="button" className="secondary" onClick={reset}>선택 초기화</button>
  </fieldset></form>;
}
