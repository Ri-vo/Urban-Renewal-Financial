import { useEffect, useRef, useState } from 'react';

// 지도에서 필지 찾기 · 캔버스 v0.4 배치.
// TODO(API): 필지·주소 검색·도시계획 레이어는 Atlas Level 2(#160) 데이터로 바꾼다. 지금 값은 모두 합성 예시다.
interface Parcel {
  id: string; addr: string; pnu: string; mapArea: number; officialArea: number | null; zone: string; source: string;
  cross: string; version: string; notice: string; site: string | null; warn?: boolean; points: string;
}
const parcels: Parcel[] = [
  { id: 'P1', addr: '합성구 합성동 101-1', pnu: '11xxx-10101-0001 (합성)', mapArea: 1604, officialArea: 1620, zone: '제2종일반주거 · 정비구역', source: '연속지적도 (합성)', cross: '도로 4%', version: '2026-10-01 · v3', notice: '정비구역 지정 고시 2025-08 (합성)', site: '1구역 재개발', points: '120,90 230,80 240,170 130,180' },
  { id: 'P2', addr: '합성구 합성동 101-2', pnu: '11xxx-10101-0002 (합성)', mapArea: 1688, officialArea: 1702, zone: '제2종일반주거 · 정비구역', source: '연속지적도 (합성)', cross: '없음', version: '2026-10-01 · v3', notice: '정비구역 지정 고시 2025-08 (합성)', site: '1구역 재개발', points: '240,80 350,72 358,160 248,170' },
  { id: 'P3', addr: '합성구 합성동 103', pnu: '11xxx-10103-0000 (합성)', mapArea: 1520, officialArea: null, zone: '제2종일반주거', source: '연속지적도 (합성)', cross: '공원 2%', version: '2026-10-01 · v3', notice: '변경 고시 2026-03 · 경계 판본 미확인', site: '1구역 재개발', warn: true, points: '130,188 242,178 250,262 138,272' },
  { id: 'P4', addr: '합성구 합성동 104-5', pnu: '11xxx-10104-0005 (합성)', mapArea: 1398, officialArea: 1410, zone: '제2종일반주거', source: '연속지적도 (합성)', cross: '없음', version: '2026-10-01 · v3', notice: '해당 없음', site: null, points: '250,176 360,168 368,250 258,260' },
  { id: 'P5', addr: '합성구 합성동 110-2', pnu: '11xxx-10110-0002 (합성)', mapArea: 1450, officialArea: 1466, zone: '준주거', source: '연속지적도 (합성)', cross: '없음', version: '2026-10-01 · v3', notice: '해당 없음', site: '중앙역 사업지 예시', points: '370,70 470,64 476,150 376,158' },
  { id: 'P6', addr: '합성구 합성동 111', pnu: '11xxx-10111-0000 (합성)', mapArea: 1502, officialArea: 1511, zone: '준주거', source: '연속지적도 (합성)', cross: '도로 3%', version: '2026-10-01 · v3', notice: '해당 없음', site: '중앙역 사업지 예시', points: '376,166 478,158 486,240 384,248' },
];
const background = ['20,80 112,92 122,182 30,190', '30,200 128,190 136,276 40,284', '40,292 140,282 146,350 46,356', '146,280 252,270 258,345 152,352',
  '262,268 372,258 378,338 266,344', '390,256 490,248 498,330 384,338', '486,60 590,54 596,140 482,148', '490,158 598,150 604,232 496,240', '500,248 606,240 612,320 506,328'];
const initial = { P1: true, P2: true, P3: true } as Record<string, boolean>;
const format = (value: number) => value.toLocaleString('ko-KR');

