import { useEffect, useRef, useState } from 'react';
import type { createApiClient } from '../../api';
import { ApiError } from '../../api';
import type { Session } from '../../contracts';
import { exportTarget, exportVersion, labels, requiredSections, sections } from './export-contract';
import type { PolicyDisclosure } from '../corporate-policy/policy-contract';
import type { ExportManifest, ExportRequest, Section } from './export-contract';
import { CvModal } from '../../shared/ui/CvModal';
import { UnsupportedHint } from '../../shared/ui/StateBlock';

type Props = {
  api: ReturnType<typeof createApiClient>;
  session: Session | null;
  scope: ExportRequest['scope'];
  comparison?: ExportRequest['comparison'];
  policyDisclosure?: PolicyDisclosure | null;
};

const errors: Record<string, string> = {
  export_in_progress: '파일을 아직 생성하고 있습니다. 잠시 뒤 같은 요청으로 다시 확인하세요.',
  export_run_unavailable: '현재 계산 판본을 확인할 수 없습니다. 검토를 새로 조회하거나 다시 계산하세요.',
  export_not_available: '파일의 다운로드 가능 시간이 지났습니다. 파일을 새로 생성하세요.',
  export_cancelled: '요청이 취소되었습니다. 새 내보내기 작업을 시작할 수 있습니다.',
  export_excel_precision_limit: '이 계산에는 Excel의 숫자 정밀도 범위를 넘는 값이 있습니다. 파일을 생성할 수 없습니다.',
  export_output_restricted: '선택한 계산 또는 원천 자료에는 출력 사용 제한이 있습니다.',
  export_capacity: '내보내기 작업이 사용 중입니다. 잠시 뒤 다시 시도하세요.',
  binding_mismatch: '선택한 계산 판본 또는 파일 무결성이 응답과 일치하지 않습니다.',
};
type Active = { request: ExportRequest; session: Session; controller?: AbortController };

