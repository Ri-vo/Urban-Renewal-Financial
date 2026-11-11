import {useState} from 'react';
import {createRoot} from 'react-dom/client';
import {ClaimCard, EvidenceDialog, ReviewControls, StatusBadge} from './components';
import {claimExamples, type Claim} from './model';
import './tokens.css';

const counter:Claim={...claimExamples[0],availability:'successful_empty',reason:'원천 응답 성공 · 조건에 맞는 후보 0건',nextAction:'검색 조건 조정'};
const failure:Claim={...claimExamples[0],availability:'source_error',verification:'unknown',reason:'원천 호출 실패 · 결과 수를 확인할 수 없음',nextAction:'연결 복구 후 재조회'};
const absent:Claim={...claimExamples[5],quantity:{kind:'unknown',reason:'필수 비용이 입력되지 않음'},availability:'not_calculable',reason:'비용 결측은 0원이 아닙니다',nextAction:'필수 비용 입력'};
const screens=[
  ['Atlas',claimExamples[0]],['Inspector',claimExamples[1]],['Screening',claimExamples[4]],
  ['Finance',claimExamples[5]],['Comparison',claimExamples[6]],['Brief',claimExamples[2]]
] as const;

function App(){const [variant,setVariant]=useState<'a'|'b'>('a');const [palette,setPalette]=useState<'slate'|'paper'>('slate');
return <div className={`d13-app d13-variant-${variant} d13-theme-${palette}`}>
  <a href="#main" className="d13-skip">본문으로 건너뛰기</a>
  <header className="d13-top"><div className="d13-brand"><span className="d13-brand__mark">D13</span><span>Evidence & Claim <em>상태 언어 미리보기</em></span></div><div className="d13-top__right">합성 Fixture · 디자인 검토용 · 법적 판정 아님</div></header>
  <main id="main" className="d13-page"><div className="d13-intro"><div><span className="d13-kicker">COMMON COMPONENT SYSTEM / 1440 DESKTOP</span><h1>근거가 허용하는 판단만 표시합니다</h1><p>각 주장은 독립적으로 읽습니다. 목록 등재가 공식 식별·법적 적용·재무 적격성을 승인하지 않습니다.</p></div><div className="d13-selectors" aria-label="시안 선택"><div><span>구조</span><button aria-pressed={variant==='a'} onClick={()=>setVariant('a')}>A · 분류 카드</button><button aria-pressed={variant==='b'} onClick={()=>setVariant('b')}>B · 검토 장부</button></div><div><span>색 조합</span><button aria-pressed={palette==='slate'} onClick={()=>setPalette('slate')}>Slate</button><button aria-pressed={palette==='paper'} onClick={()=>setPalette('paper')}>Paper</button></div></div></div>
    <section className="d13-summary" aria-label="최우선 판단"><div className="d13-summary__label">현재 판단의 경계</div><h2>시나리오 계산 보류 · 법적 적용성 미판정</h2><p>필수 비용을 보완하고 다시 계산하세요. 이전 판본의 수치·Delta를 현재 결과로 재표시하지 않습니다.</p><div className="d13-status-strip"><StatusBadge label="미산정"/><StatusBadge label="이전 판본"/><StatusBadge label="법적 Rule OFF"/></div></section>
    <div className="d13-workspace"><section className="d13-main" aria-labelledby="claims-heading"><div className="d13-section-head"><div><span className="d13-kicker">01 / CLAIM REGISTER</span><h2 id="claims-heading">독립된 일곱 가지 주장</h2></div><span>각 행의 근거는 펼쳐서 확인</span></div><div className="d13-grid">{claimExamples.map(claim=><ClaimCard key={claim.axis} claim={claim} compact={variant==='b'}/>)}</div></section>
      <aside className="d13-side" aria-label="검토 경로"><div className="d13-side__sticky"><span className="d13-kicker">02 / REVIEW PATH</span><h2>다음 확인</h2><p>현재 화면의 미확인 근거와 입력 결측을 해소한 뒤 판단하세요.</p><ol><li>공식 사업지 ID 및 행정 판본 대조</li><li>경계 자료 이용권 확인</li><li>필수 비용 입력 후 재계산</li></ol><EvidenceDialog claim={claimExamples[4]}>법적 적용 근거 상세</EvidenceDialog><ReviewControls/></div></aside></div>
    <section className="d13-exceptions" aria-labelledby="ex-heading"><div className="d13-section-head"><div><span className="d13-kicker">03 / COUNTEREXAMPLES</span><h2 id="ex-heading">혼동하기 쉬운 세 가지 상태</h2></div></div><div className="d13-exception-grid"><ClaimCard claim={counter} compact/><ClaimCard claim={failure} compact/><ClaimCard claim={absent} compact/></div></section>
    <section className="d13-screens" aria-label="화면 적용 예시"><span className="d13-kicker">04 / SCREEN MAPPING</span><h2>화면별 우선 상태</h2><div>{screens.map(([name,claim])=><p key={name}><strong>{name}</strong><StatusBadge label={claim.axis==='legal'?'법적 Rule OFF':claim.axis==='scenario'?'이전 판본':claim.axis==='spatial'?'이용권 미확인':claim.axis==='identity'?'미확인':'범위 제한'}/><span>{claim.nextAction}</span></p>)}</div></section>
  </main>
</div>}

createRoot(document.getElementById('root')!).render(<App/>);
