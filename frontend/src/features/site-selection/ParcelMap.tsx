import { useEffect, useMemo, useState } from 'react';
import { LatestRequest } from '../../api';
import { loadCandidateParcels, loadParcelDetails, neighborhood, parcelFailure, projectParcels, searchParcels, type ParcelDetails, type ParcelFeature } from './parcel-data';

const format = (value: number | null | undefined) => value == null ? '미확인' : value.toLocaleString('ko-KR');

export function ParcelMap({ active, sourceVersion, siteIds, onSite, busy, anchorSiteId, referenceSiteId }: {
  active: boolean; sourceVersion: string; siteIds: readonly string[]; onSite: (id: string) => void; busy: boolean;
  anchorSiteId?: string; referenceSiteId?: string;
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
  const parcels = useMemo(() => projectParcels(features), [features]);
  const omitted = useMemo(() => features.length - new Set(parcels.map(parcel => parcel.feature.properties.pnu)).size, [features, parcels]);
  const status = [message, omitted ? `SVG에서 표현할 수 없는 필지 ${omitted}건 제외` : ''].filter(Boolean).join(' · ');
  const chosen = Object.values(selected).map(feature => {
    const { pnu, address, map_area_m2, source_edition, reference_date } = feature.properties;
    const detail = details[pnu]?.source_edition === source_edition ? details[pnu] : undefined;
    const membership = detail?.membership;
    const related = membership?.mode === 'recorded' && membership.state === 'available'
      ? membership.relationships.filter(row => row.pnu === pnu && row.source_version === sourceVersion &&
        row.pnu_identity.status === 'success' && row.official_membership.status === 'success' && siteIds.includes(row.site_id))
      : [];
    const relation = related.length === 1 ? related[0] : undefined;
    const overlap = membership?.mode === 'recorded' && membership.relationships.some(row =>
      row.pnu === pnu && row.site_id === (referenceSiteId ?? anchorSiteId) && row.reference_overlap?.status === 'success');
    return { id: pnu, pnu, addr: address ?? pnu, mapArea: map_area_m2 ?? detail?.map_area_m2, officialArea: detail?.official_area?.value_m2 ?? null,
      zone: detail?.designations.groups.zone.items.map(item => item.name).filter(Boolean).join(' · ') || '미확인',
      source: detail?.official_area?.source ?? source_edition ?? '미확인',
      cross: overlap ? '참고 경계 교차 기록 · 공식 소속 별도 확인' : '미확인',
      version: [detail?.reference_date ?? reference_date ?? '기준일 미제공', source_edition].filter(Boolean).join(' · '),
      notice: detail?.notices.map(notice => notice.label).join(' · ') || '미확인',
      site: relation?.site_name ?? null, siteId: relation?.site_id, warn: !relation };
  });
  const area = chosen.length && chosen.every(parcel => parcel.mapArea != null)
    ? chosen.reduce((sum, parcel) => sum + (parcel.mapArea ?? 0), 0) : null;
  const unmapped = chosen.filter(parcel => !parcel.site).length;

  useEffect(() => {
    if (!active) return;
    setFeatures([]);
    setMessage('필지 자료 조회 중');
    void request.run(async signal => {
      const site = referenceSiteId ?? anchorSiteId;
      const anchors = site ? await loadCandidateParcels(site, signal) : [];
      if (referenceSiteId) return { features: anchors, message: anchors.length
        ? '등록 사업지의 참고 필지 · 공식 소속 별도 확인' : '표시할 등록 사업지 참고 필지가 없습니다' };
      const view = await neighborhood(anchors, signal);
      return { ...view, message: view.message || '후보 참고 위치 주변 지적 조회 · 공식 사업지 경계 미확인' };
    }, reply => {
      if ('error' in reply) {
        setFeatures([]);
        setMessage(parcelFailure(reply.error));
        return;
      }
      setFeatures(reply.value.features);
      setMessage(reply.value.message);
    });
    return () => request.invalidate();
  }, [active, anchorSiteId, referenceSiteId, request, revision]);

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
    setFeatures([]);
    setMessage('주소·PNU 조회 중');
    void request.run(async signal => {
      const search = await searchParcels(value, signal);
      if (search.state === 'candidates') return { features: [], message: '주소 후보를 하나로 확정할 수 없습니다 · 지번 또는 전체 도로명주소를 입력하세요' };
      if (search.reason === 'rate_limited') return { features: [], message: '도로명 주소 호출 제한 · 잠시 후 다시 시도하세요' };
      if (search.reason === 'access_denied') return { features: [], message: '도로명 주소 서비스 인증 실패 · 지번 또는 PNU로 조회하세요' };
      if (search.state === 'address_service_unavailable') return { features: [], message: '도로명 주소 서비스 사용 불가 · 지번 또는 PNU로 조회하세요' };
      if (search.state === 'address_retryable') return { features: [], message: '도로명 주소 조회 실패 · 재시도하거나 지번으로 조회하세요' };
      if (!search.features.length) return { features: [], message: '검색 결과 0건 · 조회 범위 미확인' };
      const view = await neighborhood(search.features, signal, true);
      const [first] = search.features;
      const label = search.features.length === 1 ? first.properties.address ?? first.properties.pnu
        : `검색 필지 ${search.features.length}건`;
      return { ...view, message: [`지적 조회 기준 ${label}`, '등록 후보 선택 유지',
        search.state === 'partial' ? '일부 필지 조회' : '', view.message].filter(Boolean).join(' · ') };
    }, reply => {
      if ('error' in reply) { setMessage(parcelFailure(reply.error)); return; }
      setFeatures(reply.value.features);
      setMessage(reply.value.message);
    });
  }

  return <section aria-labelledby="parcel-map-title" className="cv-stack">
    <div className="cv-head-row" style={{ alignItems: 'flex-end' }}><h3 id="parcel-map-title" className="cv-h2">지도에서 필지 찾기</h3>
      <button className="peak-button" aria-pressed={layer} disabled title="도시계획 범례에 대응하는 검증된 레이어 미연결">{layer ? '도시계획 레이어 끄기' : '도시계획 레이어 켜기'}</button></div>
    <div className="cv-surface cv-parcel-map">
      <form className="cv-parcel-search" onSubmit={event => { event.preventDefault(); find(); }}>
        <span className="cv-input" style={{ flex: 1 }}><input value={query} disabled={!!referenceSiteId} aria-label="지번 또는 도로명주소" placeholder="지번 또는 도로명주소" title="지번, 도로명주소 또는 PNU로 검색" onChange={event => setQuery(event.target.value)} /></span>
        <button type="submit" className="peak-button" disabled={!!referenceSiteId}>주소 검색</button>
      </form>
      {status && <p className="cv-parcel-message" role="status">{status}</p>}
      <div className="cv-parcel-canvas">
        <svg viewBox="0 0 640 380" role="img" aria-label="필지 지도 · 주황은 선택한 필지">
          {background.map(points => <polygon key={points} points={points} fill="#FFFFFF" stroke="#D6D5CE" strokeWidth="1.2" />)}
          <g aria-hidden="true" opacity={layer ? 1 : 0}><path d="" fill="#F4A983" opacity="0.12" /><path d="" fill="#543E35" opacity="0.07" /></g>
          {parcels.map(parcel => <polygon key={parcel.feature.properties.pnu + ":" + parcel.index} data-pnu={parcel.feature.properties.pnu} points={parcel.points} fill={selected[parcel.feature.properties.pnu] ? '#F4A983' : '#FFFFFF'}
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
