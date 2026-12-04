import { GroupedNumberInput } from './GroupedNumberInput';
import { useEffect, useState } from 'react';
import { z } from 'zod';
import type { ReviewRequest } from '../../contracts';
import { Button } from '../../previews/evidence-and-claims/primitives';

const rowsSchema = z.array(z.looseObject({ row_id: z.string(), type_id: z.string(),
  units: z.int().nonnegative().nullable(), price_krw: z.int().nonnegative().nullable() })).nullable();

export function HousingPrices({ request, locked, onDirty, onApply }: {
  request: ReviewRequest; locked: boolean; onDirty: (dirty: boolean) => void;
  onApply: (request: ReviewRequest) => Promise<void>;
}) {
  const rows = rowsSchema.safeParse(request.scenario.price_rows).data ?? [];
  const [prices, setPrices] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const dirty = Object.keys(prices).length > 0;
  useEffect(() => { onDirty(dirty); return () => onDirty(false); }, [dirty, onDirty]);
  if (!rows.length) return null;
  return <details className="cv-panel" open={dirty || undefined}><summary>일반분양 주택형별 가격</summary>
    <form onSubmit={async event => {
      event.preventDefault();
      if (!dirty || locked) return;
      const changed = rows.map(row => ({ ...row, price_krw: prices[row.row_id] === undefined
        ? row.price_krw : prices[row.row_id] === '' ? null : Number(prices[row.row_id]) }));
      if (Object.values(prices).some(value => value !== '' && (!/^\d+$/.test(value) || !Number.isSafeInteger(Number(value))))) {
        setError('가격을 원 단위의 0 이상 정수로 입력하세요.');
        return;
      }
      const base = request.budget.base_evidence as Record<string, Record<string, unknown>>;
      try {
        setError('');
        await onApply({ ...request, scenario: { ...request.scenario, price_rows: changed },
          budget: { ...request.budget, base_evidence: { ...base, general_sale: {
            ...base.general_sale, status: 'assumed', note: '사용자가 주택형별 일반분양 가격을 입력했습니다.',
          } } } });
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : '가격을 적용하지 못했습니다.');
      }
    }}>
      <fieldset disabled={locked}>
        <legend>분양 단가 (원/세대)</legend>
        {rows.map(row => <label key={row.row_id}>{row.type_id} · {String(row.floor ?? row.row_id)} · {row.units ?? '미확인'}세대
          <GroupedNumberInput placeholder="미입력" value={prices[row.row_id] ?? row.price_krw ?? ''}
            onRawChange={next => { setPrices(previous => {
              const entries = { ...previous };
              if (next === String(row.price_krw ?? '')) delete entries[row.row_id];
              else entries[row.row_id] = next;
              return entries;
            }); }} />
        </label>)}
      </fieldset>
      {error && <p role="alert">{error}</p>}
      <Button type="button" disabled={!dirty} onClick={() => { setPrices({}); setError(''); }}>편집 취소</Button>{' '}
      <Button type="submit" kind="primary" disabled={locked || !dirty}>가격 적용</Button>
    </form>
  </details>;
}
