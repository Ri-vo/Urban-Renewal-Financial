// 사용자 흐름 1~4단계 (Dashboard · Atlas · Screening · Composition).
// 처음 시안(정적 HTML 클릭 프로토타입 v0.4.2)의 내용을 React+TypeScript로 옮기고,
// 탐색 단계에 없던 오류·0건·누락 상태와 "다음 단계" 버튼을 더했다. 숫자·사업지는 시안용 Fixture.
import React, { createContext, useContext, useState } from "react";
import { Tag, Btn, Seg, Kpi, Banner, go, Handoff, ReviewBar, StatusNow } from "./ui";
import { fmt, SCN, siteFlow, MONTHS } from "./data";
import { FlowChart } from "./ui";

export type FinGlobal = "ok" | "stale" | "null";
export interface Shared { site: SiteKey; setSite: (k: SiteKey) => void; fin: FinGlobal; setFin: (f: FinGlobal) => void; costAdj: number; setCostAdj: (n: number) => void; priceAdj: number; setPriceAdj: (n: number) => void; last: { id: string; n: string; label: string } }
export const FlowCtx = createContext<Shared>(null as unknown as Shared);
export const useFlow = () => useContext(FlowCtx);

export type SiteKey = "gc" | "mj" | "ds" | "mm";
interface Site { name: string; gu: string; type: string; stage: string; area: string; fin: string; mode: string; space: string; ready: number; calc: boolean; why: string; mock?: boolean }
export const SITES: Record<SiteKey, Site> = {
  gc: { name: "고척제4구역", gu: "구로구", type: "재개발", stage: "착공 이력 있음", area: "구역면적 42,207.9㎡", fin: "PF 모집 2,200억", mode: "Recorded 2026-06-30", space: "공식 경계 미확보 · 필지 개별 조회", ready: 5, calc: true, why: "계산 가능 (가정 기반)" },
  ds: { name: "대신빌라", gu: "도봉구 창동", type: "소규모재건축", stage: "사업시행인가", area: "구역면적 4,877.96㎡", fin: "자금수지보고서: 로그인 필요", mode: "Recorded 2026-06-30", space: "최신 단계 원문 대조 필요", ready: 3, calc: false, why: "계산 불가 · 열람 권한" },
  mj: { name: "마장동 382 일대", gu: "성동구", type: "재개발", stage: "추진위원회", area: "재무자료 미공개", fin: "설계자 입찰공고(마감 지남)", mode: "Recorded 2026-06-30", space: "공식 경계 미확보", ready: 2, calc: false, why: "계산 불가 · 재무자료 없음" },
  mm: { name: "면목7구역", gu: "중랑구", type: "재건축", stage: "Mock", area: "법규 Rule OFF", fin: "재무 입력 미확보", mode: "Recorded 2026-06-30", space: "공식 경계 미확보", ready: 2, calc: false, why: "계산 불가 · 입력 없음", mock: true },
};
const KEYS = Object.keys(SITES) as SiteKey[];
const GU: [string, number, number][] = [["도봉", 4, 0], ["노원", 5, 0], ["강북", 3, 1], ["중랑", 5, 1], ["은평", 1, 1], ["성북", 4, 1.9], ["종로", 2.8, 2], ["동대문", 4.9, 2.4], ["서대문", 1.6, 2.4], ["중구", 3, 2.9], ["성동", 4.4, 3.3], ["광진", 5.6, 3.1], ["마포", 1.3, 3.4], ["용산", 2.8, 3.8], ["강동", 6.7, 3], ["강서", 0, 3.9], ["양천", 0.4, 4.9], ["영등포", 1.7, 4.6], ["동작", 2.7, 4.9], ["서초", 3.9, 5.2], ["강남", 4.9, 4.6], ["송파", 6, 4.2], ["구로", 0.8, 5.9], ["금천", 1.8, 6], ["관악", 2.9, 6]];
const HAS: Record<string, SiteKey> = { 구로: "gc", 성동: "mj", 도봉: "ds", 중랑: "mm" };

