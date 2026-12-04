import { GroupedNumberInput } from './GroupedNumberInput';
import { useEffect, useState } from 'react';
import type { ReviewRequest } from '../../contracts';

type Account = { economic_total: {value: number | null; status: string; [key: string]: unknown}; cash_total: {value: number | null; status: string; [key: string]: unknown}; weights: unknown; basis_note: string; vat_basis: string };
type Budget = { coverage: string; scope_note: string; revenues: Record<string, Account>; costs: Record<string, Account>; base_evidence: Record<string, Record<string, unknown>> };
const labels: Record<string,string> = {member:'조합원 수입', rental:'임대 수입', other:'기타', land_rights:'토지·권리', relocation:'이주', indirect:'간접비', tax:'세금', contingency:'예비비', construction:'직접 공사비'};
const date = () => new Date().toISOString().slice(0, 10);
const amount = (text: string) => {
  if (!/^(0|[1-9]\d*)$/.test(text) || !Number.isSafeInteger(Number(text))) throw Error('금액은 0 이상의 정수 원으로 입력하세요. 빈칸은 미확인입니다.');
  return Number(text);
};
export function applyAccountInputs(request: ReviewRequest, draft: Record<string,string>): ReviewRequest {
    const next = structuredClone(request); const b = next.budget as unknown as Budget;
    const periods = Array.isArray(next.scenario.periods) ? next.scenario.periods : [];
    const scope: any = structuredClone(next.semantic_scope ?? {version:'x1-finance-input-1', source_ref:'user-confirmed-account-classification', revenue_kinds:{}, cost_finance:{}});
    for (const side of ['revenues','costs'] as const) for (const [key,a] of Object.entries(b[side])) {
      const original = JSON.stringify(a);
      for (const field of ['economic_total','cash_total'] as const) {
        const input = draft[`${side}.${key}.${field}`]; const previous = a[field];
        if (input === '') a[field] = {...previous,value:null,status:'unknown'};
        else { const n=amount(input); if (previous.value !== n || previous.status === 'unknown') { const {source_ref: _source,...rest}=previous; a[field]={...rest,value:n,status:'assumed',unit:'KRW',as_of:date(),note:'사용자 입력 시나리오 가정'}; } }
      }
      if (a.vat_basis !== draft[`${side}.${key}.vat`]) {
        for (const field of ['economic_total','cash_total'] as const) {
          if (a[field].status === 'observed' || a[field].status === 'derived') {
            const {source_ref: _source, ...rest} = a[field];
            a[field] = {...rest, status:'assumed', as_of:date(), note:'사용자가 VAT 범위를 변경한 시나리오 가정'};
          }
        }
      }
      a.vat_basis=draft[`${side}.${key}.vat`];
      if (JSON.stringify(a) !== original) a.basis_note='사용자 확인 모델 계정 범위';
      const classification=draft[`${side}.${key}.classification`];
      if (side === 'revenues') scope.revenue_kinds[key]=classification;
      else {
        const current = scope.cost_finance[key]; const includes = classification === 'unknown' ? null : classification === 'true';
        if (!current || current.includes_finance !== includes || current.vat_basis !== a.vat_basis)
          scope.cost_finance[key]={includes_finance:includes, evidence_ref:'user-confirmed-'+key, periods, vat_basis:a.vat_basis};
      }
    }
    for (const key of ['general_sale','commercial','construction']) {
      const previous=b.base_evidence[key]; const nextVat=draft[`base.${key}.vat`];
      b.base_evidence[key]={...previous, vat_basis:nextVat};
      if (previous.status === 'unknown' || previous.vat_basis !== nextVat) b.base_evidence[key]={...b.base_evidence[key],status:'assumed',source_ref:'user-confirmed-'+key,as_of:date(),note:'사용자가 확인한 시나리오 산정 범위'};
    }
    const classification=draft['base.construction.classification'];
    const constructionIncludes = classification==='unknown'?null:classification==='true';
    const existingConstruction = scope.cost_finance.construction;
    if (!existingConstruction || existingConstruction.includes_finance !== constructionIncludes || existingConstruction.vat_basis !== b.base_evidence.construction.vat_basis)
      scope.cost_finance.construction={includes_finance:constructionIncludes,evidence_ref:'user-confirmed-construction',periods,vat_basis:b.base_evidence.construction.vat_basis};
    if (b.coverage !== draft.coverage) b.scope_note='사용자 확인 모델 계정 범위; 실제 완결성 미검증';
    b.coverage=draft.coverage;
    if (draft.commercial !== '' && !/^\d{1,12}(\.\d{1,6})?$/.test(draft.commercial)) throw Error('상가 단가는 0 이상의 숫자와 소수점 6자리까지 입력하세요.');
    next.scenario.commercial_price_krw_m2 = draft.commercial === '' ? null : draft.commercial;
    next.semantic_scope=scope; return next;
}
export function AccountInputs({ request, disabled, onEdit, onDirtyChange }: { request: ReviewRequest; disabled: boolean; onEdit: (value: ReviewRequest) => void; onDirtyChange: (dirty: boolean) => void }) {
  const budget = request.budget as unknown as Budget;
  const initial = () => {
    const v: Record<string,string> = {coverage: budget.coverage, commercial: String(request.scenario.commercial_price_krw_m2 ?? '')};
    const scope = request.semantic_scope as any;
    for (const side of ['revenues','costs'] as const) for (const [key,a] of Object.entries(budget[side])) {
      for (const field of ['economic_total','cash_total'] as const) v[`${side}.${key}.${field}`] = a[field].status === 'unknown' ? '' : String(a[field].value ?? '');
      v[`${side}.${key}.vat`] = a.vat_basis;
      v[`${side}.${key}.classification`] = side === 'revenues' ? scope?.revenue_kinds?.[key] ?? 'unknown' : String(scope?.cost_finance?.[key]?.includes_finance ?? 'unknown');
    }
    for (const key of ['general_sale','commercial','construction']) v[`base.${key}.vat`] = String(budget.base_evidence[key].vat_basis ?? 'not_applicable');
    v['base.construction.classification'] = String(scope?.cost_finance?.construction?.includes_finance ?? 'unknown');
    return v;
  };
  const [base] = useState(initial); const [draft,setDraft] = useState(base); const [error,setError] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const dirty = JSON.stringify(base) !== JSON.stringify(draft);
  useEffect(() => { onDirtyChange(dirty); return () => onDirtyChange(false); }, [dirty, onDirtyChange]);
  const change = (key: string, value: string) => setDraft(d => ({...d,[key]:value}));
  const vat = (key: string) => <select value={draft[key]} onChange={e => change(key,e.target.value)}><option value="not_applicable">해당 없음</option><option value="included">VAT 포함</option><option value="excluded">VAT 별도</option></select>;
  return <details><summary>수입·비용 계정과 분류</summary><form onSubmit={e => { e.preventDefault(); if (!confirmed) return; try {
    const next = applyAccountInputs(request, draft); setError(''); onEdit(next);
  } catch (reason) { setError(reason instanceof Error ? reason.message : '입력을 확인하세요.'); } }}>
    <fieldset disabled={disabled}><p>빈칸은 미확인입니다. 해당 없는 항목은 경제·현금 총액에 각각 0을 직접 입력하세요. 수입 분류와 비용의 금융비 포함 여부를 확인해야 합니다.</p>
    <label>상가 단가 (원/㎡)<GroupedNumberInput decimals={6} value={draft.commercial} onRawChange={value=>change('commercial',value)} /></label>
    {(['revenues','costs'] as const).map(side => Object.keys(budget[side]).map(key => <fieldset key={side+key}><legend>{side==='revenues'?'수입':'비용'} · {labels[key] ?? key}</legend>
      {(['economic_total','cash_total'] as const).map(field => <label key={field}>{field==='economic_total'?'경제 총액':'현금 총액'} (원)<GroupedNumberInput value={draft[`${side}.${key}.${field}`]} onRawChange={value=>change(`${side}.${key}.${field}`,value)} /></label>)}
      <label>VAT {vat(`${side}.${key}.vat`)}</label>
      <label>{side==='revenues'?'수입 분류':'금융비 포함 여부'}<select value={draft[`${side}.${key}.classification`]} onChange={e=>change(`${side}.${key}.classification`,e.target.value)}><option value="unknown">미확인</option>{side==='revenues'?<><option value="nonrefundable">환급 의무 없음</option><option value="refundable">환급 가능</option></>:<><option value="false">금융비 제외</option><option value="true">금융비 포함</option></>}</select></label>
    </fieldset>))}
    {(['general_sale','commercial','construction'] as const).map(key => <label key={key}>{key} VAT {vat(`base.${key}.vat`)}</label>)}
    <label>직접 공사비 금융비 포함 여부<select value={draft['base.construction.classification']} onChange={e=>change('base.construction.classification',e.target.value)}><option value="unknown">미확인</option><option value="false">금융비 제외</option><option value="true">금융비 포함</option></select></label>
    <label>계정 범위<select value={draft.coverage} onChange={e=>change('coverage',e.target.value)}><option value="partial">부분 입력</option><option value="declared_complete">모델 범위 완결을 직접 확인</option></select></label>
    <label><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)} />입력한 계정과 기본 매출·공사비의 VAT 및 범위를 시나리오 가정으로 확인합니다.</label>
    <button type="submit" disabled={!dirty || !confirmed}>계정 가정 적용</button>{error && <p role="alert">{error}</p>}</fieldset></form></details>;
}
