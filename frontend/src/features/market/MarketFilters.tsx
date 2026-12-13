import type { FormEvent } from 'react';

export const defaultFilters = {
  scope: 'primary', months: '12', radius_m: '', area_min: '', area_max: '',
  age_min: '', age_max: '', property_type: 'apartment', area_m2: '',
};
export type Filters = typeof defaultFilters;

export function formatRadius(metres: number) {
  return metres >= 1000 ? `${(metres / 1000).toLocaleString('ko-KR', { maximumFractionDigits: 3 })}km` : `${metres.toLocaleString('ko-KR')}m`;
}

export function appliedConditions(filters: Record<string, unknown>, districtLabel?: string) {
  const { months, scope, radius_m: radius, area_min: minArea, area_max: maxArea, age_min: minAge, age_max: maxAge } = filters;
  return [
    scope === 'district' ? districtLabel || '행정구' : typeof radius === 'number' && `반경 ${formatRadius(radius)}`,
    typeof months === 'number' && `최근 ${months}개월`,
    typeof minArea === 'string' && typeof maxArea === 'string' && `전용 ${minArea}~${maxArea}㎡`,
    typeof minAge === 'number' && typeof maxAge === 'number' ? `건축연령 ${minAge}~${maxAge}년`
      : typeof minAge === 'number' ? `건축연령 ${minAge}년 이상`
      : typeof maxAge === 'number' && `건축연령 ${maxAge}년 이하`,
  ].filter(Boolean).join(' · ');
}

export function FilterForm({ draft, setDraft, submit, reset, loading, applied, appliedDistrict, appliedSummary, appliedPeriod, submitted, changed = false, districtOnly = false, geographic = false }: {
  draft: Filters; setDraft: (next: Filters) => void; submit: (e: FormEvent) => void; reset: () => void; loading: boolean; applied?: Record<string, unknown>; appliedDistrict?: string; appliedSummary?: string; appliedPeriod?: string; submitted?: Partial<Filters>; changed?: boolean; districtOnly?: boolean; geographic?: boolean;
}) {
  const range = (keys: ['area_min', 'area_max'] | ['age_min', 'age_max'], title: string, unit: string, min: number, step: number, hints?: [string, string]) =>
    <div className="p32-range" role="group" aria-label={`${title} (${unit})`}>
      <span>{title} ({unit})</span>
      <div className="p32-range-inputs">
        {keys.map((key, index) => {
          const bound = index === 0 ? '최소' : '최대';
          return <div className="p32-range-part" key={key}>
            {index === 1 && <span aria-hidden="true">~</span>}
            <label><span className="peak-sr-only">{bound} {title} ({unit})</span>
              <input type="number" min={min} step={step} value={draft[key]} placeholder={hints?.[index] ?? bound}
                className={changed && submitted && draft[key] !== (submitted[key] ?? '') ? 'p32-edit-pending' : undefined}
                onChange={e => setDraft({ ...draft, [key]: e.target.value })} />
            </label>
          </div>;
        })}
      </div>
    </div>;
  const conditions = appliedSummary ?? (applied && appliedConditions(applied, appliedDistrict));
  return <form className="p32-filter-form" onSubmit={submit}>
    <fieldset className={draft.scope === 'district' ? 'p32-filter p32-filter-district' : 'p32-filter'} disabled={loading}>
      <legend className="peak-sr-only">시장가격 조회 조건</legend>
      <div className="p32-filter-primary">
        <label>공간 기준<select value={draft.scope} onChange={e => setDraft({ ...draft, scope: e.target.value, radius_m: '' })}>
          {!districtOnly && <><option value="primary">기본 반경</option><option value="relaxed">완화 반경</option></>}
          <option value="district">행정구</option>
        </select></label>
        {draft.scope !== 'district' && <label>반경 (km)<input type="number" min={0.001} max={1.5} step={0.001} value={draft.radius_m === '' ? '' : Number(draft.radius_m) / 1000}
          placeholder={draft.scope === 'relaxed' ? '1.5' : '1.0'}
          onChange={e => setDraft({ ...draft, radius_m: e.target.value === '' ? '' : String(Math.round(Number(e.target.value) * 1000)) })} /></label>}
        <label>거래 기간<select value={draft.months} onChange={e => setDraft({ ...draft, months: e.target.value })}>
          <option value="6">6개월</option><option value="12">12개월</option><option value="24">24개월</option>
        </select></label>
        {!geographic && <label>주택 유형<select value={draft.property_type} onChange={e => setDraft({ ...draft, property_type: e.target.value })}>
          <option value="apartment">아파트</option><option value="officetel">오피스텔 · 미지원</option>
          <option value="other">기타 · 미지원</option>
        </select></label>}
      </div>
      <div className="p32-filter-secondary">
        <div className="p32-filter-ranges">
          {range(['area_min', 'area_max'], '전용면적', '㎡', 0.0001, 0.0001, ['59', '85'])}
          {range(['age_min', 'age_max'], '건축연령', '년', 0, 1)}
        </div>
        <div className="p32-filter-actions">
          <button type="button" className="secondary" onClick={reset}>초기화</button>
          <button type="submit" data-testid="market-filter-submit">시장가격 조회</button>
        </div>
      </div>
      {!geographic && <details className="p32-filter-extra">
        <summary>{draft.area_m2 ? `가격 환산 면적 ${draft.area_m2}㎡` : '가격 환산 면적 설정'}</summary>
        <label>가격 환산 면적 (㎡, 선택)<input type="number" min={10} max={500} step={0.0001}
          value={draft.area_m2} placeholder="예: 84.9"
          onInvalid={e => { const details = e.currentTarget.closest('details'); if (details) details.open = true; }}
          onChange={e => setDraft({ ...draft, area_m2: e.target.value })} /></label>
      </details>}
    </fieldset>
    {(conditions || appliedPeriod) && <div className="p32-applied-summary" style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', flexWrap: 'wrap', columnGap: '16px', rowGap: '4px' }}>
      {conditions && <p className="p32-applied-conditions"><strong>현재 결과 기준</strong> · {conditions}</p>}
      {appliedPeriod && <p className="p32-applied-conditions" style={{ marginInlineStart: 'auto', whiteSpace: 'nowrap' }}><strong>실거래 기간</strong> · {appliedPeriod}</p>}
    </div>}
    {changed && <p className="p32-filter-pending" role="status">변경한 조건은 아직 적용되지 않았습니다.</p>}
  </form>;
}