export function InvestmentExport({ api, session, scope, comparison, policyDisclosure }: Props) {
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<Section[]>(sections);
  const [decision, setDecision] = useState<'' | 'continue' | 'revise' | 'hold'>('');
  const [note, setNote] = useState('');
  const [includePolicy, setIncludePolicy] = useState(false);
  const [status, setStatus] = useState('');
  const [pending, setPending] = useState(false);
  const [canRetry, setCanRetry] = useState(false);
  const [manifest, setManifest] = useState<ExportManifest | null>(null);
  const active = useRef<Active | null>(null);
  const target = session && exportTarget(session);

  function cleanUp(cancelServer: boolean) {
    const operation = active.current;
    if (!operation) return;
    active.current = null;
    operation.controller?.abort();
    if (cancelServer) {
      void api.cancelInvestmentExport(operation.session, operation.request.operation_id).catch(() => {});
    }
  }

  useEffect(() => () => cleanUp(false), [api]);
  useEffect(() => { if (!active.current) setIncludePolicy(false); }, [policyDisclosure]);

  function reset(message = '') {
    cleanUp(true);
    setPending(false);
    setCanRetry(false);
    setManifest(null);
    setStatus(message);
  }

  async function generate() {
    if (!session || !target) return;
    let operation = active.current;
    if (!operation) {
      const request: ExportRequest = {
        contract_version: exportVersion, operation_id: crypto.randomUUID().replaceAll('-', ''),
        scope, format: 'xlsx', snapshot_kind: 'current', target, sections: selected,
        comparison: selected.includes('comparison') ? comparison ?? null : null,
        decision: decision || note.trim() ? { value: decision || null, note, target } : null,
        ...(includePolicy && policyDisclosure ? { policy_details: policyDisclosure } : {}),
      };
      operation = { session, request };
      active.current = operation;
    }
    const controller = new AbortController();
    operation.controller = controller;
    setPending(true);
    setCanRetry(false);
    setStatus('선택한 계산 판본으로 파일을 생성하고 있습니다.');
    try {
      const result = await api.generateInvestmentExport(operation.session, operation.request, controller.signal);
      if (active.current !== operation || controller.signal.aborted) return;
      setManifest(result);
      setStatus(result.sections.comparison.included && result.sections.comparison.reason
        ? '파일이 준비되었습니다. 비교 값은 제공되지 않으며 대안 비교 시트에 사유를 표시했습니다.'
        : '파일이 준비되었습니다. 아래 버튼을 눌러 다운로드하세요.');
    } catch (error) {
      if (active.current !== operation || controller.signal.aborted) return;
      setCanRetry(true);
      setStatus(error instanceof ApiError ? errors[error.message] ?? '파일 생성에 실패했습니다. 다시 시도할 수 있습니다.' :
        '파일 생성에 실패했습니다. 다시 시도할 수 있습니다.');
    } finally {
      if (active.current === operation) setPending(false);
    }
  }

  async function download() {
    const operation = active.current;
    if (!operation || !manifest) return;
    const controller = new AbortController();
    operation.controller = controller;
    setPending(true);
    setStatus('다운로드 파일의 무결성을 확인하고 있습니다.');
    try {
      const data = await api.downloadInvestmentExport(operation.session, manifest, controller.signal);
      if (active.current !== operation || controller.signal.aborted) return;
      const url = URL.createObjectURL(data);
      const link = document.createElement('a');
      link.href = url;
      link.download = manifest.filename;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1_000);
      setStatus('파일을 브라우저 다운로드로 전달했습니다.');
    } catch (error) {
      if (active.current !== operation || controller.signal.aborted) return;
      if (error instanceof ApiError && error.code === 'export_not_available') {
        reset(errors.export_not_available);
      } else {
        setStatus('다운로드에 실패했습니다. 다시 다운로드할 수 있습니다.');
      }
    } finally {
      if (active.current === operation) setPending(false);
    }
  }

  if (!target) return <div className="cv-export-trigger"><button type="button" disabled aria-describedby="export-why">Excel 내보내기</button>
    <UnsupportedHint id="export-why">Excel 내보내기에는 현재 조건의 계산 결과가 필요합니다.</UnsupportedHint></div>;
  const tone = pending ? 'pending' : canRetry ? 'error' : manifest ? 'ready' : status ? 'info' : '';
  const close = () => { reset(); setOpen(false); };
  return <div className="cv-export-trigger">
    <button type="button" aria-haspopup="dialog" aria-label="투자 검토 Excel 내보내기" onClick={() => setOpen(true)}>Excel 내보내기</button>
    <CvModal open={open} onClose={close} title="투자 검토 Excel 내보내기">
      <section className="cv-export" aria-label="투자 검토 Excel">
        <p className="cv-export-target">{scope === 'finance' ? '사업수지' : '판단 보고서'} 현재 계산 판본 기준으로 만듭니다</p>
        <fieldset disabled={pending || !!manifest} className="cv-export-sheets">
          <legend>출력할 시트</legend>
          <div className="cv-export-grid">{sections.map(key => <label key={key} className={requiredSections.includes(key) ? 'is-locked' : undefined}>
            <input type="checkbox" checked={selected.includes(key)} disabled={requiredSections.includes(key)}
              onChange={() => {
                if (active.current) reset();
                setSelected(prev => prev.includes(key) ? prev.filter(section => section !== key) : [...prev, key]);
              }} /> {labels[key]}
          </label>)}</div>
          <UnsupportedHint id="export-locked">회색 체크는 항상 포함되는 시트예요</UnsupportedHint>
        </fieldset>
        {policyDisclosure && <label className="cv-export-policy"><input type="checkbox" checked={includePolicy} disabled={pending || !!manifest}
          onChange={event => { if (active.current) reset(); setIncludePolicy(event.target.checked); }} /> 현재 기업 심사 조건과 결과를 심사 요약에 포함 (기본 제외)</label>}
        <div className="cv-export-fields">
          <label>이 파일에 담을 검토 판단 (선택)
            <select value={decision} disabled={pending || !!manifest} onChange={event => {
              if (active.current) reset();
              setDecision(event.target.value as typeof decision);
            }}>
              <option value="">미선택</option>
              <option value="continue">검토 계속</option>
              <option value="revise">조건 수정</option>
              <option value="hold">보류</option>
            </select>
          </label>
          <label>이 파일에 담을 검토 메모
            <textarea value={note} maxLength={2000} rows={2} disabled={pending || !!manifest} onChange={event => {
              if (active.current) reset();
              setNote(event.target.value);
            }} />
          </label>
        </div>
        <p role="status" aria-live="polite" className={`cv-export-status${tone ? ' is-' + tone : ''}`}>{pending && <span className="cv-state-spinner" aria-hidden="true" />}{status}</p>
        <div className="cv-export-actions">
          {(pending || manifest || canRetry) && <button type="button" onClick={() => reset('내보내기를 취소했습니다.')}>내보내기 취소</button>}
          {manifest
            ? <button type="button" className="primary" disabled={pending} onClick={() => void download()}>XLSX 다운로드</button>
            : <button type="button" className="primary" disabled={pending} onClick={() => void generate()}>{canRetry ? '생성 다시 시도' : 'Excel 파일 생성'}</button>}
        </div>
      </section>
    </CvModal>
  </div>;
}
