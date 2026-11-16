import React, { useState } from "react";
import { SCN, ScnKey, siteFlow, MONTHS, fmt, dropCalc } from "./data";
import { Tag, Btn, Seg, Banner, FlowChart, Kpi, go, Handoff, ReviewBar, StatusNow } from "./ui";

const KEYS: ScnKey[] = ["base", "rate", "cost", "delay", "all"];
const d = (v: number, digits = 1) => (Math.abs(v) < 0.05 ? "—" : (v > 0 ? "+" : "") + fmt(v, digits));

function Matrix({ pick }: { pick: ScnKey }) {
  const b = SCN.base;
  return (
    <table className="tbl">
      <caption>같은 Site · 같은 기준일의 시나리오 5개 (억원, 기준 대비 Δ)</caption>
      <thead><tr><th scope="col">시나리오</th><th scope="col">최대 차입</th><th scope="col">Δ</th><th scope="col">누적 이자</th><th scope="col">Δ</th><th scope="col">피크 시점</th><th scope="col">IRR · DSCR</th></tr></thead>
      <tbody>{KEYS.map((k) => { const s = SCN[k]; return (
        <tr key={k} className={k === pick ? "sel" : ""}><th scope="row">{s.name}</th><td>{fmt(s.max)}</td><td className="dl">{d(s.max - b.max)}</td><td>{fmt(s.interest, 3)}</td><td className="dl">{d(s.interest - b.interest, 3)}</td><td>{s.peak} <em>예시</em></td><td><Tag k="na">비교 불가</Tag></td></tr>); })}</tbody>
    </table>
  );
}
// 구조 A: 표 중심
export function CompareA() {
  return (<div><h1>구조 A — 표 중심 <small>UI-06 A/B 비교</small></h1><div className="card"><Matrix pick="delay" /></div>
    <div className="card"><h2>차입 잔액 곡선</h2><FlowChart flow={siteFlow(SCN.delay)} compare={siteFlow(SCN.base)} labels={MONTHS} h={220} /></div></div>);
}
function DeltaBar({ label, a, b, unit, digits = 1 }: { label: string; a: number; b: number; unit: string; digits?: number }) {
  const mx = Math.max(a, b), ratio = b / a;
  return (
    <div className="dbar">
      <div className="dbar-h"><span>{label}</span><b className={b > a ? "up" : ""}>{d(b - a, digits)} {unit}{a > 0 && b !== a ? ` · ${fmt(ratio, 1)}배` : ""}</b></div>
      <div className="dbar-r"><em>A</em><i style={{ width: `${(a / mx) * 100}%` }} className="a" /><span>{fmt(a, digits)}</span></div>
      <div className="dbar-r"><em>B</em><i style={{ width: `${(b / mx) * 100}%` }} className="b" /><span>{fmt(b, digits)}</span></div>
    </div>
  );
}
// 구조 B: "무엇이 얼마나 달라졌나"가 화면 중심
export function CompareB() {
  const a = SCN.base, b = SCN.delay;
  return (<div><h1>구조 B — 차이 중심 <small>UI-06 A/B 비교</small></h1>
    <div className="card stage"><h2>A 기준 가정 → B 수납 3개월 지연</h2>
      <DeltaBar label="가장 많이 빌리는 금액" a={a.max} b={b.max} unit="억원" /><DeltaBar label="누적 이자" a={a.interest} b={b.interest} unit="억원" digits={3} /></div></div>);
}
export type CmpState = "ok" | "stale" | "site";
export function CompareFinal({ initial = "ok" as CmpState }) {
  const [bk, setBk] = useState<ScnKey>("delay");
  const [st, setSt] = useState<CmpState>(initial);
  const [table, setTable] = useState(true);
  const a = SCN.base, b = SCN[bk];
  return (
    <div>
      <ReviewBar value={st} options={[["ok", "비교 가능"], ["stale", "재계산이 필요할 때"], ["site", "사업지가 서로 다를 때"]]} onChange={setSt} />
      <div className="row"><h1>A/B 시나리오 비교 <small>UI-06 · 최종 시안</small></h1>{st === "ok" ? <StatusNow kind="ok">비교 가능</StatusNow> : st === "stale" ? <StatusNow kind="stale">다시 계산 필요</StatusNow> : <StatusNow kind="na">비교 불가 · 사업지가 다름</StatusNow>}</div>
      <div className="ctx"><span>Site <b>고척제4구역</b> · 기준일 2026-06-30</span><span>A <b>{a.name}</b></span>
        <label>B <select value={bk} onChange={(e) => setBk(e.target.value as ScnKey)} aria-label="비교 대안 B">{KEYS.filter((k) => k !== "base").map((k) => <option key={k} value={k}>{SCN[k].name}</option>)}</select></label></div>
      {st === "site" && <div className="gate"><Banner kind="bad" title="비교 불가 · A와 B의 Site가 다릅니다">이 화면은 같은 Site·같은 기준일의 시나리오만 비교합니다. 서로 다른 Site는 Cross-Site 비교 화면을 쓰세요.</Banner><div className="empty">차이를 계산하지 않았습니다.</div></div>}
      {st === "stale" && <Banner kind="warn" title="B는 입력이 바뀌기 전의 결과입니다">차이(Δ)를 표시하지 않습니다. B를 재계산하면 비교가 열립니다. <Btn primary onClick={() => go("fin")}>Finance에서 재계산 →</Btn></Banner>}
      {st !== "site" && <>
        <div className="card stage">
          <h2>무엇이 얼마나 달라지나</h2>
          {st === "stale" ? <div className="empty">Δ 비교 불가 — B가 Stale입니다. A 최대 차입 {fmt(a.max)}억원만 유효합니다.</div> : <>
            <DeltaBar label="가장 많이 빌리는 금액" a={a.max} b={b.max} unit="억원" />
            <DeltaBar label="누적 이자" a={a.interest} b={b.interest} unit="억원" digits={3} />
            <p className="say">{b.name}: 최대 차입이 기준의 {fmt(b.max / a.max, 1)}배입니다. 수입−공사비 차액이 같아도 중간에 필요한 돈은 달라집니다.</p></>}
          <ul className="cov"><li>피크 시점 A {a.peak} → B {b.peak} <Tag k="asm">시안용 예시</Tag></li><li>IRR · DSCR · PF 승인 가능성 <Tag k="na">비교 불가 · 미지원</Tag></li><li>한도 초과 미충당 A 0 / B 0 억원 <Tag k="der">산출</Tag></li></ul>
        </div>
        <div className="card"><div className="row"><h2>차입 잔액 — B(실선) vs A(점선)</h2><Btn onClick={() => setTable(!table)}>{table ? "표 접기" : "5개 시나리오 표 펼치기"}</Btn></div>
          <FlowChart flow={siteFlow(b)} compare={siteFlow(a)} labels={MONTHS} h={240} dim={st === "stale"} />{table && <Matrix pick={bk} />}</div>
      </>}
      <Handoff to="brief" toLabel="Decision Brief 작성" disabled={st !== "ok"} why={st === "stale" ? "B가 옛 결과라 차이를 넘길 수 없습니다 — Finance에서 재계산하세요" : "서로 다른 사업지는 이 화면에서 비교해 넘길 수 없습니다"} carry={[["기준 A", a.name], ["대안 B", b.name], ["최대 차입 차이", `${b.max - a.max >= 0 ? "+" : ""}${fmt(b.max - a.max)}억`], ["누적 이자 차이", `${b.interest - a.interest >= 0 ? "+" : ""}${fmt(b.interest - a.interest, 3)}억`]]} />
    </div>
  );
}


