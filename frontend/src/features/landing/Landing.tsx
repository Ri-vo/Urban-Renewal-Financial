import { HeroIllustration } from './HeroIllustration';
import { content } from './content';
import { PeakLogo } from '../../shared/design/PeakLogo';
import { StatusBadge } from '../../shared/ui/StatusBadge';

const art = (name: string) => `/design/peak-v03/${name}.svg`;
const perspectives = [
  ['economics', '사업수지', '아파트를 비싸게 팔면 무조건 이익이 남을까?', '분양수입·공사비·금융비를 항목별로 나눠 봅니다'],
  ['ownership', '권리구조', '이익은 누가 얼마나 가져가는가?', '비례율·분담금은 원문 확인값만 읽기 전용으로 보여줍니다'],
  ['liquidity', '유동성', '이익이 나더라도 당장 쓸 돈이 부족하면 어떻게 될까?', '월별 잔액·최대 차입·Deficit Peak를 확인합니다'],
];

export function Landing() {
  return <div className="peak-landing" data-workspace-page>
    <header className="peak-landing-nav">
      <div className="peak-landing-nav-inner">
        <a className="peak-wordmark" href="#/" aria-label="peak 홈"><PeakLogo /></a>
        <nav aria-label="제품 소개">
          <a href="#flow">이용 흐름</a>
          <a href="#principles">근거 원칙</a>
          <a href="#faq">자주 묻는 질문</a>
          <a className="peak-button" href="#/home">업무 홈</a>
        </nav>
      </div>
    </header>
    <main id="landing-main" tabIndex={-1}>
      <section className="peak-landing-hero">
        <div className="peak-landing-inner peak-hero-grid">
          <div>
            <span className="peak-chip peak-chip--selected">정비사업 개발 검토 도구</span>
            <h1 tabIndex={-1}>정비사업 후보 탐색부터<br />사업성 판단까지</h1>
            <p>건설사·디벨로퍼의 사업개발·투자심사 담당자가 후보를 찾고, 개발안과 월별 자금 흐름을 검토하고, 판단을 기록합니다<br />모든 숫자에 출처·기준일·가정 여부를 함께 보여줍니다</p>
          </div>
          <HeroIllustration />
        </div>
      </section>
      <section id="who">
        <div className="peak-landing-inner">
          <h2>건설사·디벨로퍼의<br />사업개발·투자심사 담당자</h2>
          <p>후보 하나를 검토할 때마다 세 가지 질문에 차례로 답해야 합니다<br />peak는 이 순서대로 화면을 나눴습니다</p>
          <ol className="peak-question-steps">
            {content.questions.map(question => <li key={question.n}>
              <span className="peak-question-number" aria-hidden="true">{question.n}</span>
              <article className="card">
                <h3>{question.t}</h3>
                {question.subs.map(text => <p key={text}>{text}</p>)}
              </article>
            </li>)}
          </ol>
        </div>
      </section>
      <section className="peak-section-inset">
        <div className="peak-landing-inner">
          <h2>같은 건물을 지어도<br />필요한 돈과 회수 시점은 다릅니다</h2>
          <p className="peak-prose">부동산 개발은 토지나 사업권을 확보하고, 가능한 개발안을 세우고, 필요한 자금을 조달해 <strong>건물을 공급한 뒤, 수입으로 비용과 채무를 정산</strong>하는 사업입니다. 초기 타당성 검토에서는 건축 가능 규모와 함께 토지·권리 확보비, 공사비, 금융비, <strong>판매·수납 일정과 지연 가능성</strong>을 봅니다</p>
          <div className="peak-three peak-question-chain">
            {content.chain.map(item => <article className="card" key={item.n}>
              <h3>{item.q}</h3><strong>{item.k}</strong><p className="muted">{item.a}</p>
            </article>)}
          </div>
        </div>
      </section>
      <section>
        <div className="peak-landing-inner">
          <div className="peak-two">
            <article className="card"><p className="muted">peak의 Pick</p><h3>“이 사업에 돈 넣고 들어가도 될까?”</h3><p>디벨로퍼·시공사·금융사가 참여 여부를 고민하는 시점에 씁니다</p></article>
            <article className="card peak-brown"><p>peak 타이밍</p><h3>돈이 마르는 달을 미리 보여줍니다</h3><p>월별로 자금이 가장 부족해지는 시점과 공사비가 올랐을 때의 변화를 확인합니다</p></article>
          </div>
          <figure className="card peak-concept-chart">
            <figcaption>사업 기간 누적 자금 잔액 <small>기본 가정 · 공사비 상승 시 · 개념 예시</small></figcaption>
            <img src={art('concept-cashflow')} alt="토지 확보와 공사비 지급 후 분양 수납이 시작되면 잔액이 회복되는 개념 예시" />
          </figure>
          <h2>세 가지 관점</h2>
          <div className="peak-three peak-perspectives">
            {perspectives.map(([image, title, question, description]) => <article className="card" key={title}>
              <img src={art(image)} alt="" width="72" height="72" /><h3>{title}</h3><p>{question}</p><small>{description}</small>
            </article>)}
          </div>
        </div>
      </section>
      <section id="flow" className="peak-section-inset">
        <div className="peak-landing-inner">
          <h2>여섯 단계로 이어지는 검토</h2>
          <p>각 단계는 다음 단계에 필요한 값을 넘기고, 언제든 출발점으로 돌아올 수 있습니다</p>
          <div className="peak-flow-stages"><span>후보 탐색</span><span>개발안 검토</span><span>판단 기록</span></div>
          <ol className="peak-flow">
            {content.steps.map(step => <li className="card" key={step.n}><small>{step.n}</small><h3>{step.t}</h3><p className="muted">넘기는 값 · {step.v}</p></li>)}
          </ol>
        </div>
      </section>
      <section id="principles">
        <div className="peak-landing-inner">
          <h2>근거가 허용하는 만큼만 보여줍니다</h2>
          <div className="peak-three peak-principles">
            {content.principles.map(principle => <article className="card" key={principle.tag}>
              <span className="peak-chip peak-chip--selected">{principle.tag}</span><h3>{principle.t}</h3><p>{principle.b}</p>
            </article>)}
          </div>
          <div className="actions">{['정상 조회 · 결과 0건', '원천 조회 실패', '표시 보류', '법적 판단 비활성'].map(label => <StatusBadge key={label} label={label} />)}</div>
        </div>
      </section>
      <section id="faq" className="peak-section-inset">
        <div className="peak-landing-inner peak-faq">
          <h2>자주 묻는 질문</h2>
          {content.faq.map(item => <details key={item.q}><summary>{item.q}</summary><p>{item.a}</p></details>)}
        </div>
      </section>
    </main>
  </div>;
}
