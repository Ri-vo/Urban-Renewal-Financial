import { createPortal } from 'react-dom';
import { CvModal } from '../../shared/ui/CvModal';
import { useAtlasLayers } from './atlas-layers';
import { parcelMapProjection } from './parcel-data';
import { MAP_WIDTH, MAP_HEIGHT } from './parcel-projection';
import { useEffect, useMemo, useState } from 'react';
import { LatestRequest } from '../../api';
import { isExactAddress, loadCandidateParcels, loadParcelDetails, neighborhood, parcelFailure, projectParcels, resolvePnu, searchParcels, type AddressCandidate, type ParcelDetails, type ParcelFeature } from './parcel-data';
import { StateBlock, type StateTone } from '../../shared/ui/StateBlock';

const format = (value: number | null | undefined) => value == null ? '미확인' : value.toLocaleString('ko-KR');

export function ParcelMap({ active, sourceVersion, siteIds, onSite, busy, anchorSiteId, referenceSiteId }: {
  active: boolean; sourceVersion: string; siteIds: readonly string[]; onSite: (id: string) => void; busy: boolean;
  anchorSiteId?: string; referenceSiteId?: string;
}) {
  const [features, setFeatures] = useState<ParcelFeature[]>([]);
  const [selected, setSelected] = useState<Record<string, ParcelFeature>>({});
  const [details, setDetails] = useState<Record<string, ParcelDetails>>({});
  const [query, setQuery] = useState('');
  const [mapFull, setMapFull] = useState(false);
  useEffect(() => { if (!active) setMapFull(false); }, [active]);
  const [candidates, setCandidates] = useState<AddressCandidate[]>([]);
  const [searching, setSearching] = useState(false);
  const [message, setMessage] = useState('');
  const [revision, setRevision] = useState(0);
  const [request] = useState(() => new LatestRequest());
  const background: string[] = [];
  const projection = useMemo(() => parcelMapProjection(features), [features]);
  const layers = useAtlasLayers(active, projection);
  const [layerSlot, setLayerSlot] = useState<HTMLElement | null>(null);
  useEffect(() => { setLayerSlot(document.getElementById('atlas-layer-slot')); }, []);
  const parcels = useMemo(() => projectParcels(features, projection), [features, projection]);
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
  // 지도 영역이 비었을 때 이유를 조회 중 · 0건 · 미지원 · 실패로 나눠 보여준다
  const emptyTone: StateTone = /조회 중/.test(message) ? 'loading'
    : /미설정|연결되지 않아|사용 불가|사용할 수 없|인증 실패|지원 범위 밖/.test(message) ? 'unsupported'
    : /실패|제한|초과/.test(message) ? 'error' : 'empty';
  const emptyTitle = { loading: '필지를 불러오는 중입니다', empty: '표시할 필지가 없습니다', unsupported: '지도에서 필지를 확인할 수 없습니다', error: '필지를 불러오지 못했습니다' }[emptyTone];
  const summaryItems: [string, string][] = [['선택 필지', `${chosen.length}필지`], ['지도 산출 면적 합계', area === null ? '–' : `${format(area)} m²`], ['면적 반영', chosen.length ? `0 / ${chosen.length}건` : '–']];

  useEffect(() => {
    if (!active) return;
    setCandidates([]);
    setSearching(false);
    setSelected({});
    setDetails({});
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
  }, [active, anchorSiteId, referenceSiteId, sourceVersion, request, revision]);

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

  const mapSvg = (label: string) => <svg ref={label === '필지 지도 · 주황은 선택한 필지' ? layers.svg : undefined} viewBox={`0 0 ${MAP_WIDTH} ${MAP_HEIGHT}`} role="img" aria-label={label} preserveAspectRatio="xMidYMid meet">
            {background.map(points => <polygon key={points} points={points} fill="#FFFFFF" stroke="#D6D5CE" strokeWidth="1.2" />)}
            {parcels.map(parcel => <polygon key={parcel.feature.properties.pnu + ":" + parcel.index} data-pnu={parcel.feature.properties.pnu} points={parcel.points} fill={selected[parcel.feature.properties.pnu] ? '#F4A983' : '#FFFFFF'}
              stroke={selected[parcel.feature.properties.pnu] ? '#9A4523' : '#CFCEC7'} strokeWidth="1.6" style={{ cursor: 'pointer' }} tabIndex={busy ? -1 : 0} onClick={() => { if (!busy) toggle(parcel.feature); }}
              onKeyDown={event => { if (!busy && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); toggle(parcel.feature); } }}><title>{parcel.feature.properties.address ?? parcel.feature.properties.pnu}</title></polygon>)}
            <path d="" fill="none" stroke="#543E35" strokeWidth="2" strokeDasharray="6 5" />
            <path d="" stroke="#E6E5E0" strokeWidth="14" /><path d="" stroke="#E6E5E0" strokeWidth="12" />
            {layers.overlay}
          </svg>;

  function toggle(feature: ParcelFeature) {
    const id = feature.properties.pnu;
    setSelected(value => {
      const next = { ...value };
      if (next[id]) delete next[id];
      else next[id] = feature;
      return next;
    });
  }

  function cancelSearch(message = '주소 검색 취소') {
    request.invalidate();
    setCandidates([]);
    setSearching(false);
    setFeatures([]);
    setSelected({});
    setDetails({});
    setMessage(message);
  }

  function find(candidate?: AddressCandidate) {
    const value = query.trim();
    if (!value || referenceSiteId) return;
    if (candidate && (!candidate.pnu || !isExactAddress(candidate, value) || !candidates.includes(candidate))) return;
    setFeatures([]);
    setSelected({});
    setDetails({});
    if (!candidate) setCandidates([]);
    setSearching(true);
    setMessage('주소·PNU 조회 중');
    void request.run<{ features: ParcelFeature[]; message: string; candidates?: AddressCandidate[]; selected?: ParcelFeature[] }>(async signal => {
      const search = candidate ? await resolvePnu(candidate.pnu!, signal) : await searchParcels(value, signal);
      if (search.state === 'candidates') return { features: [], candidates: search.candidates,
        message: search.candidates.some(row => isExactAddress(row, value) && row.pnu)
          ? '정확한 주소 후보를 선택하세요 · 선택 전에는 필지를 확정하지 않습니다'
          : '선택 가능한 정확 후보가 없습니다 · 지번 또는 전체 도로명주소로 다시 검색하세요' };
      if (search.reason === 'rate_limited') return { features: [], message: '도로명 주소 호출 제한 · 잠시 후 다시 시도하세요' };
      if (search.reason === 'access_denied') return { features: [], message: '도로명 주소 서비스 인증 실패 · 지번 또는 PNU로 조회하세요' };
      if (search.reason === 'missing_credentials') return { features: [], message: '도로명 주소 인증 키 미설정 · 지번 또는 PNU로 조회하세요' };
      if (search.state === 'address_service_unavailable') return { features: [], message: '도로명 주소 서비스 사용 불가 · 지번 또는 PNU로 조회하세요' };
      if (search.state === 'address_retryable') return { features: [], message: '도로명 주소 조회 실패 · 재시도하거나 지번으로 조회하세요' };
      if (!search.features.length) return { features: [], message: '검색 결과 0건 · 조회 범위 미확인' };
      // Validate identity and current edition before publishing a selected search result.
      for (const feature of search.features) {
        if (!feature.properties.source_edition) throw Error('atlas_edition_missing');
        await loadParcelDetails(feature, signal);
      }
      const view = await neighborhood(search.features, signal, true);
      const [first] = search.features;
      const label = search.features.length === 1 ? first.properties.address ?? first.properties.pnu
        : `검색 필지 ${search.features.length}건`;
      return { ...view, selected: search.features, message: [`지적 조회 기준 ${label}`, '등록 후보 선택 유지',
        search.state === 'partial' ? '일부 필지 조회' : '', view.message].filter(Boolean).join(' · ') };
    }, reply => {
      setSearching(false);
      if ('error' in reply) { setMessage(parcelFailure(reply.error)); return; }
      setCandidates(reply.value.candidates ?? []);
      setFeatures(reply.value.features);
      setSelected(Object.fromEntries((reply.value.selected ?? []).map(feature => [feature.properties.pnu, feature])));
      setMessage(reply.value.message);
    });
  }

  return <section aria-labelledby="parcel-map-title" className="cv-stack">
    <div className="cv-head-row" style={{ alignItems: 'flex-end' }}><h3 id="parcel-map-title" className="cv-h2">지도에서 필지 찾기</h3></div>
    {layerSlot ? createPortal(layers.controls, layerSlot) : layers.controls}
    <div className="cv-surface cv-parcel-map">
      <form className="cv-parcel-search" onSubmit={event => { event.preventDefault(); find(); }}>
        <span className="cv-input" style={{ flex: 1 }}><input value={query} disabled={!!referenceSiteId} aria-label="지번 또는 도로명주소" placeholder="지번 또는 도로명주소" title="지번, 도로명주소 또는 PNU로 검색" onChange={event => { cancelSearch(''); setQuery(event.target.value); }} /></span>
        <button type="submit" className="peak-button" disabled={!!referenceSiteId}>주소 검색</button>
      </form>
      {status && parcels.length > 0 && <p className="cv-parcel-message" role="status">{status}</p>}
      {!!candidates.length && <p className="cv-small cv-address-count">후보 {candidates.length}건 · 하나를 고르면 지도에 표시합니다</p>}
      {!!candidates.length && <ul aria-label="도로명 주소 후보" className="cv-address-list">
        {candidates.map((candidate, index) => {
          const exact = isExactAddress(candidate, query);
          return <li key={index}><button type="button" className="cv-address-choice"
            disabled={busy || !exact || !candidate.pnu} onClick={() => find(candidate)}>
            <strong>{candidate.road_address}</strong><span>지번 · {candidate.lot_address || '미제공'}</span>
            <span className="cv-small">{!exact ? '다른 도로 또는 부정확한 주소 · 선택 불가' : !candidate.pnu ? '유효 PNU 없음 · 선택 불가' : `PNU ${candidate.pnu} · 이 주소 선택`}</span>
          </button></li>;
        })}
      </ul>}
      {(searching || !!candidates.length) && <button type="button" className="peak-button" onClick={() => cancelSearch()}>주소 검색 취소</button>}
      <div className="cv-parcel-canvas">
        {mapSvg('필지 지도 · 주황은 선택한 필지')}
        {!parcels.length && <StateBlock tone={emptyTone} title={emptyTitle} compact
          action={emptyTone === 'error' ? <button type="button" className="peak-button" onClick={() => setRevision(value => value + 1)}>다시 조회</button> : undefined}>
          {status || '지번·도로명주소·PNU로 조회하거나 등록 후보를 고르세요'}{emptyTone !== 'loading' && <p>등록 후보 목록과 상세는 그대로 쓸 수 있습니다</p>}</StateBlock>}
        {layers.legend}
        <button type="button" className="peak-button cv-map-full-open" onClick={() => setMapFull(true)}>지도 확대</button>
      </div>
      <CvModal open={mapFull && active} onClose={() => setMapFull(false)} title="필지 지도 확대" wide>
        <p>동일 조회 범위 확대 · 선택 {chosen.length}필지 · 지도 산출 면적 {area === null ? '미확인' : `${format(area)} m²`}</p>
        <div className="cv-parcel-canvas"><svg viewBox={`0 0 ${MAP_WIDTH} ${MAP_HEIGHT}`} role="img" aria-label="확대 필지 지도 · 주황은 선택한 필지">
          {background.map(points => <polygon key={points} points={points} fill="#FFFFFF" stroke="#D6D5CE" strokeWidth="1.2" />)}
          {parcels.map(parcel => <polygon key={parcel.feature.properties.pnu + ":" + parcel.index} data-pnu={parcel.feature.properties.pnu} points={parcel.points} fill={selected[parcel.feature.properties.pnu] ? '#F4A983' : '#FFFFFF'}
            stroke={selected[parcel.feature.properties.pnu] ? '#9A4523' : '#CFCEC7'} strokeWidth="1.6" style={{ cursor: 'pointer' }} tabIndex={busy ? -1 : 0} onClick={() => { if (!busy) toggle(parcel.feature); }}
            onKeyDown={event => { if (!busy && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); toggle(parcel.feature); } }}><title>{parcel.feature.properties.address ?? parcel.feature.properties.pnu}</title></polygon>)}
          <path d="" fill="none" stroke="#543E35" strokeWidth="2" strokeDasharray="6 5" />
          <path d="" stroke="#E6E5E0" strokeWidth="14" /><path d="" stroke="#E6E5E0" strokeWidth="12" />
          {layers.overlay}
        </svg>
          {layers.legend}
        </div>
        {layers.statuses}
      </CvModal>
      <div className="cv-panel cv-parcel-summary">
        <div>{summaryItems.map(([label, value]) =>
          <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
        <div className="cv-parcel-actions"><button className="peak-button" disabled={!chosen.length} onClick={() => setSelected({})}>선택 해제</button><button className="peak-button" onClick={() => { cancelSearch(''); setQuery(''); setRevision(value => value + 1); }}>초기화</button></div>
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
