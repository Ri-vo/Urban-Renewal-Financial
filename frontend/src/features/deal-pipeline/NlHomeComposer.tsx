import { useEffect, useId, useRef, useState } from 'react';
import { DEMO_SITES, SUGGESTED_HOME_REQUESTS } from '../ax-review/demo-fixtures';
import type { AxSiteOption } from '../ax-review/types';

interface Props {
  headingRef?: React.RefObject<HTMLHeadingElement | null>;
  busy?: boolean;
  extraSites?: AxSiteOption[];
  onStartReview: (site: AxSiteOption | null, prompt: string) => void;
}

export function NlHomeComposer({ headingRef, busy = false, extraSites = [], onStartReview }: Props) {
  const [prompt, setPrompt] = useState('');
  const [selectedSite, setSelectedSite] = useState<AxSiteOption | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [siteQuery, setSiteQuery] = useState('');
  const [hint, setHint] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const pickerRef = useRef<HTMLDivElement>(null);
  const inputId = useId();
  const pickerId = useId();

  useEffect(() => {
    if (!pickerOpen || typeof document === 'undefined' || typeof document.addEventListener !== 'function') return;
    function handleOutside(event: MouseEvent) {
      if (pickerRef.current && !pickerRef.current.contains(event.target as Node)) {
        setPickerOpen(false);
      }
    }
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, [pickerOpen]);

  const allSites = [...extraSites, ...DEMO_SITES];
  const needle = siteQuery.trim().normalize('NFKC').toLowerCase();
  const filteredSites = needle
    ? allSites.filter(site =>
        [site.name, site.region, site.projectType, site.stage].some(val =>
          val.normalize('NFKC').toLowerCase().includes(needle),
        ),
      )
    : allSites;

  function submitReview() {
    if (busy) return;
    if (!prompt.trim() && !selectedSite) {
      setHint('사업지를 선택하거나 검토할 내용을 입력해 주세요.');
      textareaRef.current?.focus();
      return;
    }
    setHint('');
    onStartReview(selectedSite, prompt);
  }

  function applySuggestion(promptForSite: (siteName?: string) => string) {
    const populated = promptForSite(selectedSite?.name);
    setPrompt(populated);
    setHint('');
    textareaRef.current?.focus();
  }

  return (
    <section className="peak-nl-hero" aria-labelledby="nl-home-heading">
      <div className="peak-nl-hero-head">
        <p className="peak-nl-eyebrow">정비사업 검토 워크스페이스</p>
        <h1 id="nl-home-heading" ref={headingRef} tabIndex={-1}>
          오늘은 어떤 사업을 검토할까요?
        </h1>
        <p className="peak-nl-desc">사업지를 선택하거나 필요한 검토를 자연어로 요청하세요.</p>
      </div>

      <form
        className="peak-nl-composer"
        onSubmit={event => {
          event.preventDefault();
          submitReview();
        }}
      >
        <div className="peak-nl-composer-top" ref={pickerRef}>
          <div className="peak-nl-site-controls">
            <button
              type="button"
              className={`peak-nl-site-pill${selectedSite ? ' is-selected' : ''}`}
              aria-expanded={pickerOpen}
              aria-controls={pickerId}
              disabled={busy}
              onClick={() => setPickerOpen(open => !open)}
            >
              {selectedSite ? `${selectedSite.name} · ${selectedSite.region}` : '+ 사업지 선택'}
            </button>
            {selectedSite && (
              <button
                type="button"
                className="peak-nl-site-clear"
                aria-label="선택한 사업지 해제"
                onClick={() => setSelectedSite(null)}
              >
                선택 해제
              </button>
            )}
          </div>

          {pickerOpen && (
            <div id={pickerId} className="peak-nl-site-popover" role="region" aria-label="검토할 사업지 선택">
              <div className="peak-nl-site-search">
                <input
                  type="search"
                  placeholder="사업지명 또는 지역 검색"
                  value={siteQuery}
                  onChange={event => setSiteQuery(event.target.value)}
                  onKeyDown={event => {
                    if (event.key === 'Escape') setPickerOpen(false);
                  }}
                />
              </div>
              <ul className="peak-nl-site-list">
                {filteredSites.length ? (
                  filteredSites.map(site => (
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
                          <span className={`cv-badge ${site.isDemo ? 'cv-b-muted' : 'cv-b-brown'}`}>
                            {site.isDemo ? '시연 예시' : '내 사업'}
                          </span>
                        </span>
                        <span className="peak-nl-site-meta">
                          {site.region} · {site.projectType} · {site.stage}
                        </span>
                      </button>
                    </li>
                  ))
                ) : (
                  <li className="peak-nl-site-empty">일치하는 사업지가 없습니다.</li>
                )}
              </ul>
            </div>
          )}
        </div>

        <label htmlFor={inputId} className="peak-sr-only">
          검토 요청 내용
        </label>
        <textarea
          id={inputId}
          ref={textareaRef}
          className="peak-nl-textarea"
          rows={2}
          disabled={busy}
          value={prompt}
          placeholder="예: 고척4의 최근 도급 사례와 분양시장, 수주 조건을 검토해 줘."
          onChange={event => {
            setPrompt(event.target.value);
            if (hint) setHint('');
          }}
          onKeyDown={event => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submitReview();
            }
          }}
        />

        <div className="peak-nl-composer-foot">
          <p className="peak-nl-support" role={hint ? 'status' : undefined}>
            {hint || '사업지만 선택해도 기본 검토를 시작할 수 있습니다.'}
          </p>
          <button
            type="submit"
            className="peak-button peak-button--primary peak-nl-submit"
            disabled={busy}
          >
            검토 시작 <span aria-hidden="true">↑</span>
          </button>
        </div>
      </form>

      <div className="peak-nl-suggestions" role="group" aria-label="추천 검토 요청">
        {SUGGESTED_HOME_REQUESTS.map(item => (
          <button
            key={item.label}
            type="button"
            className="peak-nl-suggestion-btn"
            disabled={busy}
            onClick={() => applySuggestion(item.promptForSite)}
          >
            {item.label}
          </button>
        ))}
      </div>
    </section>
  );
}