// 구 단위 타일 지도. 공식 사업구역 경계가 아니라 구별 집계 위치만 보여 준다.
function TileMap({ sel, onPick, dim }: { sel: SiteKey; onPick?: (k: SiteKey) => void; dim?: boolean }) {
  const sx = 82, sy = 62, w = 68, h = 50;
  return (
    <svg viewBox="0 0 660 440" width="100%" role="group" aria-label="서울 구별 정비사업 후보 지도" style={{ opacity: dim ? 0.3 : 1 }}>
      <path d="M0 262 C120 236 210 300 330 268 S560 236 660 262" fill="none" stroke="#1d3355" strokeWidth="18" strokeLinecap="round" />
      {GU.map(([g, x, y]) => {
        const k = HAS[g], on = k === sel, X = 20 + x * sx, Y = 14 + y * sy;
        const body = <><rect x={X} y={Y} width={w} height={h} rx="8" className={"tile" + (k ? " has" : "") + (on ? " sel" : "")} /><text x={X + w / 2} y={Y + (k ? 22 : 30)} textAnchor="middle" className={"tile-t" + (on ? " sel" : "")}>{g}</text>{k && <text x={X + w / 2} y={Y + 40} textAnchor="middle" className={"tile-n" + (on ? " sel" : "")}>1곳</text>}</>;
        return k && onPick
          ? <g key={g} role="button" tabIndex={0} aria-label={`${g}구 ${SITES[k].name} 선택`} aria-pressed={on} onClick={() => onPick(k)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(k); } }} style={{ cursor: "pointer" }}>{body}</g>
          : <g key={g}>{body}</g>;
      })}
    </svg>
  );
}
const MapLegend = () => <div className="legend" aria-hidden="true"><span><i className="sw tsel" />선택</span><span><i className="sw thas" />후보 있음</span><span><i className="sw tnone" />후보 없음</span></div>;