// Drop(사업 중단)을 고르면: 그 시점에 공사를 멈출 때 돈이 어떻게 되는지 보여 준다.
function OptNum({ label, value, onChange }: { label: string; value: number | null; onChange: (v: number | null) => void }) {
  return <span className="num"><input type="number" min={0} value={value ?? ""} placeholder="미확인" onChange={(e) => onChange(e.target.value === "" ? null : Math.max(0, Number(e.target.value)))} aria-label={`${label} (억원, 비워 두면 미확인)`} /><em>억원</em></span>;
}
export function DropPanel() {
  const [k, setK] = useState<ScnKey>("delay");
  const [month, setMonth] = useState(19);
  const [rate, setRate] = useState(10);
  const [ratio, setRatio] = useState(100);
  const [builder, setBuilder] = useState<number | null>(null);
  const [site, setSite] = useState<number | null>(null);
  const s = SCN[k], o = dropCalc(s, { month, penaltyRate: rate, contractRatio: ratio, builder, site });
  return (
    <div className="card drop" aria-live="polite">
      <div className="row"><h2>Drop 하면 비용은 어떻게 되나 <small>{MONTHS[month]}에 공사를 멈추는 경우 · 억원</small></h2>
        <Seg label="기준 계산" value={k} options={[["base", "A 기준 가정"], ["delay", "B 수납 3개월 지연"]]} onChange={setK} /></div>
      <label className="fld edit"><span>중단 시점 <Tag k="asm">편집 가능</Tag></span>
        <input type="range" min={0} max={39} value={month} onChange={(e) => setMonth(Number(e.target.value))} aria-label="중단 시점" aria-valuetext={MONTHS[month]} style={{ width: "100%" }} /></label>
      <div className="ribbon">
        <Kpi label="멈춰도 돌려줘야 하는 돈 (확인된 최소)" value={fmt(o.known)} unit="억원" tone="bad" sub={o.unknown ? `+ 미확인 ${o.unknown}항목 (계약서 필요)` : "미확인 항목 없음"} />
        <Kpi label="이미 써서 되돌릴 수 없는 사업비" value={fmt(o.paid)} unit="억원" tag="der" sub={`공사비 ${fmt(o.constr)} + 이자 ${fmt(o.interest, 3)}`} />
        <Kpi label="멈추면 쓰지 않게 되는 공사비" value={fmt(o.remain)} unit="억원" tag="der" sub={`총 ${fmt(s.cost, 2)} 중 남은 부분`} />
      </div>
      <table className="tbl">
        <caption>항목별 내역 — 누구에게 얼마를, 무엇을 근거로</caption>
        <thead><tr><th scope="col">항목</th><th scope="col">누구에게</th><th scope="col">금액</th><th scope="col">근거</th></tr></thead>
        <tbody>
          <tr><th scope="row">① 받은 분양대금 반환</th><td>수분양자</td><td>{fmt(o.recv)}</td><td><Tag k="der">산출</Tag> 중단 시점까지 수납 합계. 이미 공사비로 썼으므로 새로 마련해야 함</td></tr>
          <tr><th scope="row">② 빌린 돈 상환</th><td>대주</td><td>{fmt(o.bal)}</td><td><Tag k="der">산출</Tag> 중단 시점 차입 잔액. 기한이익 상실 시 연체이자는 약정서 필요</td></tr>
          <tr><th scope="row">③ 분양계약 해제 위약금</th><td>수분양자</td><td>{fmt(o.penalty)}</td><td><Tag k="asm">가정</Tag> 공급대금 5,849.9 ×
            <input type="number" min={0} max={100} value={ratio} onChange={(e) => setRatio(Math.max(0, Math.min(100, Number(e.target.value))))} aria-label="계약 체결 비율 (%)" className="mini" />% 계약 ×
            <input type="number" min={0} max={100} value={rate} onChange={(e) => setRate(Math.max(0, Math.min(100, Number(e.target.value))))} aria-label="위약금율 (%)" className="mini" />% (표준공급계약서 통상 10%, 실제 계약서 확인)</td></tr>
          <tr><th scope="row">④ 시공계약 해지 정산·손해배상</th><td>시공사</td><td>{builder === null ? <Tag k="unk">미확인</Tag> : fmt(builder)}</td><td><OptNum label="시공계약 해지 정산" value={builder} onChange={setBuilder} /> 도급계약서의 해지·기성 정산 조항 필요. 0으로 채우지 않음</td></tr>
          <tr><th scope="row">⑤ 현장 안전조치·원상복구·유지</th><td>현장</td><td>{site === null ? <Tag k="unk">미확인</Tag> : fmt(site)}</td><td><OptNum label="현장 안전조치·원상복구" value={site} onChange={setSite} /> 견적 필요. 0으로 채우지 않음</td></tr>
        </tbody>
        <tfoot><tr><th scope="row">합계 (①~⑤)</th><td /><td><b>{fmt(o.known)}</b>{o.unknown ? " +α" : ""}</td><td>{o.unknown ? `미확인 ${o.unknown}항목이 빠진 최소 금액입니다` : "입력한 값 기준"}</td></tr></tfoot>
      </table>
      <p className="say">①+② = {fmt(o.recv + o.bal)}억원은 이미 쓴 사업비 {fmt(o.paid)}억원과 같은 돈입니다. 공사를 멈춰도 그 재원(분양대금·차입)은 갚아야 하고, 여기에 위약금과 해지 정산이 더해집니다.</p>
      <p className="note">월별 금액은 시안용 예시 곡선에서 더한 값이며 엔진 출력이 아닙니다. 분양보증이 있으면 보증기관이 먼저 환급하고 사업주체에게 청구할 수 있어 ①의 상대방이 달라집니다. 조합원 분담금·이주비·철거비 정산, 대체 시공사 선정 비용, 세금은 계산하지 않습니다. 중단 주체(조합·시공사·대주)와 귀책에 따라 부담이 달라지며 서비스는 이를 판단하지 않습니다.</p>
    </div>
  );
}

