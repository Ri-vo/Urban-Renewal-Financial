import { useEffect, useId, useRef, useState } from 'react';
import { DEMO_SITE, SUGGESTED_HOME_REQUESTS } from '../ax-review/demo-fixtures';
import type { AxSiteSelection } from '../ax-review/types';

interface Props {
  headingRef?: React.RefObject<HTMLHeadingElement | null>;
  busy?: boolean;
  realSites?: AxSiteSelection[];
  onStartReview: (site: AxSiteSelection | null, prompt: string) => void;
  onDiscover?: (prompt: string) => void;
  onReassess?: (site: AxSiteSelection) => void;
  onOpenDemo: () => void;
  onBrowseCandidates?: () => void;
  pickedSite?: AxSiteSelection;
}

export function NlHomeComposer({ headingRef, busy = false, realSites = [], onStartReview, onDiscover, onReassess, onOpenDemo, onBrowseCandidates, pickedSite }: Props) {
  const [prompt, setPrompt] = useState('');
  const [selectedSite, setSelectedSite] = useState<AxSiteSelection | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [siteQuery, setSiteQuery] = useState('');
  const [hint, setHint] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const pickerRef = useRef<HTMLDivElement>(null);
  const inputId = useId();
  const pickerId = useId();

  useEffect(() => {
    if (!pickerOpen || typeof document === 'undefined' || typeof document.addEventListener !== 'function') return;
    const handleOutside = (event: MouseEvent) => {
      if (pickerRef.current && !pickerRef.current.contains(event.target as Node)) setPickerOpen(false);
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, [pickerOpen]);

  useEffect(() => {
    if (pickedSite) {
      setSelectedSite(pickedSite);
      setPickerOpen(false);
      setHint('');
    }
  }, [pickedSite]);

  const needle = siteQuery.trim().normalize('NFKC').toLowerCase();
  const matches = (site: AxSiteSelection) =>
    !needle || `${site.name} ${site.subtitle}`.normalize('NFKC').toLowerCase().includes(needle);

  const demoMatches = [{ ...DEMO_SITE, name: '고척4' }].filter(matches);
  const realMatches = realSites.filter(matches);

  function submitReview() {
    if (busy) return;
    if (!selectedSite && onDiscover && prompt.trim()) {
      if (prompt.trim().length > 2000) {
        setHint('사업지 탐색 조건은 2,000자 이내로 입력해 주세요.');
        textareaRef.current?.focus();
        return;
      }
      setHint('');
      onDiscover(prompt.trim());
      return;
    }
    if (!selectedSite) {
      setHint('검토 요청을 보낼 사업지를 선택해 주세요.');
      setPickerOpen(true);
      textareaRef.current?.focus();
      return;
    }
    setHint('');
    onStartReview(selectedSite, prompt);
  }

  function applySuggestion(promptForSite: (siteName?: string) => string) {
    setPrompt(promptForSite(selectedSite?.name));
    setHint('');
    textareaRef.current?.focus();
  }

  const renderSiteOption = (site: AxSiteSelection) => (
    <li key={site.id}>
      <button
        type="button"
        aria-pressed={selectedSite?.id === site.id}
        onClick={() => {
          setSelectedSite(site);
          setPickerOpen(false);
          setHint('');
        }}
      >
        <span className="peak-nl-site-name">
          <strong>{site.name}</strong>
          <span className={`cv-badge ${site.isDemo ? 'cv-b-brown' : 'cv-b-muted'}`}>
            {site.isDemo ? '시연 예시' : '사업지'}
          </span>
        </span>
        <span className="cv-small">{site.subtitle}</span>
      </button>
    </li>
  );

  return (
    <section className="peak-nl-hero" aria-labelledby="nl-home-heading">
      <div className="peak-nl-hero-head">
        <p className="peak-nl-eyebrow">정비사업 검토 워크스페이스</p>
        <h1 id="nl-home-heading" ref={headingRef} tabIndex={-1}>오늘은 어떤 사업을 검토할까요?</h1>
        <p className="peak-nl-desc">사업지를 선택하거나 필요한 검토를 자연어로 요청하세요.</p>
      </div>

      <form className="peak-nl-composer" onSubmit={e => { e.preventDefault(); submitReview(); }}>
        <div className="peak-nl-composer-top" ref={pickerRef}>
          <div className="peak-nl-site-controls">
            <div className={`peak-nl-site-choice${selectedSite ? ' is-selected' : ''}`}>
            <button
              type="button"
              className={`peak-nl-site-pill${selectedSite ? ' is-selected' : ''}`}
              aria-expanded={pickerOpen}
              aria-controls={pickerId}
              disabled={busy}
              onClick={() => setPickerOpen(open => !open)}
            >
              {selectedSite ? selectedSite.name : '+ 사업지 선택'}
            </button>
            {selectedSite && (
              <button type="button" className="peak-nl-site-clear" aria-label="사업지 선택 해제" disabled={busy}
                onClick={() => { setSelectedSite(null); setHint(''); }}>×</button>
            )}
            </div>
          </div>

          {pickerOpen && (
            <div id={pickerId} className="peak-nl-site-popover" role="region" aria-label="검토할 사업지 선택">
              <input
                type="search"
                className="peak-nl-site-search"
                placeholder="사업지명 또는 구분 검색"
                value={siteQuery}
                onChange={e => setSiteQuery(e.target.value)}
                onKeyDown={e => { if (e.key === 'Escape') setPickerOpen(false); }}
              />
              {demoMatches.length > 0 && (
                <>
                  <p className="peak-nl-site-group">UX 시연용 예시</p>
                  <ul className="peak-nl-site-list">{demoMatches.map(renderSiteOption)}</ul>
                </>
              )}
              {realMatches.length > 0 && (
                <>
                  <p className="peak-nl-site-group">등록 · 제안 사업</p>
                  <ul className="peak-nl-site-list">{realMatches.map(renderSiteOption)}</ul>
                </>
              )}
              {demoMatches.length === 0 && realMatches.length === 0 && (
                <p className="peak-nl-site-empty">일치하는 사업지가 없습니다.</p>
              )}
              {onBrowseCandidates && <button type="button" className="cv-link-button" onClick={() => { setPickerOpen(false); onBrowseCandidates(); }}>
                후보 탐색에서 선택 ↗
              </button>}
            </div>
          )}
        </div>

        <label htmlFor={inputId} className="peak-sr-only">검토 요청 내용</label>
        <textarea
          id={inputId}
          ref={textareaRef}
          className="peak-nl-textarea"
          rows={2}
          maxLength={4000}
          disabled={busy}
          value={prompt}
          placeholder="예: 고척4의 최근 도급 사례와 분양시장, 수주 조건을 검토해 줘."
          onChange={e => { setPrompt(e.target.value); if (hint) setHint(''); }}
          onKeyDown={e => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submitReview();
            }
          }}
        />

        <div className="peak-nl-composer-foot">
          <p className="peak-nl-support" role={hint ? 'status' : undefined}>
            {hint || (selectedSite ? '사업지만 선택해도 기본 검토를 시작할 수 있습니다.' : '사업지 선택 또는 탐색 조건 입력')}
          </p>
          {onReassess && selectedSite?.id.startsWith('mgmt-') &&
            <button type="button" className="peak-button" disabled={busy} onClick={() => onReassess(selectedSite)}>
              등록 기준선과 예측안 비교
            </button>}
          <button type="submit" className="peak-button peak-button--primary peak-nl-submit" disabled={busy}>
            <span>{!selectedSite && onDiscover && prompt.trim() ? '탐색 시작' : '검토 시작'}</span>
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5m-6 6 6-6 6 6" /></svg>
          </button>
        </div>
      </form>

      <div className="peak-nl-suggestions" role="group" aria-label="추천 검토 요청">
        {SUGGESTED_HOME_REQUESTS.map(item => (
          <button
            key={item.label}
            type="button"
            className="peak-button ax-chip-btn"
            disabled={busy}
            onClick={() => applySuggestion(item.promptForSite)}
          >
            {item.label}
          </button>
        ))}
        <button type="button" className="peak-button ax-chip-btn peak-nl-demo-link" disabled={busy} onClick={onOpenDemo}>
          시연 예시 보기 ↗
        </button>
      </div>
    </section>
  );
}