// 1. Dashboard
export function Dashboard() {
  const { site, setSite, last, fin } = useFlow();
  const issues: [SiteKey, string, React.ReactNode, string, string][] = [
    ["gc", "수납 지연 시 차입 3.3배 · 대안 비교 중", <Tag k="der">수지 분석</Tag>, "ab", "A/B 비교"],
    ["mm", "법규 적용성 판단 보류", <Tag k="na">법규 확인</Tag>, "screen", "Screening"],
    ["mj", "추진위원회 단계 · 재무자료 미공개", <Tag k="unk">자료 부족</Tag>, "atlas", "Atlas"],
    ["ds", "자금수지보고서 로그인 필요", <Tag k="unk">열람 권한</Tag>, "atlas", "Atlas"],
  ];
  return (
    <div>
      <div className="row"><h1>Dashboard <small>UI-01 · 가정과 관심 후보의 핵심 이슈</small></h1><div className="row end"><Btn onClick={() => go("atlas")}>새 후보 탐색</Btn></div></div>
      <div className="resume" role="region" aria-label="이전 위치">
        <div><span className="resume-l">이전 위치</span><b className="resume-step"><i>{last.n}</i>{last.label}</b><span className="resume-s">{SITES[site].name} · {SITES[site].gu}{fin !== "ok" && <b className="warnc"> · 다시 계산 필요</b>}</span></div>
        <Btn primary onClick={() => go(last.id)} ariaLabel={`이전 위치 ${last.label} 화면으로 이동`}>{last.label} 화면으로 이동 →</Btn>
      </div>
      <div className="ribbon">
        <Kpi label="PF 연이율" value="5.0" unit="%" tag="asm" sub="+2%p 시 누적 이자 0.779 → 1.092억" />
        <Kpi label="직접공사비 · 고척4" value="3,175.7" unit="억원" tag="obs" sub="+10% 시 최대 차입 105.6 → 121.9억" />
        <Kpi label="관심 후보" value="4" unit="곳" sub="재개발 2 · 소규모재건축 1 · 재건축 1" />
        <Kpi label="핵심 리스크 · 고척4" value="352.9" unit="억원" tag="der" tone="warn" sub="수납 3개월 지연 시 최대 차입 (기준 105.6억)" />
      </div>
      <p className="note">금리·공사비는 실시간 시장지표가 아니라 시나리오 가정·공시값입니다.</p>
      <div className="two wide-l">
        <div className="card"><h2>서울 정비사업 후보 현황</h2><MapLegend /><TileMap sel={site} onPick={(k) => { setSite(k); go("atlas"); }} /><p className="note">구 단위 집계 · 공식 사업구역 경계 아님 · 서울시 OA-22856 2026-06-30 기준. 구를 누르면 Atlas에서 열립니다.</p></div>
        <div>
          <div className="card"><h2>핵심 정비사업 이슈 <small>관심 후보 4곳</small></h2>
            <table className="tbl left"><tbody>{issues.map(([k, d, tag, to, toLabel]) => <tr key={k}><th scope="row">{SITES[k].name}<div className="note">{d}</div></th><td>{tag}</td><td><Btn onClick={() => { setSite(k); go(to); }} ariaLabel={`${SITES[k].name} ${toLabel}에서 열기`}>{toLabel} →</Btn></td></tr>)}</tbody></table></div>
          <div className="card"><h2>데이터 기준일</h2>
            <table className="tbl left"><tbody>
              <tr><th scope="row">서울시 정비사업 목록</th><td>2026-06-30</td><td><Tag k="obs">수집됨</Tag></td></tr>
              <tr><th scope="row">국토부 아파트 실거래</th><td>구로 2026-06 · 302건</td><td><Tag k="obs">수집됨</Tag></td></tr>
              <tr><th scope="row">필지 · 건축물</th><td>개별 조회 · 동 표본</td><td><Tag k="unk">일부만</Tag></td></tr>
            </tbody></table></div>
        </div>
      </div>
    </div>
  );
}

