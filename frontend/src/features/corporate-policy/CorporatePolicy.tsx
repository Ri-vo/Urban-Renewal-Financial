import { useEffect, useRef, useState } from 'react';
import { LatestRequest, type createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { cloneProfile, evaluationMatches, importProfile, newId, newProfile, profileSchema, readProfileVersion, restoreProfiles, reverseTargets, type Evaluation, type PolicyCondition, type PolicyDisclosure, type Profile } from './policy-contract';

const names = { project_profit: '사업 이익', profit_margin: '사업 이익률 (분자/분모)', finance_cost: '금융비용 (이자·수수료)', peak_debt_before_repayment: '상환 전 최대 차입', closing_cash: '종료 현금', maximum_cash_deficit: '최대 자금 부족',
  closing_debt: '종료 차입잔액', duration: '사업 기간' };
const reasons: Record<string, string> = { condition_met: '설정한 경계를 충족', condition_not_met: '설정한 경계를 벗어남',
  metric_unavailable: '현재 회계 범위에서 미산정', incompatible_scope_or_unit: '범위 또는 단위가 일치하지 않음',
  unsupported_metric: '지원하지 않는 지표', run_unavailable: '현재 Run 없음', incompatible_run: 'Run 단위 불일치',
  invalid_bounds: '기준값 오류', user_marked_not_applicable: '사용자가 적용 제외' };
const route = (id: string) => `#/decision/policy/${id}`;
const routeId = () => /^#\/decision\/policy\/([a-f0-9]{32})$/.exec(location.hash)?.[1] ?? null;
type Props = { api: ReturnType<typeof createApiClient>; session: Session | null; storageKey: string;
  onReturn: () => void; onReverse: (target: { metric: string; op: string; value: string }) => void;
  onDisclosure: (policy: PolicyDisclosure | null) => void };

export function CorporatePolicy({ api, session, storageKey, onReturn, onReverse, onDisclosure }: Props) {
  const key = 'p35:' + storageKey;
  const [restored] = useState(() => {
    try { return { profiles: restoreProfiles(sessionStorage, storageKey), valid: true }; }
    catch { return { profiles: [] as Profile[], valid: false }; }
  });
  const [profiles, setProfiles] = useState<Profile[]>(restored.profiles);
  const profilesRef = useRef(profiles);
  profilesRef.current = profiles;
  const [active, setActive] = useState<string | null>(routeId);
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
  useEffect(() => { const changed = () => { fileSequence.current++; const id = routeId(); if (id) { try { sessionStorage.setItem(key + ':active', id); } catch { /* optional */ } } setActive(id); invalidate(); setDraft(null); };
    addEventListener('hashchange', changed); return () => removeEventListener('hashchange', changed); }, []);
  useEffect(() => { invalidate(); setCompared([]); }, [runKey]);
  useEffect(() => { setVersion(readProfileVersion(sessionStorage, storageKey, profile));
    setDraft(null); invalidate(); }, [active]);
  useEffect(() => () => { fileSequence.current++; pending.current.invalidate(); }, []);
  function open(id: string) { invalidate(); location.hash = route(id); setActive(id); }
  function add(p: Profile) { const current = profilesRef.current;
    if (current.length >= 30) { setMessage('프로필은 30개까지 보관할 수 있습니다.'); return; }
    if (current.some(existing => existing.id === p.id)) { setMessage('이미 존재하는 프로필입니다. 기존 기준은 유지됩니다.'); return; }
    const next = [...current, p]; profilesRef.current = next; setProfiles(next); open(p.id); }
  function save() {
    if (!profile || !draft) return;
    const next = { ...draft, version: profile.versions.length + 1 };
    const parsed = profileSchema.safeParse({ ...profile, versions: [...profile.versions, next] });
    if (!parsed.success) { setMessage('이름, 조건, 정수 범위 및 단위를 확인하세요.'); return; }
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
  return <section className="card peak-stack" aria-labelledby="p35-heading">
    <h2 id="p35-heading">기업 심사 기준</h2>
    <p>같은 가정 Run에 기준을 비교합니다. 결과는 심사 승인이나 실제 금융 가능성 판정이 아닙니다.</p>
    <div className="actions"><button onClick={() => add(newProfile())}>새 프로필</button><button onClick={() => add(newProfile('illustrative'))}>가상 예시 프로필</button>
      <label>프로필 가져오기 <input type="file" accept="application/json,.json" onChange={e => { const file = e.currentTarget.files?.[0]; e.currentTarget.value = '';
        if (!file) return; if (file.size > 200_000) { setMessage('파일 크기 제한을 초과했습니다.'); return; }
        const sequence = ++fileSequence.current;
        void file.text().then(text => { if (sequence === fileSequence.current) add(importProfile(text)); })
          .catch(() => { if (sequence === fileSequence.current) setMessage('파일이 손상되었거나 이미 존재합니다. 기존 기준은 유지됩니다.'); }); }} /></label>
      <button onClick={onReturn}>이전 작업으로</button></div>
    <nav className="peak-tabs" aria-label="심사 프로필">{profiles.map(p => <a key={p.id} href={route(p.id)} aria-current={p.id === active ? 'page' : undefined} onClick={() => { if (p.id !== active) invalidate(); }}>{p.versions.at(-1)?.name}</a>)}</nav>
    {!profile && <p>프로필을 만들거나 파일을 가져오세요. 주소에는 프로필 식별자만 저장합니다.</p>}
    {profile && selected && <>
      <p>{selected.perspective === 'contractor' ? '시공사 관점' : selected.perspective === 'developer' ? '시행사 관점' : '관점 미지정'} · {selected.origin === 'illustrative' ? '가상 예시 · 실제 기업 기준이나 업계 표준이 아닙니다' : '사용자 정의 기준'} · 모든 지표는 사업 단위입니다.</p>
      <div className="actions"><label>기준 판본 <select value={version} onChange={e => { const next = Number(e.target.value); setVersion(next); try { sessionStorage.setItem(key + ':version:' + profile.id, String(next)); } catch { /* optional */ } setDraft(null); invalidate(); }}>
        {profile.versions.map(v => <option key={v.version} value={v.version}>{v.version} · {v.name}</option>)}</select></label>
        <button onClick={() => { cancelPending(); setDraft(structuredClone(selected)); }}>기준 편집</button>
        <button onClick={() => add(cloneProfile({ ...profile, versions: [ { ...selected, version: 1 } ] }))}>복제</button>
        <button onClick={download}>파일로 내보내기</button></div>
      {draft ? <fieldset><legend>새 판본 편집</legend><label>이름 <input value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })} /></label>
        <label>관점 <select value={draft.perspective} onChange={e => setDraft({ ...draft, perspective: e.target.value as 'contractor' | 'developer' | 'unspecified' })}><option value="unspecified">미지정</option><option value="contractor">시공사</option><option value="developer">시행사</option></select></label>
        <label>기준 출처 <select value={draft.origin} onChange={e => setDraft({ ...draft, origin: e.target.value as 'user_defined' | 'illustrative' })}><option value="user_defined">사용자 정의</option><option value="illustrative">가상 예시</option></select></label>
        {draft.conditions.map((c, i) => <div key={c.id} className="p33-form">
          <label>지표 <select value={c.metric} onChange={e => { const metric = e.target.value as PolicyCondition['metric']; const reset = (b: typeof c.lower) => b ? { ...b, value: metric === 'profit_margin' ? '0/1' : '0' } : undefined; updateCondition(i, { ...c, metric, unit: metric === 'duration' ? 'month' : metric === 'profit_margin' ? 'ratio' : 'KRW', lower: reset(c.lower), upper: reset(c.upper) }); }}>
            {Object.entries(names).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
          <label>필수 <input type="checkbox" checked={c.required} onChange={e => updateCondition(i, { ...c, required: e.target.checked })} /></label>
          <label>적용 <input type="checkbox" checked={c.applicable !== false} onChange={e => updateCondition(i, { ...c, applicable: e.target.checked })} /></label>
          {(['lower', 'upper'] as const).map(side => <span key={side}><label>{side === 'lower' ? '하한' : '상한'} 사용 <input type="checkbox" checked={!!c[side]} onChange={e => updateCondition(i, { ...c, [side]: e.target.checked ? { value: c.metric === 'profit_margin' ? '0/1' : '0', inclusive: true } : undefined })} /></label>
            {c[side] && <><input aria-label={side === 'lower' ? '하한 값' : '상한 값'} value={c[side]?.value} onChange={e => updateCondition(i, { ...c, [side]: { ...c[side]!, value: e.target.value } })} />
              <label>경계 포함 <input type="checkbox" checked={c[side]?.inclusive} onChange={e => updateCondition(i, { ...c, [side]: { ...c[side]!, inclusive: e.target.checked } })} /></label></>}</span>)}
          <button onClick={() => setDraft({ ...draft, conditions: draft.conditions.filter((_, j) => i !== j) })}>삭제</button></div>)}
        <div className="actions"><button onClick={() => setDraft({ ...draft, conditions: [...draft.conditions, { id: newId(), metric: 'closing_cash', scope: 'project', unit: 'KRW', required: true, lower: { value: '0', inclusive: true } }] })}>조건 추가</button>
          <button onClick={save}>새 판본 저장</button><button onClick={() => setDraft(null)}>편집 취소</button></div></fieldset> : <>
        <ul>{selected.conditions.map(c => <li key={c.id}>{c.required ? '필수' : '참고'}{c.applicable === false ? ' · 적용 제외' : ''} · {names[c.metric]} ({c.unit}) {c.lower && `${c.lower.inclusive ? '≥' : '>'} ${c.lower.value}`} {c.upper && `${c.upper.inclusive ? '≤' : '<'} ${c.upper.value}`}</li>)}</ul>
        <button disabled={!session || busy} onClick={() => void run()}>{busy ? '평가 중' : '현재 Run 평가'}</button>
        {!session && <p>현재 유효한 Finance Run이 필요합니다.</p>}</>}
      {currentResult && !draft && <div aria-live="polite"><h3>조건별 결과</h3><p>Run {currentResult.baseline.run_id.slice(0, 12)} · 판본 {currentResult.version} · 값은 시나리오 기준입니다.</p>
        <table><thead><tr><th>조건</th><th>구분</th><th>실제값</th><th>상태</th><th>충족 방향 여유</th><th>다음 검토</th></tr></thead><tbody>
          {currentResult.conditions.map((r, i) => { const c = selected.conditions[i]; const targets = reverseTargets(c, r);
            return <tr key={r.id}><th>{names[c.metric]}<details><summary>지표 정의와 근거</summary><p>{String(r.evidence?.definition ?? '정의 없음')} · 사업 단위 · {String(r.evidence?.period ?? '기간 미확인')} · {String(r.evidence?.source ?? '원천 없음')} · 시나리오 한정</p></details></th><td>{c.required ? '필수' : '참고'}</td><td>{r.actual ?? '미산정'} {r.unit}</td><td>{({met:'충족',not_met:'미충족',unknown:'확인 필요',not_applicable:'해당 없음'})[r.status]} · {reasons[r.reason ?? ''] ?? '확인 필요'}</td><td>{r.gaps ? Object.entries(r.gaps).map(([k,v]) => `${k === 'lower' ? '하한' : '상한'}: ${v}`).join(' / ') : '—'}</td>
              <td>{targets.length ? targets.map(target => <button key={target.op} onClick={() => onReverse(target)}>역산 목표 {target.op} {target.value}</button>) : r.status === 'not_met' || r.status === 'unknown' ? 'Finance 가정 조정 또는 추가 실사' : '—'}</td></tr>; })}</tbody></table></div>}
    </>}
    {currentComparisons.length > 1 && <div><h3>동일 Run 기준 비교</h3><table><thead><tr><th>프로필 · 판본</th><th>필수 미충족</th><th>필수 확인 필요</th><th>참고 미충족</th></tr></thead><tbody>
      {currentComparisons.map(p => <tr key={`${p.profileId}:${p.version}`}><th>{p.name} · {p.version}</th>
        <td>{p.results.filter(r => r.required && r.status === 'not_met').length}</td><td>{p.results.filter(r => r.required && r.status === 'unknown').length}</td>
        <td>{p.results.filter(r => !r.required && r.status === 'not_met').length}</td></tr>)}</tbody></table><p>조건별 근거는 해당 탭을 다시 평가해 확인하세요. 이 비교는 승인 판정이 아닙니다.</p></div>}
    {message && <p role="status">{message}</p>}
  </section>;
}
