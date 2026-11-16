import React, { useState } from "react";
import { SCN, ScnKey, siteFlow, MONTHS, REVENUE, fmt, Direct, DIRECT0, directCalc, SALE_RATIO, TERM } from "./data";
import { Tag, Btn, Seg, Kpi, Banner, FlowChart, Legend, Ledger, go, Handoff, ReviewBar, StatusNow, TagKind } from "./ui";

export type FinState = "ok" | "stale" | "null" | "calc";
const STATE_OPTS: [FinState, string][] = [["ok", "계산 완료"], ["stale", "입력을 바꾼 뒤"], ["null", "필수 입력이 비었을 때"], ["calc", "계산하는 중"]];
const FIN_NOW: Record<FinState, [TagKind, string]> = { ok: ["ok", "계산 완료"], stale: ["stale", "다시 계산 필요"], null: ["err", "계산 불가 · 필수 입력 없음"], calc: ["na", "계산하는 중"] };

function SiteContext() {
  return (
    <div className="ctx" aria-label="사업지와 근거 버전">
      <span>Site <b>고척제4구역</b> · seoul:OA-22856:1081</span>
      <span>원천 <b>서울시 도시정비사업 통계</b> · 기준일 2026-06-30 <Tag k="obs">Observed</Tag></span>
      <span>Plan v3 · 계산 모델 dev1-monthly-1.0</span>
    </div>
  );
}
function Assumptions({ scn, setScn, compact }: { scn: ScnKey; setScn: (k: ScnKey) => void; compact?: boolean }) {
  const s = SCN[scn];
  const rows: [string, string, React.ReactNode][] = [
    ["직접공사비", `${fmt(s.cost, 2)} 억원`, <Tag k="obs">시공사 공시</Tag>],
    ["PF 연이율", `${fmt(s.rate, 1)} %`, <Tag k="asm" />],
    ["PF 한도", "2,200 억원", <Tag k="obs">모집공고</Tag>],
    ["분양대금 수납 지연", `${s.delay} 개월`, <Tag k="asm" />],
    ["금융 수수료", "미포함 (0으로 채우지 않음)", <Tag k="unk" />],
  ];
  return (
    <div className={compact ? "asm strip" : "asm"}>
      <label className="fld"><span>시나리오</span>
        <select value={scn} onChange={(e) => setScn(e.target.value as ScnKey)} aria-label="시나리오 선택">
          {Object.values(SCN).map((x) => <option key={x.key} value={x.key}>{x.name}</option>)}
        </select>
      </label>
      {rows.map(([l, v, t]) => <div className="fld" key={l}><span>{l} {t}</span><output>{v}</output></div>)}
    </div>
  );
}
function StateGate({ st, children, set }: { st: FinState; children: React.ReactNode; set?: (s: FinState) => void }) {
  const recalc = () => { if (!set) return; set("calc"); setTimeout(() => set("ok"), 700); };
  if (st === "null") return (
    <div className="gate">
      <Banner kind="bad" title="계산 불가 · 필수 가정이 비어 있습니다">PF 연이율이 입력되지 않았습니다. 0으로 채워 계산하지 않습니다.</Banner>
      <div className="empty">결과 없음 — 입력을 채우면 계산합니다. 이전 결과는 표시하지 않습니다.<div className="row end" style={{ justifyContent: "center" }}><Btn primary onClick={recalc}>PF 연이율 5.0%(가정) 입력하고 계산</Btn><Btn onClick={() => go("comp")}>← Composition에서 입력 확인</Btn></div></div>
    </div>
  );
  if (st === "calc") return <div className="gate"><Banner kind="info" title="계산 중">월별 원장을 다시 만들고 있습니다. 이전 수치는 숨깁니다.</Banner><div className="empty skeleton" aria-busy="true">계산 중…</div></div>;
  return <>{st === "stale" && <Banner kind="warn" title="입력이 바뀌었습니다 · 아래 수치는 이전 가정의 결과입니다">공사비가 3,175.69 → 3,493.26억원으로 변경됨. 재계산 전까지 A/B 비교와 Brief 저장을 막습니다. <Btn primary onClick={recalc}>재계산</Btn><Btn onClick={() => set?.("ok")}>되돌리기</Btn></Banner>}{children}</>;
}
function Judgement({ scn }: { scn: ScnKey }) {
  const s = SCN[scn], f = siteFlow(s);
  return (
    <div className="ribbon" aria-label="핵심 판단">
      <Kpi label="가장 많이 빌리는 금액" value={fmt(s.max)} unit="억원" tag="der" sub={`기준 가정 105.6억 대비 ${s.key === "base" ? "동일" : "+" + fmt(s.max - 105.595) + "억"}`} tone={s.max > 300 ? "bad" : undefined} />
      <Kpi label="처음 돈이 모자라는 달" value={MONTHS[f.first]} sub="월별 모양은 시안용 예시" tone="warn" />
      <Kpi label="누적 이자" value={fmt(s.interest, 3)} unit="억원" tag="der" sub="월초 잔액 × 연이율 ÷ 12" />
      <Kpi label="수입 − 직접공사비 차액" value={fmt(REVENUE - s.cost)} unit="억원" tag="der" sub="사업이익 아님 · 토지비·세금 등 제외" />
      <Kpi label="한도 초과 미충당" value="0" unit="억원" sub="PF 한도 2,200억 이내" />
    </div>
  );
}
const NOTE = "차입금은 사업 수입이 아닙니다. 차액이 흑자여도 중간에 돈이 모자랄 수 있습니다. 최대 차입·이자는 DEV1 가정 시나리오 결과, 월별 막대 모양은 시안용 예시입니다.";