// 2. Atlas — 원천 실패와 정상 0건, 범위 밖을 서로 다른 화면으로 구분한다.
type AtlasState = "ok" | "fail" | "zero";
export function Atlas({ initial = "ok" as AtlasState }) {
  const { site, setSite } = useFlow();
  const [st, setSt] = useState<AtlasState>(initial);
  const [region, setRegion] = useState("seoul");
  const s = SITES[site], out = region !== "seoul";
  const rows: [string, string][] = [["위치", s.gu], ["유형", s.type], ["추진 단계", s.stage], ["데이터 모드", s.mode], ["면적 · 재무", s.area], ["금융 · 기타", s.fin], ["공간 (지적도)", s.space], ["법규", "Rule OFF · 전문가 확인 필요"]];
  const blocked = out || st !== "ok";
  return (
    <div>
      <ReviewBar value={st} options={[["ok", "조회 완료"], ["fail", "자료를 못 불러왔을 때"], ["zero", "결과가 없을 때"]]} onChange={setSt} />
      <div className="row"><h1>Opportunity Atlas <small>UI-02 · 지도와 목록으로 정비구역 탐색</small></h1>{out ? <StatusNow kind="na">지원 범위 밖</StatusNow> : st === "ok" ? <StatusNow kind="ok">조회 완료</StatusNow> : st === "fail" ? <StatusNow kind="err">자료 조회 실패</StatusNow> : <StatusNow kind="unk">결과 0건</StatusNow>}</div>
      <div className="ctx"><label>지역 <select value={region} onChange={(e) => setRegion(e.target.value)} aria-label="지역"><option value="seoul">서울특별시</option><option value="all">전국 (준비 중)</option></select></label><span>원천 <b>서울시 OA-22856</b> · 2026-06-30</span><span>목록 수록이 현재 투자 가능을 뜻하지는 않습니다</span></div>
      {out && <Banner kind="warn" title="지원 범위 밖 · 전국 자료는 아직 없습니다">현재는 서울특별시(2026-06-30 기준)만 볼 수 있습니다. <Btn primary onClick={() => setRegion("seoul")}>서울로 돌아가기</Btn></Banner>}
      {!out && st === "fail" && <Banner kind="bad" title="원천 자료를 불러오지 못했습니다">후보가 없다는 뜻이 아닙니다. 다시 시도하거나, 기준일이 있는 저장본으로 계속할 수 있습니다. <Btn primary onClick={() => setSt("ok")}>다시 시도</Btn><Btn onClick={() => setSt("ok")}>저장본(2026-06-30)으로 계속</Btn></Banner>}
      {!out && st === "zero" && <Banner kind="info" title="조회는 됐지만 조건에 맞는 구역이 0건입니다">자료를 정상으로 받았고 결과가 없습니다. 사업 기회가 없다고 단정하지 않습니다. <Btn primary onClick={() => setSt("ok")}>조건 바꾸기</Btn></Banner>}
      <div className="two wide-l">
        <div className="card"><h2>지도 <small>구 단위 집계 · 지적도는 개별 필지 조회 시에만</small></h2><MapLegend /><TileMap sel={site} onPick={blocked ? undefined : setSite} dim={blocked} />
          <ul className="cov"><li>정비사업 목록 · 인허가 단계 <Tag k="obs">표시 중</Tag></li><li>사업구역 경계 · 전체 PNU <Tag k="unk">미확보 · 지도에 그리지 않음</Tag></li></ul></div>
        <div>
          <div className="card"><h2>정비구역 목록</h2>
            {blocked ? <div className="empty">{out ? "지원 범위 밖입니다." : st === "fail" ? "목록을 불러오지 못했습니다." : "조건에 맞는 구역이 없습니다."}</div> :
              <table className="tbl left"><thead><tr><th scope="col">사업지</th><th scope="col">유형</th><th scope="col">추진 단계</th><th scope="col">선택</th></tr></thead>
                <tbody>{KEYS.map((k) => <tr key={k} className={k === site ? "sel" : ""}><th scope="row">{SITES[k].name}<div className="note">{SITES[k].gu}</div></th><td>{SITES[k].type}</td><td>{SITES[k].mock ? <Tag k="na">Mock</Tag> : SITES[k].stage}</td><td><Btn onClick={() => setSite(k)} ariaLabel={`${SITES[k].name} 선택`}>{k === site ? "선택됨" : "보기"}</Btn></td></tr>)}</tbody></table>}</div>
          {!blocked && <div className="card"><h2>Inspector · {s.name}</h2>
            <dl className="kv">{rows.map(([l, v]) => <div key={l}><dt>{l}</dt><dd>{v}</dd></div>)}</dl></div>}
        </div>
      </div>
      <Handoff to="screen" toLabel="Screening" disabled={blocked} why={out ? "지원 범위 밖이라 넘길 사업지가 없습니다" : "목록이 없어 넘길 사업지가 없습니다"} carry={[["사업지", s.name], ["위치", s.gu], ["유형", s.type], ["추진 단계", s.stage]]} />
    </div>
  );
}