export function ParcelMap() {
  const [selected, setSelected] = useState<Record<string, boolean>>(initial);
  const [layer, setLayer] = useState(false);
  const [query, setQuery] = useState('합성동 101-1');
  const [message, setMessage] = useState('');
  const chosen = parcels.filter(parcel => selected[parcel.id]);
  const area = chosen.reduce((sum, parcel) => sum + parcel.mapArea, 0);
  const unmapped = chosen.filter(parcel => !parcel.site).length;
  const toggle = (id: string) => setSelected(value => ({ ...value, [id]: !value[id] }));
  const [full, setFull] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (full && !node.open) node.showModal();
    if (!full && node.open) node.close();
  }, [full]);
  const mapSvg = (label: string) => <svg viewBox="0 0 640 380" role="img" aria-label={label} preserveAspectRatio="xMidYMid meet">
    {background.map(points => <polygon key={points} points={points} fill="#FFFFFF" stroke="#D6D5CE" strokeWidth="1.2" />)}
    <g aria-hidden="true" opacity={layer ? 1 : 0}><path d="M0 0 H380 V380 H0 Z" fill="#F4A983" opacity="0.12" /><path d="M380 0 H640 V380 H380 Z" fill="#543E35" opacity="0.07" /></g>
    {parcels.map(parcel => <polygon key={parcel.id} points={parcel.points} fill={selected[parcel.id] ? '#F4A983' : parcel.site ? '#FBE3D5' : '#FFFFFF'}
      stroke={selected[parcel.id] ? '#9A4523' : '#CFCEC7'} strokeWidth="1.6" style={{ cursor: 'pointer' }} onClick={() => toggle(parcel.id)}><title>{parcel.addr}</title></polygon>)}
    <path d="M115 85 L360 66 L372 255 L132 278 Z" fill="none" stroke="#543E35" strokeWidth="2" strokeDasharray="6 5" />
    <path d="M0 360 L640 300" stroke="#E6E5E0" strokeWidth="14" /><path d="M600 0 L620 380" stroke="#E6E5E0" strokeWidth="12" />
  </svg>;
  const legend = layer && <div className="cv-parcel-legend"><strong>도시계획 레이어</strong><span><i style={{ background: '#F4A983', opacity: 0.5 }} />제2종일반주거지역</span><span><i style={{ background: '#543E35', opacity: 0.3 }} />준주거지역</span><span><i className="dash" />후보 표시 경계</span></div>;
  const summaryItems: [string, string][] = [['선택 필지', `${chosen.length}필지`], ['지도 산출 면적 합계', `${format(area)} m²`], ['면적 반영', chosen.length ? `${chosen.filter(parcel => parcel.site !== null).length} / ${chosen.length}건` : '–']];
  return <section aria-labelledby="parcel-map-title" className="cv-stack">
    <div className="cv-head-row" style={{ alignItems: 'flex-end' }}><h3 id="parcel-map-title" className="cv-h2">지도에서 필지 찾기</h3>
      <button className="peak-button" aria-pressed={layer} onClick={() => setLayer(!layer)}>{layer ? '도시계획 레이어 끄기' : '도시계획 레이어 켜기'}</button></div>
    <div className="cv-surface cv-parcel-map">
      <form className="cv-parcel-search" onSubmit={event => { event.preventDefault(); const hit = parcels.find(parcel => parcel.addr.includes(query.trim())); if (hit && query.trim()) { setSelected(value => ({ ...value, [hit.id]: true })); setMessage(''); } else setMessage('검색 결과 0건 · 지번이나 도로명을 다시 확인하세요 · 조회는 정상입니다'); }}>
        <span className="cv-input" style={{ flex: 1 }}><input value={query} aria-label="지번 또는 도로명주소" placeholder="지번 또는 도로명주소" onChange={event => setQuery(event.target.value)} /></span>
        <button type="submit" className="peak-button">주소 검색</button>
      </form>
      {message && <p className="cv-parcel-message" role="status">{message}</p>}
      <div className="cv-parcel-canvas">
        {mapSvg('필지 지도 · 합성 예시. 점선은 등록 후보 1구역 재개발의 표시 경계, 주황은 선택한 필지')}
        <button type="button" className="cv-map-full-open" onClick={() => setFull(true)}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" /></svg>전체 화면</button>
        {legend}
      </div>
      <div className="cv-panel cv-parcel-summary">
        <div>{summaryItems.map(([label, value]) =>
          <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
        <div className="cv-parcel-actions"><button className="peak-button" disabled={!chosen.length} onClick={() => setSelected({})}>선택 해제</button><button className="peak-button" onClick={() => { setSelected(initial); setQuery('합성동 101-1'); setMessage(''); }}>초기화</button></div>
      </div>
      {unmapped > 0 && <p className="cv-note-sand" style={{ alignSelf: 'stretch' }}>미매핑 필지 {unmapped}건 · 등록 후보와 연결되지 않아 개발안·사업수지 연결에는 포함되지 않습니다</p>}
    </div>
    <div className="cv-stack" style={{ gap: 8 }}>{chosen.map(parcel => <details key={parcel.id} className="cv-surface cv-parcel">
      <summary><span><strong>{parcel.addr}</strong><span className="cv-sub">지도 산출 {format(parcel.mapArea)} m² · 공식 지적 {parcel.officialArea === null ? '미확인' : format(parcel.officialArea)} m²</span></span>
        <span className="cv-parcel-badges"><span className={`cv-badge ${parcel.site ? 'cv-b-brown' : 'cv-b-sand'}`}>{parcel.site ? `${parcel.site} 매핑` : '미매핑'}</span>{parcel.warn && <span className="cv-badge cv-b-sand">경계 판본 미확인</span>}</span></summary>
      <dl>{[['PNU', parcel.pnu], ['지정현황', parcel.zone], ['출처', parcel.source], ['교차', parcel.cross], ['기준일·판본', parcel.version], ['고시', parcel.notice]].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
    </details>)}</div>
    <p className="cv-tech">필지·면적·지정현황은 합성 예시입니다 · Atlas Level 2 지도 데이터가 연결되면 실제 값으로 바뀝니다</p>
    <dialog ref={dialog} className="cv-map-full" aria-labelledby="parcel-map-full-title" onClose={() => setFull(false)} onCancel={() => setFull(false)}>
      {full && <div className="cv-map-full-inner">
        <div className="cv-map-full-head">
          <h2 id="parcel-map-full-title">지도에서 필지 찾기</h2>
          <div className="cv-map-full-summary">{summaryItems.map(([label, value]) => <span key={label}>{label} <strong>{value}</strong></span>)}</div>
          <button type="button" className="peak-button" aria-pressed={layer} onClick={() => setLayer(!layer)}>{layer ? '도시계획 레이어 끄기' : '도시계획 레이어 켜기'}</button>
          <button type="button" className="cv-modal-close" aria-label="전체 화면 닫기" onClick={() => setFull(false)}><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg></button>
        </div>
        <div className="cv-map-full-canvas">{mapSvg('필지 지도 전체 화면 · 합성 예시. 필지를 누르면 선택과 해제가 바뀝니다')}{legend}</div>
      </div>}
    </dialog>
  </section>;
}
