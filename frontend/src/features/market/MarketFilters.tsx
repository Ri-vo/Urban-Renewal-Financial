import type { FormEvent } from 'react';

export const defaultFilters = {
  scope: 'primary', months: '12', radius_m: '', area_min: '', area_max: '',
  age_min: '', age_max: '', property_type: 'apartment', area_m2: '',
};
export type Filters = typeof defaultFilters;

export function FilterForm({ draft, setDraft, submit, reset, loading, districtOnly = false, geographic = false }: {
  draft: Filters; setDraft: (next: Filters) => void; submit: (e: FormEvent) => void; reset: () => void; loading: boolean; districtOnly?: boolean; geographic?: boolean;
}) {
  const range = (keys: ['area_min', 'area_max'] | ['age_min', 'age_max'], title: string, unit: string, min: number, step: number, hints?: [string, string]) =>
    <fieldset className="p32-range">
      <legend>{title} ({unit})</legend>
      {keys.map((key, index) => {
        const label = `${index === 0 ? '최소' : '최대'} ${title} (${unit})`;
        return <label key={key}><span className="peak-sr-only">{label}</span><input type="number" min={min} step={step}
          value={draft[key]} placeholder={hints?.[index] ?? (index === 0 ? '최소' : '최대')}
          onChange={e => setDraft({ ...draft, [key]: e.target.value })} /></label>;
      })}
    </fieldset>;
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
    {draft.scope !== 'district' && <label>반경 (m)<input type="number" min={1} step={1} value={draft.radius_m}
      placeholder={draft.scope === 'relaxed' ? '기본 1500' : '기본 1000'}
      onChange={e => setDraft({ ...draft, radius_m: e.target.value })} /></label>}
    {range(['area_min', 'area_max'], '전용면적', '㎡', 0.0001, 0.0001, ['기본 59', '기본 85'])}
    {range(['age_min', 'age_max'], '건축연령', '년', 0, 1)}
    {!geographic && <label>가정 전용면적 (㎡)<input type="number" min={10} max={500} step={0.0001}
      value={draft.area_m2} onChange={e => setDraft({ ...draft, area_m2: e.target.value })} /></label>}
    <div className="p32-filter-actions">
    <button type="submit" data-testid="market-filter-submit" disabled={loading}>필터 적용</button>
    <button type="button" className="secondary" onClick={reset}>초기화</button>
    </div>
  </fieldset></form>;
}