// 3. Screening — 필터가 실제로 동작하고, 0건이면 조건 해제로 돌아온다.
const TYPES = ["재개발", "재건축", "소규모재건축"];
const ITEMS: [string, React.ReactNode][] = [["① 후보 목록 수록", <Tag k="ok">가능</Tag>], ["② 공식 식별", <Tag k="asm">제한적</Tag>], ["③ 공간 · 필지", <Tag k="asm">제한적</Tag>], ["④ 인가 · 변경 판본", <Tag k="unk" />], ["⑤ 법적 적용성", <Tag k="na">Rule OFF</Tag>], ["⑥ 재무 입력", <Tag k="asm">가정만</Tag>], ["⑦ 시나리오 계산", <Tag k="ok">가능</Tag>]];
export function Screening() {
  const { site, setSite } = useFlow();
  const [types, setTypes] = useState<string[]>(TYPES);
  const [minReady, setMinReady] = useState(3);
  const [calcOnly, setCalcOnly] = useState(false);
  const pass = (k: SiteKey) => types.includes(SITES[k].type) && SITES[k].ready >= minReady && (!calcOnly || SITES[k].calc);
  const n = KEYS.filter(pass).length, s = SITES[site], ok = pass(site) && s.calc;
  const reset = () => { setTypes(TYPES); setMinReady(0); setCalcOnly(false); };
  return (
    <div>
      <div className="row"><h1>Screening <small>UI-03 · 계산할 자료가 있는지 1차 확인</small></h1></div>
      <div className="three scr">
        <div className="card"><h2>필터 조건</h2>
          <fieldset className="fs"><legend>사업 유형</legend>{TYPES.map((t) => <label key={t} className="chk"><input type="checkbox" checked={types.includes(t)} onChange={() => setTypes(types.includes(t) ? types.filter((x) => x !== t) : [...types, t])} />{t}</label>)}</fieldset>
          <fieldset className="fs"><legend>자료 준비도</legend><label className="chk">7개 항목 중 <select value={minReady} onChange={(e) => setMinReady(Number(e.target.value))} aria-label="최소 자료 준비도">{[0, 2, 3, 5].map((v) => <option key={v} value={v}>{v}</option>)}</select>개 이상 확인</label></fieldset>
          <fieldset className="fs"><legend>기초 수지</legend><label className="chk"><input type="checkbox" checked={calcOnly} onChange={() => setCalcOnly(!calcOnly)} />계산 가능한 곳만</label></fieldset>
          <p className="note">법규 자동 판정은 꺼져 있어(Rule OFF) 필터로 쓰지 않습니다. 통과 표시도 하지 않습니다.</p>
          {n === 0 ? <Banner kind="warn" title="조건에 맞는 후보가 0곳입니다">자료는 정상으로 받았습니다. <Btn primary onClick={reset}>조건 해제</Btn></Banner> : <Banner kind="info" title={`조건 충족 ${n}곳 / ${KEYS.length}곳`}>흐린 행은 현재 조건에서 제외된 후보입니다.</Banner>}
        </div>
        <div className="card"><h2>1차 스크리닝 결과</h2>
          <table className="tbl left"><thead><tr><th scope="col">사업지</th><th scope="col">단계</th><th scope="col">자료 준비도</th><th scope="col">기초 수지</th><th scope="col">선택</th></tr></thead>
            <tbody>{KEYS.map((k) => { const x = SITES[k]; return <tr key={k} className={k === site ? "sel" : ""} style={{ opacity: pass(k) ? 1 : 0.45 }}><th scope="row">{x.name}<div className="note">{x.gu} · {x.type}</div></th><td>{x.mock ? <Tag k="na">Mock</Tag> : x.stage}</td><td><span className="rd" aria-label={`7개 중 ${x.ready}개 확인`}>{Array.from({ length: 7 }, (_, i) => <i key={i} className={i < x.ready ? "on" : ""} />)}</span> {x.ready}/7</td><td>{x.calc ? <Tag k="asm">{x.why}</Tag> : <Tag k="err">{x.why}</Tag>}</td><td><Btn onClick={() => setSite(k)} ariaLabel={`${x.name} 선택`}>{k === site ? "선택됨" : "보기"}</Btn></td></tr>; })}</tbody></table>
          <p className="note">"계산 불가"는 수익이 나쁘다는 뜻이 아니라 필수 자료가 없다는 뜻입니다.</p></div>
        <div className="card"><h2>{s.name} · 점검</h2>
          {site === "gc" ? <><dl className="kv one">{ITEMS.map(([l, v]) => <div key={l}><dt>{l}</dt><dd>{v}</dd></div>)}</dl><p className="note"><b>추가 실사 자료 6건</b> — 변경인가 본문 · 항목별 사업비 · 확정 PF 약정 · 실제 수납 내역 · 사업구역 경계 · 재사용 권한</p></> :
            <><Banner kind="warn" title={s.why}>이 후보는 필수 자료가 없어 사업지 기준 계산을 열 수 없습니다.</Banner><ul className="cov"><li>필요한 것: {s.fin}</li><li>대안: 가정 4개만으로 계산 <Btn onClick={() => go("d9-direct")}>Direct Finance →</Btn></li><li>다른 후보 찾기 <Btn onClick={() => go("atlas")}>Atlas로</Btn></li></ul></>}
        </div>
      </div>
      <Handoff to="comp" toLabel="Composition" disabled={!ok} why={`${s.name}: ${pass(site) ? s.why : "현재 필터 조건에서 제외됨"} — 사업지 기준 계산으로 넘길 수 없습니다`} carry={[["사업지", s.name], ["자료 준비도", `${s.ready} / 7`], ["기초 수지", s.why], ["법규", "Rule OFF (판정 없음)"]]} extra={!ok ? <Btn onClick={() => go("d9-direct")}>가정만으로 계산해 보기</Btn> : undefined} />
    </div>
  );
}