// 구조 A: 왼쪽 입력 패널 + 오른쪽 결과 (작업대형)
export function FinanceA() {
  const [scn, setScn] = useState<ScnKey>("delay");
  const s = SCN[scn], f = siteFlow(s);
  return (
    <div>
      <h1>구조 A — 입력 패널 + 결과 <small>Site-bound Finance</small></h1>
      <SiteContext />
      <div className="split">
        <aside className="card"><h2>금융 가정</h2><Assumptions scn={scn} setScn={setScn} /><Btn primary>재계산</Btn></aside>
        <section>
          <Judgement scn={scn} />
          <div className="card"><h2>월별 현금흐름</h2><Legend /><FlowChart flow={f} labels={MONTHS} h={260} /><p className="note">{NOTE}</p></div>
        </section>
      </div>
    </div>
  );
}
// 구조 B: 시간축 흐름이 화면 중심 (강 흐름형). 가정은 접히는 서랍.
export function FinanceB() {
  const [scn, setScn] = useState<ScnKey>("delay");
  const [open, setOpen] = useState(false);
  const s = SCN[scn], f = siteFlow(s);
  return (
    <div>
      <h1>구조 B — 시간축 흐름 중심 <small>Site-bound Finance</small></h1>
      <SiteContext />
      <Judgement scn={scn} />
      <div className="card stage">
        <div className="row"><h2>36개월의 돈 흐름</h2><Btn onClick={() => setOpen(!open)}>{open ? "가정 닫기" : "가정 열기"}</Btn></div>
        <Legend /><FlowChart flow={f} labels={MONTHS} h={380} />
        <p className="note">{NOTE}</p>
        {open && <div className="drawer"><h2>금융 가정</h2><Assumptions scn={scn} setScn={setScn} /></div>}
      </div>
    </div>
  );
}
// 최종: B의 흐름 중심 + A의 "가정이 항상 보임"을 가정 띠로 결합
export function FinanceFinal({ initial = "ok" as FinState, onState }: { initial?: FinState; onState?: (s: FinState) => void }) {
  const [scn, setScn] = useState<ScnKey>("delay");
  const [st, setSt0] = useState<FinState>(initial);
  const setSt = (v: FinState) => { setSt0(v); onState?.(v); };
  const s = SCN[scn], f = siteFlow(s);
  return (
    <div>
      <ReviewBar value={st} options={STATE_OPTS} onChange={setSt} />
      <div className="row"><h1>Finance · 월별 원장 <small>UI-05 Site-bound · 최종 시안</small></h1><StatusNow kind={FIN_NOW[st][0]}>{FIN_NOW[st][1]}</StatusNow></div>
      <SiteContext />
      <Banner kind="info" title="scenario_only · 가정 기반 계산">실제 사업 수익·대출 승인 판단이 아닙니다. 법규 Rule OFF.</Banner>
      <div className="card"><h2>이 계산에 쓴 가정</h2><Assumptions scn={scn} setScn={setScn} compact /></div>
      <StateGate st={st} set={setSt}>
        <Judgement scn={scn} />
        <div className="card stage"><h2>36개월의 돈 흐름</h2><Legend /><FlowChart flow={f} labels={MONTHS} h={340} dim={st === "stale"} /><p className="note">{NOTE}</p></div>
        <div className="two">
          <div className="card"><Ledger flow={f} labels={MONTHS} /></div>
          <div className="card"><h2>지원 범위</h2>
            <ul className="cov">
              <li>사업 수입 · 원가 · 순사업 현금흐름 <Tag k="der">산출</Tag></li>
              <li>PF 인출 · 이자 · 상환 · 현금 보존 검산 <Tag k="der">산출</Tag></li>
              <li>IRR · DSCR · PF 승인 가능성 <Tag k="na" /></li>
              <li>보증 · 분양률 · 세금 <Tag k="unk" /></li>
            </ul>
          </div>
        </div>
      </StateGate>
      <Handoff to="ab" toLabel="A/B 비교" disabled={st !== "ok"} why={st === "stale" ? "입력이 바뀌어 옛 결과입니다 — 재계산해야 넘길 수 있습니다" : st === "calc" ? "계산 중입니다" : "계산 결과가 없어 넘길 수 없습니다"} carry={[["시나리오", s.name], ["최대 차입", `${fmt(s.max)}억`], ["누적 이자", `${fmt(s.interest, 3)}억`], ["가장 많이 빌리는 달", s.peak]]} />
    </div>
  );
}

