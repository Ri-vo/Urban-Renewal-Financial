import React from "react";
import { Flow, fmt } from "./data";

// 화면 이동: 해시만 바꾼다(App이 hashchange를 듣는다).
export const go = (id: string) => { location.hash = id; };
export type TagKind = "obs" | "der" | "asm" | "unk" | "stale" | "na" | "ok" | "err";
const TAG: Record<TagKind, string> = { obs: "Observed 원문 확인", der: "Derived 계산", asm: "Assumed 가정", unk: "Unknown 미확인", stale: "Stale 재계산 필요", na: "Unsupported 미지원", ok: "Current 최신", err: "Not calculable 계산 불가" };
export function Tag({ k, children }: { k: TagKind; children?: React.ReactNode }) {
  return <span className={"tag t-" + k}>{children ?? TAG[k]}</span>;
}
export function Btn({ primary, children, onClick, disabled, ariaLabel }: { primary?: boolean; children: React.ReactNode; onClick?: () => void; disabled?: boolean; ariaLabel?: string }) {
  return <button className={primary ? "btn primary" : "btn"} onClick={onClick} disabled={disabled} aria-label={ariaLabel}>{children}</button>;
}
export function Seg<T extends string>({ value, options, onChange, label }: { value: T; options: [T, string][]; onChange: (v: T) => void; label: string }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map(([v, l]) => <button key={v} aria-pressed={v === value} className={v === value ? "on" : ""} onClick={() => onChange(v)}>{l}</button>)}
    </div>
  );
}
export function Kpi({ label, value, unit, sub, tag, tone }: { label: string; value: string; unit?: string; sub?: string; tag?: TagKind; tone?: "warn" | "bad" }) {
  return (
    <div className={"kpi" + (tone ? " " + tone : "")}>
      <div className="kpi-h"><span>{label}</span>{tag && <Tag k={tag} />}</div>
      <div className="kpi-v">{value}{unit && <small>{unit}</small>}</div>
      {sub && <div className="kpi-s">{sub}</div>}
    </div>
  );
}
export function Banner({ kind, title, children }: { kind: "info" | "warn" | "bad"; title: string; children?: React.ReactNode }) {
  return <div className={"banner b-" + kind} role={kind === "bad" ? "alert" : "status"}><b>{title}</b>{children && <span>{children}</span>}</div>;
}