// 4. Composition — 가정값을 바꾸면 Finance·A/B·Brief의 이전 계산이 옛 결과가 된다.
function Field({ label, tag, children }: { label: string; tag: React.ReactNode; children: React.ReactNode }) {
  return <div className="fld edit"><span>{label} {tag}</span>{children}</div>;
}
const RO = ({ v, unk }: { v: string; unk?: boolean }) => <output className={"ro" + (unk ? " unk" : "")}>{v}</output>;
type CompState = "ok" | "missing";
export function Composition({ initial = "ok" as CompState }) {
  const { fin, setFin, costAdj, setCostAdj, priceAdj, setPriceAdj } = useFlow();
  const [st, setSt] = useState<CompState>(initial);
  const [prev, setPrev] = useState<{ c: number; p: number } | null>(null);
  const change = (c: number, p: number) => { if (!prev) setPrev({ c: costAdj, p: priceAdj }); setCostAdj(c); setPriceAdj(p); setFin("stale"); };
  const undo = () => { if (prev) { setCostAdj(prev.c); setPriceAdj(prev.p); setPrev(null); setFin("ok"); } };
  const cost = 3175.69 * (1 + costAdj / 100), rev = 5849.9 * (1 + priceAdj / 100), miss = st === "missing";
  return (
    <div>
      <ReviewBar value={st} options={[["ok", "입력 완료"], ["missing", "필수 입력이 비었을 때"]]} onChange={setSt} />
      <div className="row"><h1>Composition · 고척제4구역 <small>UI-04 · 규모·상품·분양가·공사비</small></h1>{miss ? <StatusNow kind="err">필수 입력 없음</StatusNow> : fin === "stale" ? <StatusNow kind="stale">가정 변경됨 · 다시 계산 필요</StatusNow> : <StatusNow kind="ok">입력 완료</StatusNow>}</div>
      {miss && <Banner kind="bad" title="직접공사비가 비어 있어 Finance로 넘길 수 없습니다">0원으로 채우면 이익이 부풀려진 숫자가 나오므로 계산하지 않습니다. <Btn primary onClick={() => setSt("ok")}>공시값 3,175.69억 불러오기</Btn></Banner>}
      {!miss && fin === "stale" && <Banner kind="warn" title="가정을 바꿨습니다 · 이전 계산은 옛 결과가 됩니다">Finance·A/B 비교·Decision Brief의 숫자를 숨깁니다. Finance에서 재계산하세요. {prev && <Btn onClick={undo}>되돌리기</Btn>}<Btn primary onClick={() => go("fin")}>Finance에서 재계산 →</Btn></Banner>}
      <div className="three comp">
        <div>
          <div className="card"><h2><i className="n">1</i>사업 규모</h2>
            <Field label="총 세대수" tag={<Tag k="obs" />}><RO v="983 세대 (목록 기준)" /></Field>
            <Field label="구역면적" tag={<Tag k="obs" />}><RO v="42,207.9 ㎡" /></Field>
            <Field label="연면적" tag={<Tag k="unk" />}><RO v="최신 인가 도서 필요" unk /></Field>
            <Field label="용적률" tag={<Tag k="unk" />}><RO v="설계값 출처 필요" unk /></Field></div>
          <div className="card"><h2><i className="n">2</i>상품 구성</h2>
            <Field label="일반분양" tag={<Tag k="obs">분양공고</Tag>}><RO v="576 세대" /></Field>
            <Field label="조합원 · 임대 · 상가" tag={<Tag k="unk" />}><RO v="이번 계산에서 제외" unk /></Field></div>
        </div>
        <div>
          <div className="card"><h2><i className="n">3</i>분양가</h2>
            <Field label="최초 공급가 합계" tag={<Tag k="der" />}><RO v={`${fmt(rev)} 억원`} /></Field>
            <Field label="납부 비율" tag={<Tag k="obs">분양공고</Tag>}><RO v="계약 10 / 중도 60 / 잔금 30" /></Field>
            <label className="fld edit"><span>분양가 조정 <Tag k="asm">편집 가능</Tag></span><span className="num"><input type="number" step={1} min={-30} max={30} value={priceAdj} onChange={(e) => change(costAdj, Number(e.target.value))} aria-label="분양가 조정 (%)" /><em>% (0 = 최초 공고가 유지)</em></span></label></div>
          <div className="card"><h2><i className="n">4</i>공사비</h2>
            <Field label="직접공사비 (VAT 제외)" tag={<Tag k="obs">시공사 공시</Tag>}>{miss ? <RO v="비어 있음" unk /> : <RO v={`${fmt(cost, 2)} 억원`} />}</Field>
            <label className="fld edit"><span>공사비 조정 <Tag k="asm">편집 가능</Tag></span><span className="num"><input type="number" step={1} min={-30} max={50} value={costAdj} disabled={miss} onChange={(e) => change(Number(e.target.value), priceAdj)} aria-label="공사비 조정 (%)" /><em>% (+10% 시 3,493.26억)</em></span></label>
            <Field label="지급 일정" tag={<Tag k="asm" />}><RO v="39개월 균등 지급" /></Field>
            <Field label="기타 사업비 · 세금" tag={<Tag k="unk" />}><RO v="제외 (0으로 채우지 않음)" unk /></Field></div>
        </div>
        <div className="card"><h2>Finance로 넘길 값 <Tag k="asm">가정 기반</Tag></h2>
          <dl className="kv one"><div><dt>잠재 분양수입 (일반분양)</dt><dd>{fmt(rev)}억</dd></div><div><dt>직접공사비</dt><dd>{miss ? <Tag k="err">비어 있음</Tag> : `${fmt(cost)}억`}</dd></div><div><dt>공사비 지급</dt><dd>39개월 균등</dd></div><div><dt>수입 수납</dt><dd>10 / 60 / 30</dd></div></dl>
          <p className="note"><b>계산에서 빠진 것</b> — 조합원·임대·상가 수입, 토지보상, 세금·VAT, 이주비 금융, 금융 수수료. 실제 사업 전체 수지가 아닙니다.</p>
          <p className="note">Site · Plan v3 · 원천 2026-06-30을 Finance 계산까지 그대로 연결합니다.</p>
</div>
      </div>
      <Handoff to="fin" toLabel="Finance 계산" disabled={miss} why="직접공사비가 비어 있어 넘길 수 없습니다" carry={[["분양수입", `${fmt(rev)}억`], ["직접공사비", `${fmt(cost)}억`], ["공사비 지급", "39개월 균등"], ["수입 수납", "10 / 60 / 30"]]} />
    </div>
  );
}