export type BriefState = "draft" | "saved" | "stale" | "fail";
export function Brief({ initial = "draft" as BriefState, initialDec = "조건 수정" }) {
  const [st, setSt] = useState<BriefState>(initial);
  const [dec, setDec] = useState(initialDec);
  const [memo, setMemo] = useState("수납 지연 3개월 시 최대 차입 352.9억 — 한도 이내이나 분양 일정 리스크 큼. 사업비 항목·수납 실적 확보 요청.");
  const sec: [string, React.ReactNode][] = [
    ["사업 개요", <>서울 구로구 고척제4구역 재개발 · 총 983세대 <Tag k="obs">Obs</Tag> · 일반분양 576세대</>],
    ["시장", <>구로구 아파트 실거래 2026-06 302건 수집 <Tag k="obs">Obs</Tag> · 신규 분양가로 대입하지 않음</>],
    ["재무", <>최대 차입 A 105.6억 → B 352.9억 <Tag k="der">Der</Tag> · 누적 이자 0.779 → 6.051억</>],
    ["리스크", <>금리 +2%p보다 수납 지연이 자금 부족을 크게 키움 · 인가 변경본·확정 PF 약정 <Tag k="unk">Unk</Tag></>],
    ["다음 행동", <>분양 수납 실적과 사업비 항목 확보 후 재평가</>],
  ];
  return (
    <div>
      <ReviewBar value={st} options={[["draft", "작성 중"], ["saved", "저장 완료"], ["fail", "저장에 실패했을 때"], ["stale", "재계산이 필요할 때"]]} onChange={setSt} />
      <div className="row"><h1>Decision Brief · 고척제4구역 <small>UI-07 · 최종 시안</small></h1>{st === "draft" ? <StatusNow kind="asm">작성 중 · 저장 전</StatusNow> : st === "saved" ? <StatusNow kind="ok">저장 완료</StatusNow> : st === "fail" ? <StatusNow kind="err">저장 실패</StatusNow> : <StatusNow kind="stale">다시 계산 필요 · 저장 불가</StatusNow>}</div>
      <div className="ctx"><span>비교 <b>A 기준 가정 vs B 수납 3개월 지연</b></span><span>계산 2026-11-10 · dev1-monthly-1.0</span><span>원천 기준일 2026-06-30</span><span>판정 범위 scenario_only · 법규 Rule OFF</span></div>
      {st === "stale" && <Banner kind="bad" title="저장할 수 없습니다 · 입력이 바뀌어 다시 계산해야 합니다">Brief에 담긴 숫자가 현재 입력과 맞지 않습니다. 재계산 후 저장하세요. 메모는 그대로 유지됩니다.</Banner>}
      {st === "fail" && <Banner kind="bad" title="저장하지 못했습니다 · 연결 오류">판단과 메모는 이 화면에 그대로 남아 있습니다. 저장된 것으로 표시하지 않습니다. <Btn primary onClick={() => setSt("saved")}>다시 시도</Btn></Banner>}
      {st === "saved" && <Banner kind="info" title="저장됨 · 2026-11-12 14:02">이 브라우저에만 저장됩니다(시안). 다른 사람과 공유되지 않습니다.</Banner>}
      <div className="five">{sec.map(([h, body], i) => <div className="card" key={h}><h2><i className="n">{i + 1}</i>{h}</h2><p>{body}</p></div>)}</div>
      <div className="two">
        <div className="card"><h2>판단 <small>사람이 고릅니다 — 서비스는 투자·대출 승인을 판단하지 않습니다</small></h2>
          <div className="seg wide" role="radiogroup" aria-label="판단" onKeyDown={(e) => { const b = Array.from(e.currentTarget.querySelectorAll("button")), i = b.indexOf(document.activeElement as HTMLButtonElement), n = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0; if (n && i >= 0) { e.preventDefault(); const t = b[(i + n + b.length) % b.length]; t.focus(); t.click(); } }}>{["검토 계속", "조건 수정", "보류", "Drop"].map((x) => <button key={x} role="radio" aria-checked={dec === x} tabIndex={dec === x ? 0 : -1} className={(dec === x ? "on" : "") + (x === "Drop" ? " danger" : "")} onClick={() => { setDec(x); if (st === "saved") setSt("draft"); }}>{x === "Drop" ? "Drop (사업 중단)" : x}</button>)}</div>
          {dec === "Drop" && <p className="note">Drop은 판단 기록입니다. 저장해도 계약 해지·통지는 실행되지 않습니다. 아래에서 중단 시 비용을 확인하세요.</p>}</div>
        <div className="card"><h2>메모</h2><textarea value={memo} onChange={(e) => { setMemo(e.target.value); if (st === "saved") setSt("draft"); }} aria-label="판단 메모" rows={3} />
          <div className="row end"><span className="note">{st === "draft" ? "저장하지 않은 변경이 있습니다" : ""}</span><Btn>복사</Btn><Btn primary disabled={st === "stale"} onClick={() => setSt("saved")}>저장</Btn></div></div>
      </div>
      {dec === "Drop" && <DropPanel />}
      <div className="row end mt"><Btn onClick={() => go("ab")}>← A/B 비교</Btn>{dec === "조건 수정" && <Btn onClick={() => go("comp")}>조건 수정하러 Composition으로</Btn>}<Btn onClick={() => go("run")}>계산 기록 확인 (Run 유효성)</Btn><Btn primary={st === "saved"} disabled={st !== "saved"} onClick={() => go("dash")}>저장 완료 · Dashboard로</Btn></div>
    </div>
  );
}

