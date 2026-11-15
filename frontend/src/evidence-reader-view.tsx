import { useEffect, useId, useRef, useState } from 'react';
import type { Session } from './contracts';
import { evidenceContext, projectEvidence, type EvidenceContext, type EvidenceEntry } from './evidence-reader';

const entries = { inspector: 'Inspector', screening: 'Screening', brief: 'Brief' };
const fieldLabels: Record<string, string> = {
  site_name: '사업지 이름', bcr: '건폐율 관측값', far: '용적률 관측값',
};

// Reads the existing selected-session projection. No fixture, fetch, Run or note copy.
export function EvidenceReader({ session, entry }: { session: Session; entry: EvidenceEntry }) {
  const [context, setContext] = useState<EvidenceContext | null>(null);
  const [field, setField] = useState('');
  const [expanded, setExpanded] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const title = useId();
  const row = session.view.source.records?.filter(item => item.site_id === session.view.mapping.site_id &&
    item.version === session.view.mapping.site_version);
  const fields = row?.length === 1 ? Object.keys(row[0].fields) : [];
  const projection = context ? projectEvidence(session, context, field) : null;
  useEffect(() => {
    if (context && !dialog.current?.open) dialog.current?.showModal();
  }, [context]);
  function close() {
    dialog.current?.close();
    setContext(null);
    setExpanded(false);
    opener.current?.focus();
  }
  return <>
    <button type="button" className="secondary" ref={opener} disabled={!fields.length}
      onClick={() => { setExpanded(false); setField(fields[0]); setContext(evidenceContext(session, entry)); }}>
      {entries[entry]} 근거·판본 열람
    </button>
    {!fields.length && <p className="muted">선택 사업지의 연결된 근거가 없습니다.</p>}
    <dialog ref={dialog} className={`product-evidence-reader${expanded ? ' is-expanded' : ''}`} aria-labelledby={title}
      onCancel={event => { event.preventDefault(); close(); }} onClose={() => { setContext(null); setExpanded(false); }}>
      <h2 id={title}>판단 전에 확인할 근거</h2>
      <button type="button" className="secondary" aria-pressed={expanded}
        onClick={() => setExpanded(value => !value)}>전체 화면으로 읽기</button>
      <p className="bad">법적 적용 미판정 · Rule OFF · 법적 상한 미확인</p>
      <p>{entries[entry]}에서 열람 · 닫으면 같은 사업지·입력·메모로 돌아갑니다.</p>
      {projection?.state === 'available' ? <>
        <label>확인할 관측 항목<select value={field} onChange={event => setField(event.target.value)}>
          {fields.map(key => <option key={key} value={key}>{Object.hasOwn(fieldLabels, key) ? fieldLabels[key] : key}</option>)}
        </select></label>
        <h3>자료에 기록된 관측값</h3>
        <p data-testid="reader-observation">{projection.observation.value == null ? '미확인' : JSON.stringify(projection.observation.value)}
          {' '}{projection.observation.unit ?? '단위 미확인'} · {projection.observation.status}</p>
        <p>관측값은 법적 허용 상한이나 금융 입력 승인이 아닙니다. 0과 미확인은 별도로 표시합니다.</p>
        <details><summary>출처·판본·적용 범위 확인</summary><dl>
          <dt>출처</dt><dd>{projection.source.id ?? '미확인'}</dd>
          <dt>원천 판본</dt><dd>{projection.source.version ?? '미확인'}</dd>
          <dt>기준일 / 조회일</dt><dd>{projection.source.referenceDate ?? '미확인'} / {projection.source.retrievedAt ?? '미확인'}</dd>
          <dt>범위</dt><dd>{projection.source.scope ?? '미확인'}</dd>
          <dt>자료 모드 / 상태</dt><dd>{projection.source.mode} / {projection.source.state}</dd>
          <dt>이용권</dt><dd>{projection.rights.status} · 문서 열람·복제 권한 미확인</dd>
        </dl></details>
        <details><summary>원문 위치·효력판본 확인</summary>
          <p>원문 열람 성공·문서 내 위치·효력판본은 미검증입니다. 원문 파일을 복제하거나 적용 판본을 추정하지 않습니다.</p>
          {projection.source.url ? <p>출처 참고 주소: <a href={projection.source.url} target="_blank" rel="noopener noreferrer">제공된 출처 주소 열기 (새 탭)</a> · 원문 접근·권한 확인 전</p>
            : <p>제공된 원문 주소 없음 · 404나 권한 거부로 단정할 수 없습니다.</p>}
        </details>
        <h3>다음에 확인할 자료</h3>
        <p>공식 사업 식별, 고시·인가 원문, 변경 계보·효력일, 법정 대지·필지 범위, 예외 조건과 원문 이용권을 확인하세요. 관할 기관과 접근 경로는 현재 자료에서 미확인입니다.</p>
        <p>{projection.applicability.nextAction}</p>
        {entry === 'brief' && <p>이 화면은 현재 연결된 근거입니다. 과거 판단 당시 판본을 새로 확보한 것으로 해석하지 마세요. 과거 Run·승인·금액을 복원하지 않습니다.</p>}
        <details><summary>열람 맥락 식별 정보</summary><pre>{JSON.stringify(context, null, 2)}</pre></details>
      </> : context && <p role="status">{projection?.state === 'stale' ? '열람 중 사업지·판본·입력이 변경됐습니다. 이전 관측값은 숨겼습니다. 닫고 현재 근거를 다시 여세요.' : '현재 연결된 근거를 확인할 수 없습니다. 이전 값은 표시하지 않습니다.'}</p>}
      <button type="button" onClick={close}>{entries[entry]}으로 돌아가기</button>
    </dialog>
  </>;
}

