import { useEffect, useState } from 'react';
import type { ReviewRequest } from '../../contracts';

export function ConstructionPricing({ request, disabled, onEdit, onDirtyChange }: {
  request: ReviewRequest; disabled: boolean; onEdit: (request: ReviewRequest) => void;
  onDirtyChange?: (dirty: boolean) => void;
}) {
  const record = request.p33_construction_total;
  const explicit = !!record && typeof record === 'object' && 'value' in record;
  const [mode,setMode] = useState(explicit ? 'total' : 'rate');
  const original = String((explicit ? record.value : request.scenario.construction_rate_krw_m2) ?? '');
  const [value,setValue] = useState(original);
  const [note,setNote] = useState('');
  const dirty = mode !== (explicit ? 'total' : 'rate') || value !== original || Boolean(note.trim());
  useEffect(() => { onDirtyChange?.(dirty); }, [dirty, onDirtyChange]);
  const canSave = mode === 'total' ? /^(0|[1-9]\d{0,14})$/.test(value) && !!note.trim() :
    (explicit || value !== original) && /^\d{1,12}(\.\d{1,6})?$/.test(value);
  return <details>
    <summary>공사비 산정 기준</summary>
    <p>현재 {explicit ? '입력한 공사비 총액' : '면적 × 단가'} 방식을 사용합니다. 저장 후 재계산하면 새 기준 Run에서 역산할 수 있습니다.</p>
    <fieldset disabled={disabled}>
      <legend>시나리오 공사비</legend><div className="p33-form">
        <label>산정 기준<select value={mode} onChange={e=>{setMode(e.target.value);setValue('');}}>
          <option value="rate">면적 × 단가</option><option value="total">공사비 총액 가정</option></select></label>
        <label>{mode==='total'?'공사비 총액 (원)':'공사비 단가 (원/㎡)'}<input inputMode="decimal"
          value={value} onChange={e=>setValue(e.target.value)}/></label>
        {mode==='total' && <label>가정 또는 출처 메모<input value={note} maxLength={200} onChange={e=>setNote(e.target.value)}/></label>}
        <button type="button" disabled={!canSave} onClick={()=>{
          const next = structuredClone(request);
          if (mode==='total') {
            next.scenario.construction_rate_krw_m2=null;
            const previous = explicit ? record : null;
            next.p33_construction_total={unit:'KRW',status:'assumed',value:Number(value),
              as_of:new Date().toISOString().slice(0,10),note:note.trim(),
              ...(previous && 'source_ref' in previous && typeof previous.source_ref==='string' ? {source_ref:previous.source_ref} : {})};
          } else {
            delete next.p33_construction_total;
            next.scenario.construction_rate_krw_m2=value;
          }
          onEdit(next);
        }}>공사비 기준 저장</button>
      </div>
    </fieldset>
  </details>;
}
