import { useEffect, useState } from 'react';
import type { ProjectReview, ReviewRequest } from '../../contracts';
import { evidenceUrl } from '../evidence/evidence-reader';
import type { ParcelAreaReference } from './SpatialAnalysisPanel';
import { Button } from '../../previews/evidence-and-claims/primitives';
import { areaFields, blankProduct, developmentDraft, developmentRequest, productLabels } from './development-draft';

export function DevelopmentEditor({ request, locked, onDirty, onApply, selectedParcelArea, project }: {
  request: ReviewRequest; locked: boolean; selectedParcelArea?: ParcelAreaReference; project?: ProjectReview; onDirty: (dirty: boolean) => void;
  onApply: (request: ReviewRequest) => Promise<void>;
}) {
  const regionalFar = project?.regional_evidence?.assumptions.assumed_far_percent;
  const [base] = useState(() => {
    const initial = developmentDraft(request);
    if (regionalFar && Array.isArray(request.plan.evidence_ids) && request.plan.evidence_ids.includes(regionalFar.evidence_id)) {
      initial.references.regionalFar = [regionalFar.evidence_id];
    }
    return initial;
  });
  const [draft, setDraft] = useState(base);
  const [error, setError] = useState('');
  const dirty = JSON.stringify(base) !== JSON.stringify(draft);
  useEffect(() => { onDirty(dirty); return () => onDirty(false); }, [dirty, onDirty]);
  const planReferences = (project?.observations ?? []).filter(row =>
    row.kind === 'approved_plan' && row.verification === 'reviewed' && row.source_sha256 && row.reference_date
    && ['건축면적', '총연면적'].includes(row.label) && row.unit === '㎡'
    && /^\d{1,16}(\.\d{1,8})?$/.test(String(row.value)) && Number(row.value) > 0);
  const patch = (changes: Partial<typeof draft>) => setDraft(previous => ({ ...previous, ...changes }));
  async function apply() {
    try {
      setError('');
      await onApply(developmentRequest(request, base, draft));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '입력을 확인하세요.');
    }
  }
  return <details className="cv-spatial-disclosure cv-development-editor" open={dirty || undefined}><summary>면적·주택형 상세 편집</summary>
    <form className="cv-stack" onSubmit={event => { event.preventDefault(); if (!locked && dirty) void apply(); }}>
      <fieldset disabled={locked}>
        <legend>개발 면적 가정</legend>
        <p>비율로 계산하려면 대지면적 가정을 입력하세요. 면적 모드를 바꾸면 해당 입력을 다시 지정합니다. 변경한 물량에는 기존 문서 연면적 대신 수정안 면적을 사용합니다.</p>
        {project?.regional_evidence && selectedParcelArea !== undefined &&
          <p>선택 필지 면적은 해당 필지의 공간 조회값입니다. 사업 전체 대지면적은 별도로 입력하세요.</p>}
        {!project?.regional_evidence && selectedParcelArea !== undefined && <button type="button" onClick={() =>
          setDraft(previous => ({ ...previous, area: { ...previous.area, legal_site_area_m2: selectedParcelArea.area.toFixed(4) },
            references: { ...previous.references, parcel: selectedParcelArea.evidenceIds } }))}>
          선택 필지 합계 {selectedParcelArea.area.toLocaleString('ko-KR')} ㎡를 대지면적 가정에 입력
        </button>}
        {planReferences.length > 0 && <details><summary>인가 문서에서 개발 면적 참고</summary>
          <ul>{planReferences.map((row, i) => {
            const url = evidenceUrl(row.source_url);
            const key = row.label === '건축면적' ? 'footprint' : 'gfa';
            const ref = [`planning-${key}|${row.edition}|${row.document_id}|${row.reference_date}|${row.source_sha256}`];
            return <li key={i}>{url ? <a href={url} target="_blank" rel="noopener noreferrer">{row.document_id}</a> : row.document_id}
              {' · '}{row.reference_date} · {row.scope}{' '}
              <button type="button" onClick={() => setDraft(previous => ({
                ...previous,
                ...(key === 'footprint' ? { bcr: String(row.value), bcrMode: 'area' }
                  : { area: { ...previous.area, assumed_total_gfa_m2: String(row.value) } }),
                references: { ...previous.references, [key]: ref },
              }))}>{row.label} {row.value} ㎡를 가정에 입력</button></li>;
          })}</ul></details>}
        <label>건축면적 입력 방식 <select value={draft.bcrMode} onChange={e => patch({ bcrMode: e.target.value, bcr: '', references: { ...draft.references, footprint: [] } })}>
          <option value="area">직접 면적</option><option value="ratio">건폐율 가정</option>
        </select></label>
        <label>{draft.bcrMode === 'ratio' ? '건폐율 가정 (%)' : '건축면적 (㎡)'} <input inputMode="decimal" value={draft.bcr} onChange={e => patch({ bcr: e.target.value, references: { ...draft.references, footprint: [] } })} /></label>
        {regionalFar && <button type="button" onClick={() => patch({ farMode: 'ratio', far: regionalFar.value,
          references: { ...draft.references, regionalFar: [regionalFar.evidence_id] } })}>
          공개 신축 용적률 {regionalFar.value}%를 가정에 입력
        </button>}
        <label>용적률 산정 연면적 입력 방식 <select value={draft.farMode} onChange={e => patch({ farMode: e.target.value, far: '',
          references: { ...draft.references, regionalFar: [] } })}>
          <option value="components">구성 면적 합계</option><option value="area">직접 면적</option><option value="ratio">용적률 가정</option>
        </select></label>
        {draft.farMode !== 'components' && <label>{draft.farMode === 'ratio' ? '용적률 가정 (%)' : '용적률 산정 연면적 (㎡)'}
          <input inputMode="decimal" value={draft.far} onChange={e => patch({ far: e.target.value,
            references: { ...draft.references, regionalFar: [] } })} /></label>}
        <div className="fields">{areaFields.map(([key, label]) => <label key={key}>{label}<input inputMode="decimal" value={draft.area[key]}
          onChange={e => patch({ area: { ...draft.area, [key]: e.target.value }, references: {
            ...draft.references, ...(key === 'legal_site_area_m2' ? { parcel: [] } :
              key === 'assumed_total_gfa_m2' ? { gfa: [] } : {}),
          } })} /></label>)}</div>
        <label>구성 면적 분류 <select value={draft.partition} onChange={e => patch({ partition: e.target.value })}>
          <option value="unknown">미확인</option><option value="synthetic_assumed">사용자 구성 가정</option>
          {base.partition === 'documented_partition' && <option value="documented_partition">문서 기준 구성</option>}
        </select></label>
        <label>공사비 기준면적 <select value={draft.basis} onChange={e => patch({ basis: e.target.value })}>
          <option value="">미지정</option><option value="total_gfa_m2">총연면적</option><option value="explicit">별도 공사비 기준면적</option>
        </select></label>
        <label>사업유형 범위 (벤치마크 판정) <select value={draft.scopeType} onChange={e => patch({ scopeType: e.target.value })}>
          <option value="">카탈로그/미지정</option>
          <option value="redevelopment">재개발 (주거)</option>
          <option value="reconstruction">재건축 (주거)</option>
          <option value="small_scale">소규모정비·가로주택</option>
          <option value="urban_env_residential">도시정비형 (주거 30세대 이상)</option>
          <option value="urban_env_non_residential">도시정비형 (비주거/복합 미확인)</option>
          <option value="residential_improvement">주거환경개선</option>
          <option value="non_residential">비주거</option>
        </select></label>
        <label>최고 지상층수 (층) <input inputMode="numeric" value={draft.aboveFloors} onChange={e => patch({ aboveFloors: e.target.value })} /></label>
        <label>최고 지하층수 (층) <input inputMode="numeric" value={draft.belowFloors} onChange={e => patch({ belowFloors: e.target.value })} /></label>
      </fieldset>
      <fieldset disabled={locked}>
        <legend>주택 공급과 배분</legend>
        <p>주택형별 일반분양 세대수와 조합원·임대 총량을 입력하세요. 변경한 면적의 공급·계약 면적은 구성 면적으로 계산합니다. 새 주택형과 다시 가격을 지정해야 하는 항목은 사업수지에서 입력할 수 있습니다.</p>
        {draft.products.map((row, index) => <fieldset key={index}>
          <legend>주택형 {index + 1}</legend>
          {(['id', 'units', 'private_m2', 'common_m2', 'other_common_m2'] as const).map((key, i) =>
            <label key={key}>{i === 0 ? '주택형 이름' : productLabels[i - 1]}<input value={row[key]} inputMode={i === 0 ? 'text' : i === 1 ? 'numeric' : 'decimal'}
              onChange={event => patch({ products: draft.products.map((item, j) => j === index ? { ...item, [key]: event.target.value } : item) })} /></label>)}
          <Button type="button" onClick={() => patch({ products: draft.products.filter((_, j) => j !== index) })}>주택형 삭제</Button>
        </fieldset>)}
        <Button type="button" onClick={() => patch({ products: [...draft.products, { ...blankProduct }] })}>주택형 추가</Button>
        <label>조합원 배정(보류분 포함)<input inputMode="numeric" value={draft.member} onChange={e => patch({ member: e.target.value })} /></label>
        <label>임대 배정<input inputMode="numeric" value={draft.rental} onChange={e => patch({ rental: e.target.value })} /></label>
      </fieldset>
      {error && <p className="bad" role="alert">{error}</p>}
      <div className="cv-studio-actions">
        <Button type="button" disabled={!dirty} onClick={() => { setDraft(base); setError(''); }}>편집 취소</Button>
        <Button type="submit" kind="primary" disabled={locked || !dirty}>개발 가정 적용</Button>
      </div>
    </form>
  </details>;
}
