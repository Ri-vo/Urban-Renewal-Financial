import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { FinanceA, FinanceB, FinanceFinal, DirectFinance, FinState, LinkState } from "./d9";
import { CompareA, CompareB, CompareFinal, Brief, RunValidity, CmpState, BriefState } from "./d14";
import { Home, Dashboard, Atlas, Screening, Composition, FlowCtx, Shared, SiteKey, FinGlobal, SITES } from "./flow";
import { go } from "./ui";

const REFS: { n: string; t: string; url: string; kind: string; right: string; take: string }[] = [
  { n: "R1-1", t: "Lena River Sedimentation — NASA Earth Observatory (2022)", url: "https://earthobservatory.nasa.gov/images/150076/lena-river-sedimentation", kind: "자연물 (제품 화면 밖)", right: "NASA 공개 이미지 · 재사용 조건은 원문에서 확인 필요, 이미지는 복제하지 않고 링크만", take: "한 줄기가 갈라지고 퇴적이 쌓이는 모양 → 돈이 들어오고 나가며 '빌린 돈'이 쌓였다 빠지는 흐름. 색보다 밝기 차이로 층을 구분" },
  { n: "R1-2", t: "Lena River Delta (Landsat Earth as Art) — NASA Earth Observatory", url: "https://earthobservatory.nasa.gov/images/2704/lena-river-delta", kind: "자연물 (제품 화면 밖)", right: "USGS EROS 제공 · 링크만", take: "어두운 바탕 위 가는 물길의 대비 → 네이비 바탕에서 선 하나(차입 잔액)만 가장 밝게" },
  { n: "R1-3", t: "Minard, 1812 러시아 원정 흐름 지도 (1869) — Wikimedia Commons", url: "https://commons.wikimedia.org/wiki/File:Minard.png", kind: "인쇄 그래픽 (제품 화면 밖)", right: "1869년 작 · 퍼블릭 도메인으로 알려짐, 링크만", take: "띠의 굵기가 곧 양이고 시간축 하나에 원인(기온)을 같이 둠 → 0선 위아래 막대 굵기 = 금액, 같은 축에 '최초 부족월' 표시" },
  { n: "R1-4", t: "GitHub Compare view (base ↔ compare) — GitHub Docs", url: "https://docs.github.com/en/pull-requests/how-tos/commit-changes/comparing-commits", kind: "화면 전체 사례 (소프트웨어)", right: "문서 링크만", take: "기준(base)을 고정하고 비교 대상만 바꾸는 구조, 차이가 화면 중심 → A를 고정하고 B만 고르는 A/B 화면" },
  { n: "R1-5", t: "Stripe Balance summary report — Stripe Docs", url: "https://docs.stripe.com/reports/balance", kind: "화면 전체 사례 (소프트웨어) · Finance용", right: "문서 링크만 · 확인일 2026-11-13", take: "시작 잔액 → 활동 → 지급 → 끝 잔액을 통장 내역처럼 한 줄로 읽게 함 → 월별 원장과 '잔액' 선을 같은 화면에 둠" },
  { n: "R1-6", t: "Linear Project updates (On track / At risk / Off track) — Linear Docs", url: "https://linear.app/docs/initiative-and-project-updates", kind: "화면 전체 사례 (소프트웨어) · Brief·Run용", right: "문서 링크만 · 확인일 2026-11-13", take: "상태는 사람이 고르고 글로 이유를 남김 → 판단 버튼(검토 계속/조건 수정/보류/Drop) + 메모, 서비스가 대신 판단하지 않음" },
];
type Route = { id: string; group: string; label: string; el: React.ReactNode };
const R: Route[] = [
  { id: "evidence", group: "시각 증거", label: "Reference → Copy → A/B → Final", el: null },
  { id: "d9-a", group: "D9 · 구조 대안", label: "A안 입력 패널 + 결과", el: <FinanceA /> },
  { id: "d9-b", group: "D9 · 구조 대안", label: "B안 시간축 흐름 중심", el: <FinanceB /> },
  { id: "d9-final", group: "D9 · 최종", label: "Finance 정상", el: <FinanceFinal key="ok" /> },
  ...(["stale", "null", "calc"] as FinState[]).map((s) => ({ id: "d9-final-" + s, group: "D9 · 최종", label: "Finance " + { stale: "입력 변경(stale)", null: "필수값 누락", calc: "계산 중", ok: "" }[s], el: <FinanceFinal key={s} initial={s} /> })),
  { id: "d9-direct", group: "D9 · 최종", label: "Direct 가정 진입", el: <DirectFinance key="none" /> },
  ...(["pick", "empty", "error", "mismatch", "done", "cancel"] as LinkState[]).map((s) => ({ id: "d9-direct-" + s, group: "D9 · 최종", label: "Site 연결 · " + { pick: "선택·동의", empty: "0건", error: "오류", mismatch: "snapshot 불일치", done: "연결 후", cancel: "취소 복귀", none: "" }[s], el: <DirectFinance key={s} initial={s} /> })),
  { id: "d14-a", group: "D14 · 구조 대안", label: "A안 표 중심", el: <CompareA /> },
  { id: "d14-b", group: "D14 · 구조 대안", label: "B안 차이 중심", el: <CompareB /> },
  { id: "d14-compare", group: "D14 · 최종", label: "A/B 비교 정상", el: <CompareFinal key="ok" /> },
  ...(["stale", "site"] as CmpState[]).map((s) => ({ id: "d14-compare-" + s, group: "D14 · 최종", label: "A/B 비교 · " + { stale: "B가 옛 결과", site: "다른 Site", ok: "" }[s], el: <CompareFinal key={s} initial={s} /> })),
  { id: "d14-brief", group: "D14 · 최종", label: "Decision Brief 저장 전", el: <Brief key="draft" /> },
  ...(["saved", "fail", "stale"] as BriefState[]).map((s) => ({ id: "d14-brief-" + s, group: "D14 · 최종", label: "Decision Brief · " + { saved: "저장됨", fail: "저장 실패", stale: "저장 차단", draft: "" }[s], el: <Brief key={s} initial={s} /> })),
  { id: "d14-brief-drop", group: "D14 · 최종", label: "Decision Brief · Drop 시 비용", el: <Brief key="drop" initialDec="Drop" /> },
  { id: "d14-run", group: "D14 · 최종", label: "Run 유효성·Undo", el: <RunValidity /> },
];
function Exp1() { // 삼각주: 한 줄기가 갈라짐
  return <svg viewBox="0 0 320 150" width="100%" role="img" aria-label="삼각주 재현 실험"><path d="M10 75 C80 75 110 75 150 75 M150 75 C200 60 240 35 310 25 M150 75 C210 72 250 70 310 68 M150 75 C200 92 245 115 310 128 M200 62 C230 50 260 55 310 48" fill="none" stroke="#9fd0ff" strokeWidth="5" strokeLinecap="round" /><path d="M10 75 L150 75" stroke="#e6ebf5" strokeWidth="11" strokeLinecap="round" /></svg>;
}
function Exp2() { // Minard: 굵기 = 양
  return <svg viewBox="0 0 320 150" width="100%" role="img" aria-label="굵기로 양을 나타내는 띠 재현 실험"><polygon points="10,40 120,46 220,58 310,70 310,80 220,78 120,82 10,96" fill="#7fb0ff" /><polygon points="310,84 220,84 120,90 10,104 10,110 120,97 220,90 310,89" fill="#3a4a70" /><line x1="10" x2="310" y1="130" y2="130" stroke="#5b6b8f" /><text x="10" y="145" className="ax">시간 →</text></svg>;
}
function Exp3() { // 변형: 0선 위=수납, 아래=지급, 선=잔액
  const v = [3, 3, 3, 2, 2, 3, 4, 5, 6, 7, 6, 4, 3], b = [0, 0, 2, 8, 16, 24, 30, 32, 28, 20, 10, 3, 0];
  return <svg viewBox="0 0 320 150" width="100%" role="img" aria-label="현금흐름으로 바꾼 변형">{v.map((x, i) => <g key={i}><rect x={14 + i * 23} y={75 - x * 7} width="17" height={x * 7} className="bar-in" /><rect x={14 + i * 23} y="75" width="17" height="22" className="bar-out" /></g>)}<line x1="10" x2="310" y1="75" y2="75" stroke="#3a4a70" /><polyline points={b.map((y, i) => `${22 + i * 23},${140 - y * 3.6}`).join(" ")} className="bal-line" fill="none" /></svg>;
}
function Evidence() {
  const L = ({ id, children }: { id: string; children: React.ReactNode }) => <a href={"#" + id}>{children}</a>;
  return (
    <div className="ev">
      <h1>시각 증거 <small>Reference → Copy → A/B → Final · D9 · D14 · 유경 · 2026-11-12 · 검토 전</small></h1>
      <div className="banner b-warn"><b>이 페이지의 성격</b><span>React + TypeScript(TSX)로 만든 실행 가능한 시안입니다. GitHub PR·CI는 거치지 않았습니다(팀 결정: GitHub 미사용). 숫자: 최대 차입·누적 이자는 DEV1 가정 시나리오 결과, 월별 막대 모양과 Direct 화면 계산은 시안용 합성입니다. 글꼴은 Pretendard가 설치된 환경에서만 Pretendard로 보입니다.</span></div>
      <h2>R1 — 레퍼런스 (확인일 2026-11-12, 이미지는 복제하지 않고 원문 링크)</h2>
      <table className="tbl"><thead><tr><th>#</th><th>원본</th><th>종류</th><th>이용 상태</th><th>가져온 조형 원리</th></tr></thead>
        <tbody>{REFS.map((r) => <tr key={r.n}><th scope="row">{r.n}</th><td><a href={r.url} target="_blank" rel="noreferrer">{r.t}</a></td><td>{r.kind}</td><td>{r.right}</td><td>{r.take}</td></tr>)}</tbody></table>
      <p className="note">미완: '화면 전체 사례 최소 2개' 중 1개(R1-4)만 확보했습니다. Finance 화면용 전체 화면 사례 1개가 더 필요합니다.</p>
      <h2>R2 — 재현 실험과 변형</h2>
      <div className="three">
        <div className="card"><Exp1 /><p><b>실험 1 · 삼각주(R1-1·2)</b> 굵은 본류가 가는 지류로 갈라지는 모양을 선 굵기만으로 재현.</p></div>
        <div className="card"><Exp2 /><p><b>실험 2 · 굵기 = 양(R1-3)</b> 띠의 두께가 줄어드는 것으로 양의 변화를 재현. 밝은 띠와 어두운 띠 두 겹.</p></div>
        <div className="card"><Exp3 /><p><b>변형 · 현금흐름</b> 밝은 띠 → 0선 위 수납, 어두운 띠 → 0선 아래 지급, 가장 밝은 선 하나 → 빌린 돈 잔액.</p></div>
      </div>
      <h2>R2·R3 — 전체 화면 구조 대안과 비평</h2>
      <table className="tbl"><thead><tr><th>과제</th><th>A안</th><th>B안</th><th>비평</th><th>채택</th></tr></thead><tbody>
        <tr><th scope="row">D9 Finance</th><td><L id="d9-a">입력 패널 + 결과</L><br />화면 중심 = 입력과 숫자 카드</td><td><L id="d9-b">시간축 흐름 중심</L><br />화면 중심 = 36개월 흐름, 가정은 서랍</td><td>A: 가정이 늘 보여 '무슨 조건의 결과인지' 분명하지만 그래프가 좁아 부족 시점이 눈에 늦게 들어옴. B: 첫 시선이 흐름과 부족월에 가지만 가정이 숨어 결과만 보고 오해할 수 있음.</td><td>B의 흐름 중심 + A의 '가정이 늘 보임'을 가정 띠로 결합 → <L id="d9-final">최종</L></td></tr>
        <tr><th scope="row">D14 A/B 비교</th><td><L id="d14-a">표 중심</L><br />5개 시나리오 × 지표</td><td><L id="d14-b">차이 중심</L><br />A 고정, B와의 차이 막대</td><td>A: 전부 보이지만 '그래서 무엇이 달라졌나'를 읽어야 함. B: 차이가 한눈에 들어오나 나머지 시나리오가 안 보임.</td><td>B를 화면 중심에 두고 표는 접었다 펴기 → <L id="d14-compare">최종</L></td></tr>
      </tbody></table>
      <p className="note">Before: <a href="https://claude.ai/artifact/BiVzby6YkivKVLnce8tsyW" target="_blank" rel="noreferrer">클릭 프로토타입 v0.4.2 (정적 HTML, 밝은 테마)</a>. 사용자 관찰(D3) 전이라 성공률은 추정하지 않았습니다.</p>
      <h2>R4 — 최종 시안과 상태 (각 줄이 직접 링크)</h2>
      <div className="two">
        {["D9 · 최종", "D14 · 최종"].map((g) => <div className="card" key={g}><h2>{g}</h2><ul className="cov">{R.filter((r) => r.group === g).map((r) => <li key={r.id}><L id={r.id}>{r.label}</L><code>#{r.id}</code></li>)}</ul></div>)}
      </div>
      <h2>아직 안 된 것</h2>
      <ul className="plain"><li>개발 담당의 수신·수락 기록(DEV7·DEV8·FS3) — 사람이 해야 함</li><li>D13 공통 컴포넌트 실물과의 대조 — D13 팔레트 방향(네이비 다크, 흰색 단색 주요 버튼, 그래디언트 없음)만 따랐음</li><li>키보드·스크린리더 실제 점검, 대비 수치 측정</li><li>P20·D2·P6 원문 재확인 — 이번에는 D9·D14 페이지 기준으로만 작업</li></ul>
    </div>
  );
}
// 사용자 흐름: 출발점(Dashboard) + 6단계 + 보조(Run 유효성): 처음 시안의 클릭 프로토타입과 같은 순서. 화면 사이에 사업지·입력 변경 상태를 공유한다.
const STEPS: { id: string; n: number; phase: string; label: string; ui: string }[] = [
  // n = 0 은 순서대로 밟는 단계가 아닌 화면: Dashboard(출발점·복귀 지점), Run 유효성(계산 기록 확인용 보조 화면).
  { id: "dash", n: 0, phase: "출발점", label: "Dashboard", ui: "UI-01" },
  { id: "atlas", n: 1, phase: "탐색", label: "Atlas", ui: "UI-02" },
  { id: "screen", n: 2, phase: "탐색", label: "Screening", ui: "UI-03" },
  { id: "comp", n: 3, phase: "수지 분석", label: "Composition", ui: "UI-04" },
  { id: "fin", n: 4, phase: "수지 분석", label: "Finance", ui: "UI-05" },
  { id: "ab", n: 5, phase: "의사결정", label: "A/B 비교", ui: "UI-06" },
  { id: "brief", n: 6, phase: "의사결정", label: "Decision Brief", ui: "UI-07" },
  { id: "run", n: 0, phase: "보조", label: "Run 유효성", ui: "UI-08" },
];
const NSTEP = STEPS.filter((x) => x.n > 0).length;
const mark = (x: { id: string; n: number }) => (x.n > 0 ? String(x.n) : x.id === "dash" ? "●" : "✓");
function App() {
  const [h, setH] = useState(location.hash.slice(1) || "home");
  useEffect(() => { const f = () => { setH(location.hash.slice(1) || "home"); window.scrollTo(0, 0); }; addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  const [site, setSite] = useState<SiteKey>("gc");
  const [fin, setFin] = useState<FinGlobal>("ok");
  const [costAdj, setCostAdj] = useState(0);
  const [priceAdj, setPriceAdj] = useState(0);
  const [gallery, setGallery] = useState(false);
  // 이전 위치: 번호가 있는 마지막 단계를 기억한다(같은 탭 새로고침까지 유지). 처음에는 Fixture로 Finance.
  const [lastId, setLastId] = useState(() => { try { return sessionStorage.getItem("peak-last") || "fin"; } catch { return "fin"; } });
  const step = STEPS.find((x) => x.id === h);
  useEffect(() => { if (step && step.n > 0) { setLastId(step.id); try { sessionStorage.setItem("peak-last", step.id); } catch { /* 저장 불가 환경에서는 화면 안에서만 기억 */ } } }, [h]);
  const lastStep = STEPS.find((x) => x.id === lastId) ?? STEPS[4];
  const shared: Shared = { site, setSite, fin, setFin, costAdj, setCostAdj, priceAdj, setPriceAdj, last: { id: lastStep.id, n: mark(lastStep), label: lastStep.label } };
  const cur = R.find((r) => r.id === h);
  const groups = Array.from(new Set(R.map((r) => r.group)));
  const phases = Array.from(new Set(STEPS.map((x) => x.phase)));
  const flowEl = (id: string) => {
    switch (id) {
      case "dash": return <Dashboard />;
      case "atlas": return <Atlas />;
      case "screen": return <Screening />;
      case "comp": return <Composition />;
      case "fin": return <FinanceFinal key={"fin-" + fin} initial={fin} onState={(s) => { if (s === "ok" || s === "stale" || s === "null") setFin(s); }} />;
      case "ab": return <CompareFinal key={"ab-" + fin} initial={fin === "ok" ? "ok" : "stale"} />;
      case "brief": return <Brief key={"br-" + fin} initial={fin === "ok" ? "draft" : "stale"} />;
      default: return <RunValidity />;
    }
  };
  const i = step ? STEPS.indexOf(step) : -1;
  if (h === "home" || h.startsWith("home-")) return <FlowCtx.Provider value={shared}><Home /></FlowCtx.Provider>;
  return (
    <FlowCtx.Provider value={shared}>
      <div className="app">
        <nav aria-label="화면 목록"><div className="brand"><b>peak</b><span>정비사업 개발·금융 의사결정</span></div>
          <a href="#home" className="stepa"><i>⌂</i>홈 (소개)</a>
          {phases.map((p) => <div key={p}><div className="grp">{p}</div>{STEPS.filter((x) => x.phase === p).map((x) => <a key={x.id} href={"#" + x.id} className={"stepa" + (x.id === h ? " on" : "")} aria-current={x.id === h ? "page" : undefined}><i>{mark(x)}</i>{x.label}{["fin", "ab", "brief"].includes(x.id) && fin !== "ok" && <em title="다시 계산 필요">!</em>}</a>)}
            {p === "수지 분석" && <a href="#d9-direct" className={"stepa sub" + (h.startsWith("d9-direct") ? " on" : "")} aria-current={h.startsWith("d9-direct") ? "page" : undefined}><i>↳</i>사업지 없이 계산 (Direct)</a>}</div>)}
          <div className="grp">검토용</div>
          <a href="#evidence" className={h === "evidence" ? "on" : ""}>시각 증거 보드</a>
          <button className="navtoggle" aria-expanded={gallery} onClick={() => setGallery(!gallery)}>{gallery ? "▾" : "▸"} 상태별 화면 모음 ({R.length - 1})</button>
          {gallery && groups.filter((g) => g !== "시각 증거").map((g) => <div key={g}><div className="grp">{g}</div>{R.filter((r) => r.group === g).map((r) => <a key={r.id} href={"#" + r.id} className={r.id === h ? "on" : ""} aria-current={r.id === h ? "page" : undefined}>{r.label}</a>)}</div>)}
          <div className="foot">TSX 시안 v0.4.4 · 검토 전<br />데스크톱 1440px 기준<br />숫자·사업지는 시안용 Fixture</div></nav>
        <main>
          {step && <div className="stepbar"><span>{step.n > 0 ? `STEP ${step.n} / ${NSTEP} · ${step.phase}` : step.phase} · {step.ui}</span><span>사업지 <b>{SITES[site].name}</b> · {SITES[site].mode}{fin !== "ok" && <b className="warnc"> · 다시 계산 필요</b>}</span>
            <span className="sp" />{i > 0 && <button className="btn" onClick={() => go(STEPS[i - 1].id)}>← 이전</button>}</div>}
          {step ? flowEl(step.id) : h === "evidence" ? <Evidence /> : cur ? cur.el : <Dashboard />}
        </main>
      </div>
    </FlowCtx.Provider>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