interface Run { id: string; at: string; scn: string; st: "ok" | "stale" | "err" | "na"; why: string }
const RUNS0: Run[] = [
  { id: "R-014", at: "11-10 13:41", scn: "B 수납 3개월 지연", st: "ok", why: "현재 입력과 일치" },
  { id: "R-013", at: "11-10 13:38", scn: "공사비 +10%", st: "stale", why: "공사비 3,175.69 → 3,493.26억 변경 후 재계산 안 함" },
  { id: "R-012", at: "11-10 13:30", scn: "A 기준 가정", st: "ok", why: "현재 입력과 일치" },
  { id: "R-011", at: "11-10 13:22", scn: "금리 미입력", st: "err", why: "PF 연이율 없음 — 0으로 채우지 않음" },
  { id: "R-010", at: "11-10 13:15", scn: "IRR 요청", st: "na", why: "IRR·DSCR은 모델 미지원" },
];
export function RunValidity() {
  const [runs, setRuns] = useState(RUNS0);
  const [undo, setUndo] = useState<Run[] | null>(null);
  const recalc = (id: string) => { setUndo(runs); setRuns(runs.map((r) => (r.id === id ? { ...r, st: "ok", why: "재계산 완료 — 현재 입력과 일치" } : r))); };
  const n = (s: Run["st"]) => runs.filter((r) => r.st === s).length;
  return (
    <div>
      <h1>계산 결과 유효성 <small>UI-08 Run Validation · 최종 시안</small></h1>
      <div className="ribbon"><Kpi label="지금 쓸 수 있는 결과" value={String(n("ok"))} unit="건" tag="ok" /><Kpi label="다시 계산해야 함" value={String(n("stale"))} unit="건" tag="stale" tone="warn" /><Kpi label="계산 불가" value={String(n("err"))} unit="건" tag="err" tone="bad" /><Kpi label="모델 미지원" value={String(n("na"))} unit="건" tag="na" /></div>
      {undo && <Banner kind="info" title="재계산했습니다">방금 한 재계산을 되돌릴 수 있습니다. <Btn onClick={() => { setRuns(undo); setUndo(null); }}>되돌리기</Btn></Banner>}
      <div className="card"><table className="tbl">
        <caption>고척제4구역 · Plan v3의 계산 기록 (최신순)</caption>
        <thead><tr><th scope="col">Run</th><th scope="col">시각</th><th scope="col">시나리오</th><th scope="col">상태</th><th scope="col">이유</th><th scope="col">할 수 있는 일</th></tr></thead>
        <tbody>{runs.map((r) => <tr key={r.id}><th scope="row">{r.id}</th><td>{r.at}</td><td>{r.scn}</td><td><Tag k={r.st} /></td><td>{r.why}</td>
          <td>{r.st === "stale" ? <Btn primary onClick={() => recalc(r.id)} ariaLabel={`${r.id} 재계산`}>재계산</Btn> : r.st === "err" ? <Btn onClick={() => go("fin")}>입력 채우기</Btn> : r.st === "ok" ? <Btn onClick={() => go("ab")}>비교·Brief에 사용</Btn> : <span className="note">할 수 있는 일 없음</span>}</td></tr>)}</tbody>
      </table></div>
      <p className="note">Stale·계산 불가·미지원 결과는 A/B 비교와 Brief에 넣을 수 없습니다. 상태는 값의 출처(Observed/Derived/Assumed/Unknown)와 별개입니다.</p>
    </div>
  );
}