// P20 Direct Assumed Finance: 지도를 거치지 않는 4변수 진입
export type LinkState = "none" | "pick" | "empty" | "error" | "mismatch" | "done" | "cancel";
const LINK_OPTS: [LinkState, string][] = [["none", "연결 전"], ["pick", "사업지 고르는 중"], ["empty", "연결할 사업지가 없을 때"], ["error", "조회에 실패했을 때"], ["mismatch", "자료 시점이 다를 때"], ["done", "연결 완료"], ["cancel", "취소하고 돌아왔을 때"]];
function Num({ label, unit, value, step, onChange }: { label: string; unit: string; value: number; step: number; onChange: (v: number) => void }) {
  return (
    <label className="fld edit"><span>{label} <Tag k="asm">편집 가능</Tag></span>
      <span className="num"><input type="number" value={value} step={step} min={0} onChange={(e) => onChange(Number(e.target.value))} aria-label={`${label} (${unit})`} /><em>{unit}</em></span>
    </label>
  );
}
// 모달 안에 포커스를 가둔다: 열리면 대화상자로 포커스, Tab은 안에서만 순환.
const trap = (el: HTMLDivElement | null) => { if (el && !el.contains(document.activeElement)) el.focus(); };
const trapKey = (e: React.KeyboardEvent<HTMLDivElement>) => {
  if (e.key !== "Tab") return;
  const f = Array.from(e.currentTarget.querySelectorAll<HTMLElement>("button:not(:disabled),input,select,textarea,a[href]"));
  if (!f.length) return;
  const first = f[0], last = f[f.length - 1], a = document.activeElement;
  if (e.shiftKey && (a === first || a === e.currentTarget)) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && a === last) { e.preventDefault(); first.focus(); }
};
export function DirectFinance({ initial = "none" as LinkState }) {
  const [hist, setHist] = useState<Direct[]>([DIRECT0]);
  const [link, setLink] = useState<LinkState>(initial);
  const [agree, setAgree] = useState(false);
  const d = hist[hist.length - 1], out = directCalc(d);
  const set = (p: Partial<Direct>) => setHist([...hist, { ...d, ...p }]);
  const labels = Array.from({ length: TERM + 1 }, (_, i) => `${i + 1}개월`);
  const linked = link === "done";
  return (
    <div>
      <ReviewBar value={link} options={LINK_OPTS} onChange={(v) => { setLink(v); setAgree(false); }} />
      <div className="row"><h1>가정으로 바로 계산 <small>P20 Direct Assumed Finance · 최종 시안</small></h1></div>
      {!linked && <Banner kind="warn" title="공식 Site에 연결되지 않은 가정 모델입니다">아래 숫자는 모두 사용자가 넣은 가정과 합성 계산입니다. 실제 사업지의 확인된 값이 아니며, 지도·후보 목록을 거치지 않았습니다.</Banner>}
      {link === "cancel" && <Banner kind="info" title="연결을 취소했습니다">가정과 결과는 그대로입니다. 바뀐 것은 없습니다.</Banner>}
      {linked && <Banner kind="warn" title="고척제4구역에 연결됨 · 새 계산이 필요합니다">가정 4개만 옮겼습니다. 연결 전 결과는 다시 쓰지 않으며 아래에 표시하지 않습니다. 원본 가정 검토는 따로 보존됩니다.</Banner>}
      <div className="split">
        <aside className="card">
          <h2>바꿀 수 있는 가정 4개</h2>
          <Num label="분양가" unit="만원/㎡" value={d.price} step={10} onChange={(v) => set({ price: v })} />
          <Num label="공사비 단가" unit="만원/㎡" value={d.unitCost} step={10} onChange={(v) => set({ unitCost: v })} />
          <Num label="금리" unit="%" value={d.rate} step={0.5} onChange={(v) => set({ rate: v })} />
          <Num label="건축면적" unit="㎡" value={d.area} step={1000} onChange={(v) => set({ area: v })} />
          <div className="row"><Btn onClick={() => setHist(hist.slice(0, -1))} disabled={hist.length < 2}>되돌리기 ({hist.length - 1})</Btn><Btn onClick={() => setHist([DIRECT0])} disabled={hist.length < 2}>처음 값으로</Btn></div>
          <h2 className="mt">읽기 전용 (모델 고정값)</h2>
          <ul className="ro">
            <li><span>사업 기간</span><b>{TERM}개월</b></li>
            <li><span>분양 면적 비율</span><b>{SALE_RATIO * 100}%</b></li>
            <li><span>수납 일정</span><b>계약 10%(4–9개월) · 중도 60%(10–31개월) · 잔금 30%(32–37개월)</b></li>
            <li><span>자금 조달</span><b>부족분 전액 차입</b></li>
            <li><span>회계 범위</span><b>분양 수입 · 직접공사비 · 이자만</b></li>
          </ul>
        </aside>
        <section>
          {linked ? (
            <div className="card"><div className="empty">연결 후 결과 없음 — 「새로 계산」을 눌러야 숫자가 나옵니다.</div><div className="row end"><Btn primary>새로 계산 (새 Run)</Btn></div></div>
          ) : !out.ok ? (
            <div className="gate"><Banner kind="bad" title="계산 불가 · 0 또는 빈 값이 있습니다">분양가·공사비 단가·건축면적은 0보다 커야 합니다. 0으로 계산하지 않습니다.</Banner><div className="empty">결과 없음</div></div>
          ) : (
            <>
              <div className="ribbon">
                <Kpi label="가장 많이 빌리는 금액" value={fmt(out.max)} unit="억원" tag="asm" tone={out.max > 1000 ? "bad" : undefined} sub="합성 계산" />
                <Kpi label="처음 돈이 모자라는 달" value={out.firstLabel ?? "없음"} tone="warn" sub="수납보다 지급이 먼저" />
                <Kpi label="누적 이자" value={fmt(out.interest)} unit="억원" tag="asm" />
                <Kpi label="수입 − 공사비 차액" value={fmt(out.revenue - out.cost)} unit="억원" tag="asm" sub={`수입 ${fmt(out.revenue)} − 공사비 ${fmt(out.cost)}`} />
              </div>
              <div className="card stage"><h2>{TERM}개월의 돈 흐름</h2><Legend /><FlowChart flow={out.flow} labels={labels} h={300} firstText={`최초 부족 ${out.firstLabel}`} />
                <p className="note">시안용 합성 계산입니다(DEV7 엔진 아님). 모델이 다루지 않는 것: 토지비, 조합원 분양, 세금, 보증, IRR·DSCR.</p></div>
              <div className="row end"><Btn>A/B 비교에 담기</Btn><Btn>Decision Brief로</Btn><Btn primary onClick={() => setLink("pick")}>실제 Site에 연결…</Btn></div>
            </>
          )}
        </section>
      </div>
      {(link === "pick" || link === "empty" || link === "error" || link === "mismatch") && (
        <div className="scrim"><div className="dialog" role="dialog" aria-modal="true" aria-labelledby="lk" tabIndex={-1} ref={trap} onKeyDown={trapKey}>
          <h2 id="lk">실제 Site에 연결</h2>
          {link === "pick" && <>
            <p>가정 4개를 선택한 Site의 새 검토로 옮깁니다. 지금 보고 있는 가정 검토는 지워지지 않습니다.</p>
            <table className="tbl"><thead><tr><th>Site</th><th>원천</th><th>snapshot</th><th>자료 준비도</th></tr></thead>
              <tbody><tr className="sel"><th scope="row">고척제4구역</th><td>서울시 OA-22856</td><td>2026-06-30</td><td>5 / 7</td></tr></tbody></table>
            <label className="chk"><input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} /> 가정 4개를 옮기고, 연결 전 결과 숫자는 새 검토에서 다시 쓰지 않는 것에 동의합니다.</label>
            <div className="row end"><Btn onClick={() => setLink("cancel")}>취소</Btn><Btn primary disabled={!agree} onClick={() => setLink("done")}>연결하고 새 검토 만들기</Btn></div>
          </>}
          {link === "empty" && <><Banner kind="info" title="연결할 수 있는 Site가 없습니다 (0건)">재무 자료가 준비된 사업지가 없습니다. 가정 검토는 그대로 계속할 수 있습니다.</Banner><div className="row end"><Btn primary onClick={() => setLink("cancel")}>가정 검토로 돌아가기</Btn></div></>}
          {link === "error" && <><Banner kind="bad" title="Site 목록을 불러오지 못했습니다">연결은 시작되지 않았고 가정과 결과는 그대로입니다.</Banner><div className="row end"><Btn onClick={() => setLink("cancel")}>돌아가기</Btn><Btn primary onClick={() => setLink("pick")}>다시 시도</Btn></div></>}
          {link === "mismatch" && <><Banner kind="bad" title="Site 자료가 방금 바뀌었습니다 (snapshot 불일치)">선택할 때 본 기준일 2026-06-30과 지금 기준일이 다릅니다. 연결하지 않았습니다. 새 기준일을 확인한 뒤 다시 선택하세요.</Banner><div className="row end"><Btn onClick={() => setLink("cancel")}>돌아가기</Btn><Btn primary onClick={() => setLink("pick")}>새 기준일로 다시 보기</Btn></div></>}
        </div></div>
      )}
    </div>
  );
}