// 0. 홈(소개) — 팀 노션 D16 "홈(랜딩) 화면 — 신규 제안"의 범위를 따른 연결용 화면.
// D16은 기획 승인 전이며 책임자의 v0.1 시안(peak-home.html)이 따로 있다. 여기서는 그 범위(상단 메뉴,
// 한 줄 소개와 주요 버튼, 제품 화면 미리보기, 핵심 기능 세 가지)만 따르고, 로그인·요금제·고객 사례는 넣지 않는다.
export function Home() {
  const feats: [string, string, string, string][] = [
    ["Opportunity", "후보 고르기", "지도와 목록에서 정비구역을 찾고, 계산할 자료가 있는지 먼저 확인합니다.", "atlas"],
    ["Deal Studio", "돈 흐름 계산", "세대수·분양가·공사비를 넣어 월별 수납·지급·차입을 계산합니다. 확인된 값과 가정을 구분해 보여 줍니다.", "comp"],
    ["Decision", "비교하고 판단 기록", "두 가정의 차이를 보고, 사람이 고른 판단과 메모를 근거와 함께 남깁니다.", "ab"],
  ];
  return (
    <div className="home">
      <header className="home-top"><b className="logo">peak</b><nav aria-label="홈 메뉴" className="home-menu"><a href="#home-feat">기능</a><a href="#home-prev">화면 미리보기</a><a href="#evidence">디자인 근거</a></nav><Btn primary onClick={() => go("dash")}>제품 둘러보기 →</Btn></header>
      <section className="hero">
        <p className="eyebrow">정비사업 개발·금융 의사결정 지원</p>
        <h1>후보를 고르고, 돈 흐름을 계산하고, 판단을 기록합니다.</h1>
        <p className="lead">재개발·재건축 사업을 검토할 때 흩어진 자료와 가정을 한 흐름으로 묶습니다. 투자·대출 승인을 대신 판단하지 않습니다.</p>
        <div className="row" style={{ justifyContent: "flex-start" }}><Btn primary onClick={() => go("dash")}>제품 둘러보기 →</Btn><Btn onClick={() => go("d9-direct")}>가정만으로 바로 계산해 보기</Btn></div>
        <p className="note">소개 문구는 팀 확정 전 임시안입니다. 로그인·회원가입은 이 시안에 없습니다.</p>
      </section>
      <section id="home-prev" className="card stage"><div className="row"><h2>화면 미리보기 · 월별 돈 흐름 <Tag k="asm">합성 예시</Tag></h2><Btn onClick={() => go("fin")}>Finance 화면 열기 →</Btn></div>
        <FlowChart flow={siteFlow(SCN.delay)} labels={MONTHS} h={260} /><p className="note">막대 위 = 들어온 돈, 아래 = 나간 돈, 선 = 빌린 돈 잔액. 실제 사업지의 수익이나 법적 판단이 아니라 화면을 보여 주기 위한 예시입니다.</p></section>
      <section id="home-feat" className="three">{feats.map(([en, ko, d, to], i) => <div className="card" key={en}><h2><i className="n">{i + 1}</i>{en} <small>{ko}</small></h2><p className="plain">{d}</p><div className="row end"><Btn onClick={() => go(to)} ariaLabel={`${en} 화면 열기`}>열어 보기 →</Btn></div></div>)}</section>
      <footer className="note">팀 노션 D16(홈 화면 신규 제안, 기획 승인 전)의 범위를 따른 연결용 화면 · D16 책임자의 v0.1 시안이 따로 있음 · TSX 시안 v0.4 · 검토 전</footer>
    </div>
  );
}
