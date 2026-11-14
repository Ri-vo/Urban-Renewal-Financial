import { Component, lazy, Suspense, useState } from 'react';
import type { ReactNode } from 'react';
import './building-viewer.css';

const SampleViewer = lazy(() => import('./SampleViewer'));

class PreviewBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed ? <p role="alert">3D 화면을 불러오지 못했습니다. 닫은 뒤 다시 열어주세요.</p> : this.props.children;
  }
}

/** Remount with the Site/Plan/source identity to discard the previous view. */
export function BuildingPreview() {
  const [open, setOpen] = useState(false);
  return <section className="card building-preview" aria-label="건축 공간 미리보기">
    <div className="building-preview-heading">
      <div><p className="eyebrow">SPATIAL PREVIEW / EXPERIMENT</p><h2>건물을 공간으로 살펴보기</h2></div>
      <button className="secondary" type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? '3D 미리보기 닫기' : '3D 샘플 열기'}
      </button>
    </div>
    <p className="building-disclaimer">기술 검증용 샘플 — 선택한 사업지의 실제 모델이 아닙니다. 면적·층수 입력 및 사업성 계산과 연결되지 않습니다.</p>
    {open && <PreviewBoundary><Suspense fallback={<p role="status">3D 미리보기를 준비하고 있습니다…</p>}><SampleViewer /></Suspense></PreviewBoundary>}
  </section>;
}
