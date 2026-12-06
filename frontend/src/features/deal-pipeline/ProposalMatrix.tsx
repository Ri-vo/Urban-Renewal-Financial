import { useEffect, useRef, useState } from 'react';
import { createApiClient, LatestRequest } from '../../api';
import { draftKey, type DealCase } from './pipeline';
import { resolveDealSource, type DealSourceReview } from './pipeline-matrix';

const api = createApiClient();
export function ProposalMatrix({ cases, busy, onOpen, onSourceReviewed }: {
  cases: DealCase[]; busy: boolean; onOpen: (deal: DealCase) => void;
  onSourceReviewed: (reviews: DealSourceReview[]) => void;
}) {
  const [ids, setIds] = useState<string[]>([]);
  const [resolved, setResolved] = useState<DealSourceReview[] | null>(null);
  const [message, setMessage] = useState('입력·메모를 복제하지 않고 제안별 명시 원천 선택만 읽습니다.');
  const [request] = useState(() => new LatestRequest());
  const opener = useRef<HTMLButtonElement | null>(null);
  const [lastOpened, setLastOpened] = useState<string | null>(null);
  const selected = cases.filter(deal => ids.includes(deal.local_deal_id));
  useEffect(() => { request.invalidate(); setResolved(null); setIds(previous => previous.filter(id => cases.some(deal => deal.local_deal_id === id))); }, [cases, request]);
  useEffect(() => () => request.invalidate(), [request]);
  function inspect() {
    request.invalidate(); setResolved(null); setLastOpened(null); setMessage('원천 확인 중 · 이전 자료 숨김');
    void request.run(signal => Promise.all(selected.map(async deal => {
      try { return { deal, source: await resolveDealSource(deal, sessionStorage.getItem(draftKey(deal.local_deal_id)), api.source, signal, api.projectSource) }; }
      catch { return { deal, source: { state: 'unavailable' as const, reason: '원천 조회 또는 탭 저장 접근 실패 · 정상 0건 아님' } }; }
    })), outcome => {
      if ('error' in outcome) { setMessage('원천 확인 실패 · 이전 자료는 표시하지 않습니다.'); return; }
      setResolved(outcome.value);
      onSourceReviewed(outcome.value);
      setMessage('원천 재확인 완료 · 입력·메모·계산 결과는 변경하지 않았습니다.');
    });
  }
  return <section className="source-matrix" aria-label="Pipeline 제안 자료 비교">
    <h3>보관한 제안의 자료 준비도 비교</h3>
    <p>제안 2~3개를 선택해 기존 원천을 다시 확인하세요. 미연결 제안도 남겨 두며 공식 ID 참고값·이름으로 자동 결속하지 않습니다.</p>
    <fieldset disabled={busy}><legend>비교할 보관 제안 선택</legend>{cases.map(deal => <label key={deal.local_deal_id}>
      <input type="checkbox" checked={ids.includes(deal.local_deal_id)} disabled={ids.length === 3 && !ids.includes(deal.local_deal_id)}
        onChange={event => { request.invalidate(); setResolved(null); const checked = event.target.checked;
          setIds(previous => checked ? [...previous, deal.local_deal_id] : previous.filter(id => id !== deal.local_deal_id)); }} />{deal.display_name}
    </label>)}</fieldset>
    <button type="button" disabled={busy || selected.length < 2 || selected.length > 3} onClick={inspect}>선택 제안의 원천 재확인</button>
    <p role="status">{message}</p>
    {resolved && <table><caption>제안별 원천 재확인 · 금융 Delta/투자 순위 없음</caption><thead><tr><th scope="col">제안</th><th scope="col">자료 상태·다음 행동</th><th scope="col">검토 진입</th></tr></thead><tbody>
      {resolved.map(({ deal, source }) => {
        const duplicate = source.state === 'available' && resolved.some(other => other.deal.local_deal_id !== deal.local_deal_id && other.source.state === 'available' && other.source.siteId === source.siteId);
        return <tr key={deal.local_deal_id}><th scope="row">{deal.display_name}</th><td>
          <p>{source.state === 'available' ? source.identityIssue ?? source.reason : source.reason}</p>{source.state === 'available' && <details><summary>원천·후보 판본 확인</summary>
            <p>{source.mode} · Site {source.siteId} · 판본 {source.siteVersion} · 원 조회 {source.originalState}</p>
          </details>}
          {duplicate && <p>같은 후보를 참조하는 독립 제안 · 서로 다른 Site 비교 대상에서는 중복 제외</p>}
          <p>정량 비교불가 · 표시/비교 권리·동등 지표 정의 미확인. 자동 법적 판정 꺼짐.</p>
        </td><td><button type="button" disabled={busy} onClick={event => { opener.current = event.currentTarget; setLastOpened(deal.local_deal_id); onOpen(deal); }}>{deal.display_name} 검토 열기</button></td></tr>;
      })}
    </tbody></table>}
    <button type="button" className="secondary" disabled={!resolved || !lastOpened} onClick={() => {
      if (opener.current?.isConnected) { opener.current.focus(); opener.current.scrollIntoView({ block: 'center' }); }
    }}>비교표의 마지막 제안으로 돌아가기</button>
  </section>;
}