// 흐름 차트: 0선 위 = 들어온 돈(수납), 아래 = 나간 돈(지급). 선 = 차입 잔액(우축).
export function FlowChart({ flow, labels, h = 300, compare, dim, firstText }: { flow: Flow; labels: string[]; h?: number; compare?: Flow; dim?: boolean; firstText?: string }) {
  const W = 1000, P = 56, R = 56, top = 28, bot = h - 30, zero = top + (bot - top) * 0.5, n = flow.bal.length, bw = (W - P - R) / n;
  const mb = Math.max(1, ...flow.rec, ...flow.pay), sb = (zero - top) / (Math.ceil(mb / 50) * 50);
  const ml = Math.max(50, Math.ceil(Math.max(...flow.bal, ...(compare ? compare.bal : [0])) / 100) * 100), sl = (bot - top) / ml;
  const line = (f: Flow) => f.bal.map((v, i) => `${P + i * bw + bw / 2},${bot - v * sl}`).join(" ");
  const ticks = Array.from({ length: Math.ceil(n / 12) }, (_, i) => i * 12);
  return (
    <svg viewBox={`0 0 ${W} ${h}`} width="100%" role="img" aria-label="월별 수납·지급과 차입 잔액 그래프" style={{ opacity: dim ? 0.35 : 1 }}>
      <line x1={P} x2={W - R} y1={zero} y2={zero} stroke="#3a4a70" />
      <text x={P - 8} y={top + 4} textAnchor="end" className="ax">+{Math.ceil(mb / 50) * 50}</text>
      <text x={P - 8} y={zero + 4} textAnchor="end" className="ax">0</text>
      <text x={P - 8} y={bot} textAnchor="end" className="ax">-{Math.ceil(mb / 50) * 50}</text>
      <text x={P} y={14} className="ax">수납(위)·지급(아래) 억원/월</text>
      <text x={W - R} y={14} textAnchor="end" className="ax line-c">차입 잔액 억원 (우축 0–{ml})</text>
      <text x={W - R + 6} y={top + 4} className="ax line-c">{ml}</text>
      <text x={W - R + 6} y={bot} className="ax line-c">0</text>
      {flow.rec.map((v, i) => <rect key={"r" + i} x={P + i * bw + 2} y={zero - v * sb} width={bw - 4} height={v * sb} className="bar-in" />)}
      {flow.pay.map((v, i) => <rect key={"p" + i} x={P + i * bw + 2} y={zero} width={bw - 4} height={v * sb} className="bar-out" />)}
      {compare && <polyline points={line(compare)} fill="none" className="cmp-line" />}
      <polyline points={line(flow)} fill="none" className="bal-line" />
      {flow.first >= 0 && (
        <g>
          <line x1={P + flow.first * bw} x2={P + flow.first * bw} y1={top} y2={bot} className="first" />
          <text x={P + flow.first * bw + 6} y={top + 12} className="first-t">{firstText ?? `최초 부족월 ${labels[flow.first]}`}</text>
        </g>
      )}
      {ticks.map((i) => <text key={i} x={P + i * bw} y={h - 8} className="ax">{labels[i]}</text>)}
    </svg>
  );
}
export function Legend() {
  return (
    <div className="legend" aria-hidden="true">
      <span><i className="sw in" />들어온 돈 (분양대금 수납)</span>
      <span><i className="sw out" />나간 돈 (공사비 + 이자)</span>
      <span><i className="sw ln" />빌린 돈 잔액 (차입, 우축)</span>
      <span><i className="sw fs" />최초 부족월</span>
    </div>
  );
}
export function Ledger({ flow, labels, rows = 6 }: { flow: Flow; labels: string[]; rows?: number }) {
  const idx = flow.bal.map((v, i) => [v, i] as const).sort((a, b) => b[0] - a[0]).slice(0, rows).map((x) => x[1]).sort((a, b) => a - b);
  return (
    <table className="tbl">
      <caption>월별 원장 — 차입 잔액이 큰 달 {rows}개 (억원)</caption>
      <thead><tr><th scope="col">월</th><th scope="col">수납</th><th scope="col">지급</th><th scope="col">차입 잔액</th></tr></thead>
      <tbody>{idx.map((i) => <tr key={i}><th scope="row">{labels[i]}</th><td>{fmt(flow.rec[i])}</td><td>{fmt(flow.pay[i])}</td><td>{fmt(flow.bal[i])}</td></tr>)}</tbody>
    </table>
  );
}

// 다음 단계로 넘기기: 이 버튼을 누르면 어떤 값이 다음 화면으로 넘어가는지 버튼 옆에 적는다.
// 화면만 옮기는 "이전" 버튼과 구분되는, 화면마다 하나뿐인 주요 버튼이다. 조건이 안 되면 눌리지 않고 이유를 보여 준다.
export function Handoff({ to, toLabel, carry, disabled, why, extra }: { to: string; toLabel: string; carry: [string, string][]; disabled?: boolean; why?: string; extra?: React.ReactNode }) {
  return (
    <div className={"handoff" + (disabled ? " off" : "")} role="region" aria-label="다음 단계로 넘길 값">
      <div className="handoff-l"><span className="handoff-t">다음 단계로 넘길 값</span>
        {disabled ? <span className="handoff-why">{why}</span> : <dl>{carry.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}</div>
      <div className="handoff-r">{extra}<button className="btn primary" disabled={disabled} onClick={() => go(to)} aria-label={`이 값을 ${toLabel} 단계로 넘기고 이동`}>이 값으로 {toLabel} →</button></div>
    </div>
  );
}

// 검토용 스위치: 제품 버튼이 아니다. 서버가 없는 시안에서 "이 상황이 됐다고 치고" 화면을 바꿔 보는 도구라
// 제품 화면과 떨어진 점선 띠에 두고, 제품 화면 안에는 현재 상태를 읽기 전용 표시로만 보여 준다.
export function ReviewBar<T extends string>({ value, options, onChange }: { value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <div className="review" role="group" aria-label="검토용 상황 바꿔 보기">
      <span className="review-t">검토용 · 상황 바꿔 보기</span>
      <Seg label="상황" value={value} options={options} onChange={onChange} />
      <span className="review-n">실제 앱에는 없는 스위치입니다. 앱에서는 아래 '현재 상태'가 저절로 바뀝니다.</span>
    </div>
  );
}
export function StatusNow({ kind, children }: { kind: TagKind; children: React.ReactNode }) {
  return <span className="statusnow" role="status"><em>현재 상태</em><Tag k={kind}>{children}</Tag></span>;
}
