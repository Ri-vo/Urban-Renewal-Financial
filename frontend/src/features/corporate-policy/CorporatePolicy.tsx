import { useEffect, useRef, useState } from 'react';
import { LatestRequest, type createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { cloneProfile, evaluationMatches, importProfile, newId, newProfile, profileSchema, readProfileVersion, restoreProfiles, reverseTargets, type Evaluation, type PolicyCondition, type PolicyDisclosure, type Profile } from './policy-contract';

import { changeComparison, comparisonOf, describeCondition, editUnit, editValue, wireValue, type Comparison } from './policy-edit-values';

const ratioMetrics = new Set(['construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio']);
const names = {
  revenue: '일반분양 수입(R)',
  cost_before_finance: '직접공사비(C)',
  scoped_margin_before_finance: '금융 전 부분 수지 (R−C)',
  scoped_margin_after_finance: '금융 후 부분 수지 (R−C−F)',
  construction_cost_coverage_ratio: '공사비 커버리지 비율 (R/C)',
  construction_and_financing_cost_coverage_ratio: '공사·금융비 커버리지 비율 (R/(C+F))',
  additional_funding_required: '범위 내 추가 조달 필요액',
  remaining_funds: '범위 내 잔여 자금',
  finance_cost: '금융비용 (이자·수수료)',
  pre_financing_max_cash_shortfall: '금융 전 최대 누적 부족액',
  closing_cash: '종료 현금', maximum_cash_deficit: '최대 자금 부족',
  duration: '사업 기간' };
const reasons: Record<string, string> = { condition_met: '설정한 경계를 충족', condition_not_met: '설정한 경계를 벗어남',
  metric_unavailable: '현재 회계 범위에서 미산정', incompatible_scope_or_unit: '범위 또는 단위가 일치하지 않음',
  unsupported_metric: '지원하지 않는 지표', run_unavailable: '현재 Run 없음', incompatible_run: 'Run 단위 불일치',
  invalid_bounds: '기준값 오류', user_marked_not_applicable: '사용자가 적용 제외' };
const route = (id: string) => `#/decision/policy/${id}`;
const routeId = () => /^#\/decision\/policy\/([a-f0-9]{32})$/.exec(location.hash)?.[1] ?? null;
type Props = { api: ReturnType<typeof createApiClient>; session: Session | null; storageKey: string;
  onReturn?: () => void; onReverse: (target: { metric: string; op: string; value: string }) => void;
  onDisclosure: (policy: PolicyDisclosure | null) => void };

function PolicyBoundInput({ bound, unit, label, onChange }: {
  bound: NonNullable<PolicyCondition['lower']>; unit: PolicyCondition['unit']; label: string;
  onChange: (value: string) => void;
}) {
  const [raw, setRaw] = useState(() => editValue(bound.value, unit));
  const valid = wireValue(raw, unit) !== null;
  return <div className="cv-policy-value">
    <div className="cv-policy-value-control">
      <input type="text" inputMode={unit === 'ratio' ? 'text' : 'decimal'} aria-label={label} value={raw}
        aria-invalid={!valid} onChange={e => {
          const text = e.currentTarget.value;
          setRaw(text);
          onChange(wireValue(text, unit) ?? '');
        }} />
      <span>{editUnit(unit)}</span>
    </div>
    {!valid && <small className="bad">유효한 {editUnit(unit)} 값을 입력하세요.</small>}
  </div>;
}

export function CorporatePolicy({ api, session, storageKey, onReturn, onReverse, onDisclosure }: Props) {
  const key = 'p35:' + storageKey;
  const [restored] = useState(() => {
    try { return { profiles: restoreProfiles(sessionStorage, storageKey), valid: true }; }
    catch { return { profiles: [] as Profile[], valid: false }; }
  });
  const [profiles, setProfiles] = useState<Profile[]>(restored.profiles);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const managementMenu = useRef<HTMLDetailsElement>(null);
  const requestedVersion = useRef<{ profileId: string; version: number } | null>(null);
  const profilesRef = useRef(profiles);
  profilesRef.current = profiles;
  const [active, setActive] = useState<string | null>(routeId);
  const activeRef = useRef(active);
  activeRef.current = active;
  const [version, setVersion] = useState(1);
  const [draft, setDraft] = useState<Profile['versions'][number] | null>(null);
  const [result, setResult] = useState<Evaluation | null>(null);
  const [compared, setCompared] = useState<{ runKey: string; profileId: string; version: number; name: string; results: Evaluation['conditions'] }[]>([]);
  const [message, setMessage] = useState(restored.valid ? '' : '기존 프로필 저장소를 읽을 수 없어 덮어쓰지 않습니다. 새 기준은 파일로 내보내세요.');
  const [busy, setBusy] = useState(false);
  const pending = useRef(new LatestRequest());
  const fileSequence = useRef(0);
  const profile = profiles.find(p => p.id === active);
  const selected = profile?.versions.find(v => v.version === version);
  const runKey = session ? `${session.session_id}:${session.event_version}` : '';
  const currentResult = result && session && evaluationMatches(result, session.session_id, session.event_version, active, version) ? result : null;
  const currentComparisons = compared.filter(p => p.runKey === runKey && !!runKey);
  function cancelPending() { pending.current.invalidate(); setBusy(false); }
  function invalidate() { cancelPending(); setResult(null); onDisclosure(null); }
  useEffect(() => { if (!restored.valid) return; try { sessionStorage.setItem(key, JSON.stringify(profiles)); } catch { setMessage('이 탭에 기준을 저장할 수 없습니다. 파일로 내보내세요.'); } }, [key, profiles, restored.valid]);
  useEffect(() => { const changed = () => { const id = routeId(); if (!id) return; fileSequence.current++; try { sessionStorage.setItem(key + ':active', id); } catch { /* optional */ } if (activeRef.current !== id) { activeRef.current = id; invalidate(); setDraft(null); setActive(id); } };
    addEventListener('hashchange', changed); return () => removeEventListener('hashchange', changed); }, []);
  useEffect(() => { invalidate(); setCompared([]); }, [runKey]);
  useEffect(() => {
    const choice = requestedVersion.current;
    requestedVersion.current = null;
    setVersion(choice && choice.profileId === profile?.id && profile.versions.some(v => v.version === choice.version)
      ? choice.version : readProfileVersion(sessionStorage, storageKey, profile));
    setDraft(null); invalidate();
  }, [active]);
  useEffect(() => () => { fileSequence.current++; pending.current.invalidate(); }, []);
  function open(id: string) { invalidate(); location.hash = route(id); setActive(id); }
  function chooseVersion(profileId: string, next: number) {
    const target = profilesRef.current.find(p => p.id === profileId);
    if (!target?.versions.some(v => v.version === next)) return;
    try { sessionStorage.setItem(key + ':version:' + profileId, String(next)); } catch { /* optional */ }
    if (profileId === active) { setVersion(next); setDraft(null); invalidate(); }
    else {
      requestedVersion.current = { profileId, version: next };
      open(profileId);
    }
  }
  function closeManagement(focus = false) {
    const menu = managementMenu.current;
    if (!menu?.open) return;
    menu.open = false;
    if (focus) menu.querySelector('summary')?.focus();
  }
  useEffect(() => {
    const outside = (event: PointerEvent) => {
      if (event.target instanceof Node && !managementMenu.current?.contains(event.target)) closeManagement();
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && managementMenu.current?.open) {
        event.preventDefault(); closeManagement(true);
      }
    };
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', escape);
    return () => { document.removeEventListener('pointerdown', outside); document.removeEventListener('keydown', escape); };
  }, []);
  function add(p: Profile) { const current = profilesRef.current;
    if (current.length >= 30) { setMessage('프로필은 30개까지 보관할 수 있습니다.'); return; }
    if (current.some(existing => existing.id === p.id)) { setMessage('이미 존재하는 프로필입니다. 기존 기준은 유지됩니다.'); return; }
    const next = [...current, p]; profilesRef.current = next; setProfiles(next); open(p.id); }
  function save() {
    if (!profile || !draft) return;
    const next = { ...draft, version: profile.versions.length + 1 };
    const parsed = profileSchema.safeParse({ ...profile, versions: [...profile.versions, next] });
    if (!parsed.success) { setMessage('기준 이름, 조건 값 및 최소·최대 범위를 확인하세요.'); return; }
    const updated = profilesRef.current.map(p => p.id === profile.id ? parsed.data : p); profilesRef.current = updated; setProfiles(updated); setVersion(next.version); try { sessionStorage.setItem(key + ':version:' + profile.id, String(next.version)); } catch { /* optional */ } setDraft(null); invalidate(); setMessage('새 판본을 저장했습니다. 다시 평가하세요.');
  }
  async function run() {
    if (!session || !profile || !selected || busy) return;
    invalidate(); setBusy(true); setMessage('');
    await pending.current.run(async signal => {
      const baseline = await api.riskBaseline(session, signal);
      return api.evaluatePolicy(session, baseline, profile.id, selected.version, selected.conditions, signal);
    }, outcome => {
      setBusy(false);
      if ('value' in outcome) {
        const reply = outcome.value;
        setResult(reply);
        setCompared(previous => [...previous.filter(p => p.profileId !== profile.id || p.version !== selected.version),
          { runKey, profileId: profile.id, version: selected.version, name: selected.name, results: reply.conditions }]);
        onDisclosure({ profile_id: profile.id, version: selected.version, name: selected.name,
          perspective: selected.perspective, origin: selected.origin, conditions: selected.conditions });
      } else setMessage('현재 Run을 확인할 수 없습니다. Finance를 다시 계산하고 평가하세요.');
    });
  }
  function updateCondition(index: number, value: PolicyCondition) { if (!draft) return;
    setDraft({ ...draft, conditions: draft.conditions.map((c, i) => i === index ? value : c) }); }
  function download() { if (!profile) return; const blob = new Blob([JSON.stringify(profile, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = 'policy-profile.json'; a.click(); URL.revokeObjectURL(url); }
  const statusText = { met: '충족', not_met: '미충족', unknown: '확인 필요', not_applicable: '해당 없음' } as const;
  const statusTone = { met: 'ok', not_met: 'bad', unknown: 'sand', not_applicable: 'muted' } as const;
  const bound = describeCondition;
  const unitText = (unit: string) => unit === 'KRW' ? '원' : unit === 'month' ? '개월' : unit === 'ratio' ? '비율' : unit;
  const count = (rows: Evaluation['conditions'], required: boolean, status: string) => rows.filter(r => r.required === required && r.status === status).length;
  const settingsRequired = !!profile || !!active || !!onReturn || !!message || currentComparisons.length > 0;
  const showSettings = settingsRequired || settingsOpen;
  const importControl = <label className="cv-file-button">가져오기<input type="file" accept="application/json,.json" aria-label="프로필 가져오기" onChange={e => {
    const file = e.currentTarget.files?.[0]; e.currentTarget.value = '';
    closeManagement(true);
    if (!file) return;
    if (file.size > 200_000) { setMessage('파일 크기 제한을 초과했습니다.'); return; }
    const sequence = ++fileSequence.current;
    void file.text().then(text => { if (sequence === fileSequence.current) add(importProfile(text)); })
      .catch(() => { if (sequence === fileSequence.current) setMessage('파일이 손상되었거나 이미 존재합니다. 기존 기준은 유지됩니다.'); });
  }} /></label>;
  const profileSelector = profiles.length > 0 && <label className="cv-policy-selector">
    <span className="peak-sr-only">심사 프로필 및 판본 선택</span>
    <select value={profile && selected ? profile.id + ':' + selected.version : ''} onChange={event => {
      const [id, chosen] = event.currentTarget.value.split(':');
      chooseVersion(id, Number(chosen));
    }}>
      {(!profile || !selected) && <option value="" disabled>심사 기준 선택</option>}
      {profiles.map(p => <optgroup key={p.id} label={p.versions.at(-1)?.name ?? '심사 기준'}>
        {p.versions.map(v => <option key={v.version} value={p.id + ':' + v.version}>{v.name} · {v.version}판</option>)}
      </optgroup>)}
    </select>
  </label>;
  return <section className={`cv-policy${showSettings ? '' : ' cv-policy-compact'}`} aria-labelledby="p35-heading">
    <div className="cv-policy-head">
      <div className="cv-policy-title"><h2 id="p35-heading">기업 심사 기준</h2></div>
      {!settingsRequired && <button type="button" aria-expanded={showSettings} aria-controls="p35-settings" onClick={() => setSettingsOpen(open => !open)}>{showSettings ? '설정 접기 ▴' : '기준 설정 ▾'}</button>}
      {profile && selected && !draft && <button type="button" className="primary" disabled={!session || busy} onClick={() => void run()}>{busy ? '평가 중' : '현재 조건 평가'}</button>}
    </div>
    {showSettings && <div id="p35-settings" className="cv-policy-settings">
      {!profile && <p className="cv-policy-lead">기업의 내부 심사 기준을 현재 검토 결과와 비교합니다.</p>}
      {profile ? <div className="cv-policy-toolbar">
        {profileSelector}
        {selected && <button type="button" onClick={() => { closeManagement(); cancelPending(); setDraft(structuredClone(selected)); }}>편집</button>}
        <details className="cv-policy-more" ref={managementMenu}>
          <summary aria-label="심사 기준 관리 더보기" title="심사 기준 관리 더보기"><span aria-hidden="true">⋯</span></summary>
          <div className="cv-policy-more-panel" role="group" aria-label="심사 기준 관리">
            <button type="button" onClick={() => { closeManagement(true); add(newProfile()); }}>새 기준 만들기</button>
            <button type="button" onClick={() => { closeManagement(true); add(newProfile('illustrative')); }}>가상 예시 만들기</button>
            {selected && <button type="button" onClick={() => { closeManagement(true); add(cloneProfile({ ...profile, versions: [{ ...selected, version: 1 }] })); }}>복제</button>}
            {importControl}
            <button type="button" onClick={() => { closeManagement(true); download(); }}>내보내기</button>
          </div>
        </details>
      </div> : <div className="cv-policy-toolbar cv-policy-toolbar-empty">
        {profileSelector}
        <button type="button" className="primary" onClick={() => add(newProfile())}>새 기준 만들기</button>
        <button type="button" className="cv-link-button cv-policy-example-link" onClick={() => add(newProfile('illustrative'))}>가상 예시 만들기</button>
        {importControl}
      </div>}
      <div className="cv-policy-toolbar-note">
        <p className="cv-policy-lead">심사 승인이나 실제 금융 가능성 판정은 아닙니다.</p>
        {onReturn && <button type="button" className="cv-link-button" onClick={onReturn}>이전 작업으로</button>}
      </div>
    </div>}
    {profile && selected && <>
      {draft ? <fieldset className="cv-policy-edit cv-policy-edit-simple"><legend>심사 기준 편집</legend>
        <label className="cv-policy-edit-label">기준 이름<input value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })} /></label>
        {draft.conditions.map((c, i) => {
          const comparison = comparisonOf(c);
          return <div key={c.id} className="cv-policy-condition">
            <div className="cv-policy-condition-head"><strong>조건 {i + 1}</strong>
              <button type="button" className="cv-link-button" aria-label={`조건 ${i + 1} 삭제`} onClick={() => setDraft({ ...draft, conditions: draft.conditions.filter((_, j) => i !== j) })}>삭제</button></div>
            <label className="cv-policy-edit-label">평가 지표<select value={c.metric} onChange={e => {
              const metric = e.target.value as PolicyCondition['metric'];
              const reset = (b: typeof c.lower) => b ? { ...b, value: ratioMetrics.has(metric) ? '0/1' : '0' } : undefined;
              updateCondition(i, { ...c, metric, unit: metric === 'duration' ? 'month' : ratioMetrics.has(metric) ? 'ratio' : 'KRW', lower: reset(c.lower), upper: reset(c.upper) });
            }}>{Object.entries(names).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
            <label className="cv-policy-edit-label">충족 조건<select value={comparison} onChange={e => updateCondition(i, changeComparison(c, e.target.value as Comparison))}>
              <option value="gte">이상 (≥)</option><option value="gt">초과 (&gt;)</option>
              <option value="lte">이하 (≤)</option><option value="lt">미만 (&lt;)</option>
              <option value="range">범위</option>
            </select></label>
            {(['lower', 'upper'] as const).map(side => {
              const b = c[side];
              if (!b) return null;
              return <div key={side} className="cv-policy-threshold">
                {comparison === 'range' && <label className="cv-policy-edit-label">{side === 'lower' ? '최소 기준' : '최대 기준'}
                  <select value={b.inclusive ? 'inclusive' : 'exclusive'} onChange={e => updateCondition(i, { ...c, [side]: { ...b, inclusive: e.target.value === 'inclusive' } })}>
                    <option value="inclusive">{side === 'lower' ? '이상 (≥)' : '이하 (≤)'}</option>
                    <option value="exclusive">{side === 'lower' ? '초과 (>)' : '미만 (<)'}</option>
                  </select></label>}
                <PolicyBoundInput key={c.metric + ':' + side} bound={b} unit={c.unit} label={side === 'lower' ? '최소 기준값' : '최대 기준값'}
                  onChange={value => updateCondition(i, { ...c, [side]: { ...b, value } })} />
              </div>;
            })}
            {c.unit === 'ratio' && <p className="cv-small">100%는 1배입니다. 정확한 분수(예: 100/3)도 입력할 수 있습니다.</p>}
            <label className="cv-check"><input type="checkbox" checked={c.required} onChange={e => updateCondition(i, { ...c, required: e.target.checked })} /> 필수 충족 조건</label>
            {c.applicable === false && <p className="cv-small">평가에서 제외된 조건입니다.</p>}
            <details className="cv-policy-edit-extra"><summary>조건 추가 설정</summary>
              <label className="cv-check"><input type="checkbox" checked={c.applicable !== false} onChange={e => updateCondition(i, { ...c, applicable: e.target.checked })} /> 평가에 포함</label>
            </details>
            <div className="cv-policy-condition-preview"><span className="cv-small">평가 기준</span>
              <strong>{names[c.metric]} · {[c.lower, c.upper].every(b => !b || b.value !== '') ? describeCondition(c) : '기준값 입력 필요'}</strong></div>
          </div>;
        })}
        <details className="cv-policy-edit-extra"><summary>기준 추가 설정</summary>
          <div className="cv-policy-edit-meta">
            <label className="cv-policy-edit-label">검토 관점<select value={draft.perspective} onChange={e => setDraft({ ...draft, perspective: e.target.value as 'contractor' | 'developer' | 'unspecified' })}><option value="unspecified">미지정</option><option value="contractor">시공사</option><option value="developer">시행사</option></select></label>
            <label className="cv-policy-edit-label">기준 출처<select value={draft.origin} onChange={e => setDraft({ ...draft, origin: e.target.value as 'user_defined' | 'illustrative' })}><option value="user_defined">사용자 정의</option><option value="illustrative">가상 예시</option></select></label>
          </div>
        </details>
        <p className="cv-small">저장하면 기존 기준을 유지하고 새 판본을 만듭니다.</p>
        <div className="cv-policy-actions"><button type="button" onClick={() => setDraft({ ...draft, conditions: [...draft.conditions, { id: newId(), metric: 'closing_cash', scope: 'project', unit: 'KRW', required: true, lower: { value: '0', inclusive: true } }] })}>조건 추가</button>
          <span className="cv-policy-spacer" /><button type="button" onClick={() => setDraft(null)}>취소</button><button type="button" className="primary" onClick={save}>저장</button></div></fieldset>
      : currentResult ? <div aria-live="polite" className="cv-policy-result">
        {currentResult.conditions.some(condition => condition.evidence?.financing_constraint === 'violated') &&
          <p role="alert">현재 가정에 금융 조건 위반이 있습니다. 개별 지표 충족 여부와 함께 확인하세요.</p>}
        <div className="cv-policy-summary">
          <span className={`cv-badge ${count(currentResult.conditions, true, 'not_met') ? 'cv-tone-bad' : 'cv-tone-ok'}`}>필수 미충족 {count(currentResult.conditions, true, 'not_met')}</span>
          <span className={`cv-badge ${count(currentResult.conditions, true, 'unknown') ? 'cv-tone-sand' : 'cv-tone-muted'}`}>필수 확인 필요 {count(currentResult.conditions, true, 'unknown')}</span>
          <span className="cv-badge cv-tone-muted">참고 미충족 {count(currentResult.conditions, false, 'not_met')}</span>
          <span className="cv-small">판본 {currentResult.version} · 현재 검토 가정으로 계산한 결과입니다.</span>
        </div>
        <table className="cv-policy-table"><caption className="peak-sr-only">조건별 결과</caption><thead><tr><th scope="col">구분</th><th scope="col">지표</th><th scope="col">기준</th><th scope="col">현재 조건 값</th><th scope="col">결과</th><th scope="col">다음 검토</th></tr></thead><tbody>
          {currentResult.conditions.map((r, i) => { const c = selected.conditions[i]; const targets = reverseTargets(c, r);
            return <tr key={r.id}><td><span className={`cv-badge ${c.required ? 'cv-tone-brown' : 'cv-tone-muted'}`}>{c.required ? '필수' : '참고'}</span></td>
              <th scope="row">{names[c.metric]}<details><summary>지표 정의와 근거</summary><p>{String(r.evidence?.definition ?? '정의 없음')} · 사업 단위 · {String(r.evidence?.period ?? '기간 미확인')} · {String(r.evidence?.source ?? '원천 없음')} · 시나리오 한정</p></details></th>
              <td>{bound(c)}</td>
              <td>{r.actual ?? '미산정'} {r.actual != null && unitText(r.unit)}{r.gaps && <span className="cv-small">{Object.entries(r.gaps).map(([k, v]) => `${k === 'lower' ? '하한' : '상한'}까지 ${v}`).join(' · ')}</span>}</td>
              <td><span className={`cv-badge cv-tone-${statusTone[r.status]}`}>{statusText[r.status]}</span><span className="cv-small">{reasons[r.reason ?? ''] ?? '확인 필요'}</span></td>
              <td>{targets.length ? targets.map(target => <button type="button" className="cv-link-button" key={target.op} onClick={() => onReverse(target)}>역산 목표 {target.op} {target.value}</button>) : r.status === 'not_met' || r.status === 'unknown' ? '사업수지 가정 조정 또는 추가 실사' : '—'}</td></tr>; })}</tbody></table></div>
      : <table className="cv-policy-table"><caption className="peak-sr-only">평가 전 조건</caption><thead><tr><th scope="col">구분</th><th scope="col">지표</th><th scope="col">기준</th><th scope="col">결과</th></tr></thead><tbody>
          {selected.conditions.map(c => <tr key={c.id}><td><span className={`cv-badge ${c.required ? 'cv-tone-brown' : 'cv-tone-muted'}`}>{c.required ? '필수' : '참고'}</span></td><th scope="row">{names[c.metric]}{c.applicable === false && <span className="cv-small">적용 제외</span>}</th><td>{bound(c)}</td><td><span className="cv-small">{session ? '평가 전' : '현재 유효한 사업수지 결과가 필요합니다'}</span></td></tr>)}</tbody></table>}
      <p className="cv-policy-note">{selected.perspective === 'contractor' ? '시공사 관점' : selected.perspective === 'developer' ? '시행사 관점' : '관점 미지정'} · {selected.origin === 'illustrative' ? '가상 예시 · 실제 기업 기준이나 업계 표준이 아닙니다' : '사용자 정의 기준'} · 모든 지표는 사업 단위입니다</p>
    </>}
    {currentComparisons.length > 1 && <div className="cv-policy-compare"><h3>같은 검토 조건의 기준 비교</h3><table className="cv-policy-table"><thead><tr><th scope="col">프로필 · 판본</th><th scope="col">필수 미충족</th><th scope="col">필수 확인 필요</th><th scope="col">참고 미충족</th></tr></thead><tbody>
      {currentComparisons.map(p => <tr key={`${p.profileId}:${p.version}`}><th scope="row">{p.name} · {p.version}</th>
        <td>{p.results.filter(r => r.required && r.status === 'not_met').length}</td><td>{p.results.filter(r => r.required && r.status === 'unknown').length}</td>
        <td>{p.results.filter(r => !r.required && r.status === 'not_met').length}</td></tr>)}</tbody></table><p className="cv-small">조건별 근거는 해당 탭을 다시 평가해 확인하세요 · 이 비교는 승인 판정이 아닙니다</p></div>}
    {message && <p role="status" className="cv-policy-message">{message}</p>}
  </section>;
}
