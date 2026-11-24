import { useEffect, useState } from 'react';
import { LatestRequest } from '../../api';
import { loadCandidateParcels, loadParcelDetails, loadParcels, projectParcels, searchParcels, type ParcelDetails, type ParcelFeature } from './parcel-data';

const format = (value: number | null | undefined) => value == null ? '미확인' : value.toLocaleString('ko-KR');

export function ParcelMap({ active, sourceVersion, siteIds, onSite, busy, referenceSiteId }: {
  active: boolean; sourceVersion: string; siteIds: readonly string[]; onSite: (id: string) => void; busy: boolean; referenceSiteId?: string;
}) {
  const [features, setFeatures] = useState<ParcelFeature[]>([]);
  const [selected, setSelected] = useState<Record<string, ParcelFeature>>({});
  const [details, setDetails] = useState<Record<string, ParcelDetails>>({});
  const [query, setQuery] = useState('');
  const [message, setMessage] = useState('');
  const [revision, setRevision] = useState(0);
  const [request] = useState(() => new LatestRequest());
  const layer = false;
  const background: string[] = [];
  const parcels = projectParcels(features);
  const chosen = Object.values(selected).map(feature => {
    const { pnu, address, map_area_m2, source_edition, reference_date } = feature.properties;
    const detail = details[pnu]?.source_edition === source_edition ? details[pnu] : undefined;
    const membership = detail?.membership;
    const related = membership?.mode === 'recorded' && membership.state === 'available'
      ? membership.relationships.filter(row => row.pnu === pnu && row.source_version === sourceVersion &&
        row.pnu_identity.status === 'success' && row.official_membership.status === 'success' && siteIds.includes(row.site_id))
      : [];
    const relation = related.length === 1 ? related[0] : undefined;
    return { id: pnu, pnu, addr: address ?? pnu, mapArea: map_area_m2, officialArea: detail?.official_area?.value_m2 ?? null,
      zone: detail?.designations.groups.zone.items.map(item => item.name).filter(Boolean).join(' · ') || '미확인',
      source: detail?.official_area?.source ?? detail?.designations.source ?? '지적 뷰포트',
      cross: '미확인', version: [reference_date, source_edition].filter(Boolean).join(' · ') || '미확인',
      notice: detail?.notices.map(notice => notice.label).join(' · ') || '미확인',
      site: relation?.site_name ?? null, siteId: relation?.site_id, warn: !relation };
  });
  const area = chosen.length && chosen.every(parcel => parcel.mapArea != null)
    ? chosen.reduce((sum, parcel) => sum + (parcel.mapArea ?? 0), 0) : null;
  const unmapped = chosen.filter(parcel => !parcel.site).length;

  useEffect(() => {
    if (!active) return;
    void request.run(async signal => {
      if (referenceSiteId) return loadCandidateParcels(referenceSiteId, signal);
      const reply = await loadParcels(signal);
      if (reply.state !== 'ok') throw Error('atlas_unavailable');
      return reply.features;
    }, reply => {
      if ('error' in reply) {
        setFeatures([]);
        setMessage('필지 자료를 조회할 수 없습니다 · 제공 범위 미확인');
        return;
      }
      setFeatures(reply.value);
      setMessage(reply.value.length ? '' : '조회 범위에서 반환된 필지가 없습니다 · 제공 범위 미확인');
    });
    return () => request.invalidate();
  }, [active, referenceSiteId, request, revision]);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    setDetails({});
    for (const feature of Object.values(selected)) {
      void loadParcelDetails(feature, controller.signal).then(detail => {
        if (detail && !controller.signal.aborted) setDetails(value => ({ ...value, [detail.pnu]: detail }));
      }).catch(() => { /* Keep unavailable fields unset. */ });
    }
    return () => controller.abort();
  }, [active, selected]);

  function toggle(feature: ParcelFeature) {
    const id = feature.properties.pnu;
    setSelected(value => {
      const next = { ...value };
      if (next[id]) delete next[id];
      else next[id] = feature;
      return next;
    });
  }

  function find() {
    const value = query.trim();
    if (!value || referenceSiteId) return;
    setMessage('주소 조회 중');
    void request.run(signal => searchParcels(value, signal), reply => {
      if ('value' in reply && reply.value.state === 'candidates') {
        setMessage('주소 후보를 하나로 확정할 수 없습니다 · 지번 또는 전체 도로명주소를 입력하세요');
        return;
      }
      if ('error' in reply || !['matched', 'partial', 'unmatched'].includes(reply.value.state)) {
        setMessage('주소 검색 결과를 확정할 수 없습니다 · 지번이나 도로명을 확인하세요');
        return;
      }
      setFeatures(reply.value.features);
      setSelected({});
      setMessage(reply.value.features.length
        ? (reply.value.state === 'partial' ? '일부 필지 조회 · 전체 범위 미확인' : '')
        : '검색 결과 0건 · 조회 범위 미확인');
    });
  }

  return <section aria-labelledby="parcel-map-title" className="cv-stack">
    <div className="cv-head-row" style={{ alignItems: 'flex-end' }}><h3 id="parcel-map-title" className="cv-h2">지도에서 필지 찾기</h3>
      <button className="peak-button" aria-pressed={layer} disabled title="도시계획 범례에 대응하는 검증된 레이어 미연결">{layer ? '도시계획 레이어 끄기' : '도시계획 레이어 켜기'}</button></div>
    <div className="cv-surface cv-parcel-map">
      <form className="cv-parcel-search" onSubmit={event => { event.preventDefault(); find(); }}>
        <span className="cv-input" style={{ flex: 1 }}><input value={query} disabled={!!referenceSiteId} aria-label="지번 또는 도로명주소" placeholder="지번 또는 도로명주소" onChange={event => setQuery(event.target.value)} /></span>
        <button type="submit" className="peak-button" disabled={!!referenceSiteId}>주소 검색</button>
      </form>
      {message && <p className="cv-parcel-message" role="status">{message}</p>}
      <div className="cv-parcel-canvas">
        <svg viewBox="0 0 640 380" role="img" aria-label="필지 지도 · 주황은 선택한 필지">
          {background.map(points => <polygon key={points} points={points} fill="#FFFFFF" stroke="#D6D5CE" strokeWidth="1.2" />)}
          <g aria-hidden="true" opacity={layer ? 1 : 0}><path d="" fill="#F4A983" opacity="0.12" /><path d="" fill="#543E35" opacity="0.07" /></g>
          {parcels.map(parcel => <polygon key={parcel.feature.properties.pnu + ":" + parcel.index} points={parcel.points} fill={selected[parcel.feature.properties.pnu] ? '#F4A983' : '#FFFFFF'}
            stroke={selected[parcel.feature.properties.pnu] ? '#9A4523' : '#CFCEC7'} strokeWidth="1.6" style={{ cursor: 'pointer' }} tabIndex={busy ? -1 : 0} onClick={() => { if (!busy) toggle(parcel.feature); }}
            onKeyDown={event => { if (!busy && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); toggle(parcel.feature); } }}><title>{parcel.feature.properties.address ?? parcel.feature.properties.pnu}</title></polygon>)}
          <path d="" fill="none" stroke="#543E35" strokeWidth="2" strokeDasharray="6 5" />
          <path d="" stroke="#E6E5E0" strokeWidth="14" /><path d="" stroke="#E6E5E0" strokeWidth="12" />
        </svg>
        {layer && <div className="cv-parcel-legend"><strong>도시계획 레이어</strong><span><i style={{ background: '#F4A983', opacity: 0.5 }} />제2종일반주거지역</span><span><i style={{ background: '#543E35', opacity: 0.3 }} />준주거지역</span><span><i className="dash" />후보 표시 경계</span></div>}
      </div>
      <div className="cv-panel cv-parcel-summary">
        <div>{[['선택 필지', `${chosen.length}필지`], ['지도 산출 면적 합계', area === null ? '–' : `${format(area)} m²`], ['면적 반영', chosen.length ? `0 / ${chosen.length}건` : '–']].map(([label, value]) =>
          <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
        <div className="cv-parcel-actions"><button className="peak-button" disabled={!chosen.length} onClick={() => setSelected({})}>선택 해제</button><button className="peak-button" onClick={() => { setSelected({}); setQuery(''); setFeatures([]); setMessage(''); setRevision(value => value + 1); }}>초기화</button></div>
      </div>
      {unmapped > 0 && <p className="cv-note-sand" style={{ alignSelf: 'stretch' }}>미매핑 필지 {unmapped}건 · 등록 후보와 연결되지 않아 개발안·사업수지 연결에는 포함되지 않습니다</p>}
    </div>
    <div className="cv-stack" style={{ gap: 8 }}>{chosen.map(parcel => <details key={parcel.id} className="cv-surface cv-parcel" onToggle={event => { if (event.currentTarget.open && parcel.siteId && !busy) onSite(parcel.siteId); }}>
      <summary><span><strong>{parcel.addr}</strong><span className="cv-sub">지도 산출 {format(parcel.mapArea)} m² · 공식 지적 {parcel.officialArea === null ? '미확인' : format(parcel.officialArea)} m²</span></span>
        <span className="cv-parcel-badges"><span className={`cv-badge ${parcel.site ? 'cv-b-brown' : 'cv-b-sand'}`}>{parcel.site ? `${parcel.site} 매핑` : '미매핑'}</span>{parcel.warn && <span className="cv-badge cv-b-sand">경계 판본 미확인</span>}</span></summary>
      <dl>{[['PNU', parcel.pnu], ['지정현황', parcel.zone], ['출처', parcel.source], ['교차', parcel.cross], ['기준일·판본', parcel.version], ['고시', parcel.notice]].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
    </details>)}</div>
    <p className="cv-tech">Atlas 지적 자료 · 면적은 확인한 범위에서만 표시하며 금융 입력에는 자동 반영하지 않습니다</p>
  </section>;
}
