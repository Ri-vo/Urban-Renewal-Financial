import type { BalancePeriod } from '../finance/CashFlowChart';
import type {
  AxArtifactId,
  AxConversationTurn,
  AxDemoActionId,
  AxReviewState,
  AxSiteSelection,
  AxWorkspaceSnapshot,
} from './types';

export const DEMO_SITE: AxSiteSelection = {
  id: 'demo-gocheok4',
  name: '예시 사업지 (고척4 시안)',
  subtitle: '서울 구로구 · 주택재개발 · UX 시연 전용 가상 예시',
  isDemo: true,
};

export const SUGGESTED_HOME_REQUESTS: { label: string; promptForSite: (siteName?: string) => string }[] = [
  {
    label: '수주 사전검토',
    promptForSite: siteName =>
      `${siteName ?? '예시 사업지'}의 사업 개요, 최근 도급 사례와 분양시장, 수주 조건을 사전검토해 줘.`,
  },
  {
    label: '유사 도급 사례 비교',
    promptForSite: siteName =>
      `${siteName ?? '예시 사업지'}과 유사한 정비사업지의 최근 도급공사비와 공사기간 사례를 비교해 줘.`,
  },
  {
    label: '개발·경제조건 검토',
    promptForSite: siteName =>
      `${siteName ?? '예시 사업지'}의 개발 규모와 공사비·분양가 조건 변화에 따른 경제조건 차이를 검토해 줘.`,
  },
];

export const DEMO_ACTIONS: { id: AxDemoActionId; label: string }[] = [
  { id: 'evidence_refinement', label: '도급 근거 보완' },
  { id: 'alternative', label: '대안 A 비교' },
  { id: 'extra_investigation', label: '지연 리스크 추가 조사' },
];

const BASELINE_CASHFLOW: BalancePeriod[] = [
  { month: '2026-06', closing_cash: 12000000000, cash_deficit: 0 },
  { month: '2026-12', closing_cash: 0, cash_deficit: 24000000000 },
  { month: '2027-06', closing_cash: 0, cash_deficit: 68000000000 },
  { month: '2027-12', closing_cash: 0, cash_deficit: 94000000000 },
  { month: '2028-06', closing_cash: 0, cash_deficit: 71000000000 },
  { month: '2028-12', closing_cash: 0, cash_deficit: 28000000000 },
  { month: '2029-06', closing_cash: 34000000000, cash_deficit: 0 },
  { month: '2029-12', closing_cash: 82000000000, cash_deficit: 0 },
];

const ALT_CASHFLOW: BalancePeriod[] = [
  { month: '2026-06', closing_cash: 12000000000, cash_deficit: 0 },
  { month: '2026-12', closing_cash: 0, cash_deficit: 27000000000 },
  { month: '2027-06', closing_cash: 0, cash_deficit: 76000000000 },
  { month: '2027-12', closing_cash: 0, cash_deficit: 109000000000 },
  { month: '2028-06', closing_cash: 0, cash_deficit: 85000000000 },
  { month: '2028-12', closing_cash: 0, cash_deficit: 41000000000 },
  { month: '2029-06', closing_cash: 21000000000, cash_deficit: 0 },
  { month: '2029-12', closing_cash: 69000000000, cash_deficit: 0 },
];

const REFINED_COMPARABLES = [
  { project: '서남권 D재개발 (근거 보완)', region: '서울 구로구', contractor: '시공사 D', unitCost: '830만/3.3㎡', duration: '43개월', sourceDate: 'DART 공시 2026-06', addedByRefinement: true },
  { project: '수도권 E재건축 (근거 보완)', region: '서울 동작구', contractor: '시공사 E', unitCost: '855만/3.3㎡', duration: '45개월', sourceDate: 'DART 공시 2026-08', addedByRefinement: true },
];

export function createDemoWorkspace(): AxWorkspaceSnapshot {
  return {
    siteName: DEMO_SITE.name,
    region: '서울 구로구 (시연 예시)',
    baselineStatusLabel: '기준안 유지',
    alternativeActive: false,
    evidenceRefined: false,
    extraInvestigationAdded: false,
    profileFacts: [
      { label: '사업지명', value: DEMO_SITE.name, source: 'UX 시연 예시' },
      { label: '소재지 · 유형', value: '서울 구로구 · 주택재개발', source: '시연 예시' },
      { label: '추진 단계', value: '사업시행인가·시공사 선정 검토', source: '시연 예시' },
      { label: '계획 세대수', value: '983세대 (예시)', source: '시연 예시' },
      { label: '대지면적', value: '41,820 m² (예시)', source: '시연 예시' },
      { label: '자료 준비도', value: '부분 자료 확보 · 가정 입력 병행', source: '시연 예시' },
    ],
    metrics: [
      { label: '일반분양 수입', baselineValue: '5,400억', altValue: '5,500억', deltaLabel: '기준안 대비 +100억', deltaTone: 'positive', note: '일반분양 382세대 가정' },
      { label: '직접공사비', baselineValue: '4,480억', altValue: '4,680억', deltaLabel: '기준안 대비 +200억', deltaTone: 'negative', note: '연면적 기준 단가 가정' },
      { label: '금융비 포함 부분 차액', baselineValue: '820억', altValue: '690억', deltaLabel: '기준안 대비 −130억', deltaTone: 'negative', note: '지원 범위 지표(전체 이익 아님)' },
      { label: '최대 월말 부족액', baselineValue: '940억', altValue: '1,090억', deltaLabel: '기준안 대비 +150억', deltaTone: 'negative', note: '2027-12 피크 예상(가정)' },
    ],
    marketRange: {
      areaName: '인근 1.5km 비교 단지 (시연 예시)',
      q1WonPerM2: '1,020만/㎡',
      medianWonPerM2: '1,145만/㎡',
      q3WonPerM2: '1,260만/㎡',
      assumedWonPerM2: '1,180만/㎡',
      sampleCount: '3개 예시 단지 · 최근 12개월 (가상 수치)',
      complexes: [
        { name: '인근 단지 A (예시)', distance: '0.4 km', medianPy: '3,840만/3.3㎡', recentCount: '48건' },
        { name: '인근 단지 B (예시)', distance: '1.1 km', medianPy: '3,690만/3.3㎡', recentCount: '54건' },
        { name: '인근 단지 C (예시)', distance: '1.4 km', medianPy: '4,120만/3.3㎡', recentCount: '40건' },
      ],
    },
    comparables: [
      { project: '서남권 A재개발 (예시)', region: '서울 영등포구', contractor: '시공사 A', unitCost: '815만/3.3㎡', duration: '42개월', sourceDate: 'DART 공시 2025-11' },
      { project: '서부권 B재건축 (예시)', region: '서울 양천구', contractor: '시공사 B', unitCost: '842만/3.3㎡', duration: '44개월', sourceDate: 'DART 공시 2026-02' },
      { project: '동북권 C재개발 (예시)', region: '서울 성북구', contractor: '시공사 C', unitCost: '798만/3.3㎡', duration: '40개월', sourceDate: 'DART 공시 2026-04' },
    ],
    developmentConditions: [
      { label: '총 연면적 (가정)', value: '148,500 m²', status: '가정 입력' },
      { label: '공사비 기준면적', value: '148,500 m² (건축연면적 기준)', status: '가정 입력' },
      { label: '계획 용적률 / 건폐율', value: '268.4% / 21.5%', status: '자료 참고' },
      { label: '세대 구성 (일반 / 조합원·임대)', value: '382세대 / 601세대', status: '시연 예시' },
      { label: 'VAT 및 금융비 포함 기준', value: '직접공사비 VAT 별도 · 금융비 제외', status: '범위 명시' },
    ],
    legalEvidence: {
      statusLabel: '법적 판단 비활성',
      notice: 'PEAK는 법규 적합 여부를 자동 판정하지 않습니다. 확인된 고시 사실과 미확인 항목을 구분해 표시합니다.',
      items: [
        { label: '정비구역 지정 고시', value: '고시 판본 확인 (시연 예시)', state: '확인', tone: 'brown' },
        { label: '용적률 완화·기부채납 기준', value: '조례 상한 수치 별도 확인 필요', state: '일부 확인', tone: 'neutral' },
        { label: '경계·필지 대표 지번', value: '법정 대지 범위 확정 전', state: '미확인', tone: 'sand' },
        { label: '인허가·법규 적정성 판정', value: '자동 법적 판정 꺼짐 · 전문가 검토 대상', state: '법적 판단 비활성', tone: 'sand' },
      ],
    },
    pfConditions: {
      items: [
        { label: 'PF 조달 금리 (가정)', value: '연 5.8% · 월별 명시 이자 일정', note: '가정 입력' },
        { label: '공사비 지급 방식', value: '기성불 · 42개월', note: '유사 도급 기간 참고' },
        { label: '일반분양 수납 일정', value: '계약 10% · 중도 60% · 잔금 30%', note: '8개월차 개시 가정' },
        { label: '기초 현금 잔액', value: '200억 원', note: '가정 입력' },
      ],
      excludedMetrics: ['IRR', 'DSCR', '조합원 분담금 신규 산정', '대출 트랜치 워터폴 약정'],
    },
    comparisonRows: [
      { label: '일반분양 수입', baseline: '5,400', alternative: '5,500', delta: '+100', deltaTone: 'positive' },
      { label: '직접공사비', baseline: '4,480', alternative: '4,680', delta: '+200', deltaTone: 'negative' },
      { label: '금융비용', baseline: '100', alternative: '130', delta: '+30', deltaTone: 'negative' },
      { label: '금융비 포함 부분 차액', baseline: '820', alternative: '690', delta: '−130', deltaTone: 'negative', strong: true },
    ],
    changedScopes: [
      { label: '경제조건 · 갱신', updated: true },
      { label: '시장 근거 · 유지', updated: false },
      { label: '법률 근거 · 유지', updated: false },
    ],
    cashflowBaseline: BASELINE_CASHFLOW,
    cashflowAlternative: ALT_CASHFLOW,
    riskSensitivities: [
      { factor: '직접공사비', change: '+5% (+224억)', peakShortfall: '1,115억 (+175억)', note: '단가 상승 민감도 높음' },
      { factor: '일반분양가', change: '−5% (−270억)', peakShortfall: '1,140억 (+200억)', note: '중도금 수납 구간 방어 필요' },
      { factor: '분양 개시 지연', change: '+6개월 지연', peakShortfall: '1,230억 (+290억)', note: '최대 부족액 시점 2028-06 이동' },
    ],
    extraInvestigation: {
      title: '추가 조사 · 분양 지연 및 보전 조건 (시연 예시)',
      summary: '분양 개시 6개월 지연 가정 시 추가 조달 한도 및 분양 계약금 방어 조건을 정리한 추가 산출물입니다.',
      rows: [
        { label: '지연 6개월 시 최대 월말 부족액', value: '1,230억 원 (기준 대비 +290억)', status: '2028-06 시점' },
        { label: '방어를 위한 필요 계약 조건', value: '계약금 15% 이상 또는 착공비 이연', status: '시연 예시' },
        { label: '미확인 항목', value: '시공사 기성 유예 약정 여부', status: '특약 확인 필요' },
      ],
    },
    summaryFindings: [
      '인근 실거래 중앙값(1,145만/㎡) 대비 분양가 가정(1,180만/㎡)은 상단 범위 내에 위치합니다(시연 예시).',
      '최근 도급 사례(798~842만/3.3㎡) 대비 공사비 상향 압력을 대안 비교로 점검할 필요가 있습니다.',
      '최대 월말 부족액 940억 원 구간의 PF 한도와 수납 일정 확인이 필요합니다.',
    ],
    summaryPending: [
      '시공사 공사비 확정 견적(VAT 및 금융비 포함 범위) 확인',
      '법정 대지 경계 및 용적률 완화 고시 원문 확인 (법적 판단 비활성)',
      '실제 AX 백엔드 연동 후 공식 보고서 및 판단 기록 저장 경로 연결',
    ],
  };
}

export function createDemoReviewState(initialPrompt?: string): AxReviewState {
  const prompt = initialPrompt?.trim() || `${DEMO_SITE.name}의 최근 도급 사례와 분양시장, 수주 조건을 검토해 줘.`;
  return {
    kind: 'demo',
    id: 'demo',
    site: DEMO_SITE,
    initialPrompt: prompt,
    turns: [
      { id: 'demo-user-0', role: 'user', text: prompt },
      {
        id: 'demo-peak-0',
        role: 'peak',
        text: 'UX 시연용 예시 사업지 기준으로 초기 사전검토 산출물 10개 섹션을 구성했습니다. 아래 카드 또는 시연 상태 전환 버튼으로 작업 공간 연동 흐름을 확인할 수 있습니다.',
        progress: [
          { label: '검토 범위 정리', status: 'done' },
          { label: '시연 산출물 구성', status: 'done' },
          { label: '법규·대지 경계', status: 'blocked', note: '법적 판단 비활성' },
        ],
        partialItems: [
          { label: '일반분양 수입(예시)', value: '5,400억', note: '가상 수치' },
          { label: '금융비 포함 부분 차액', value: '820억', note: '전체 이익 아님' },
          { label: '도급 단가 범위', value: '798~842만/3.3㎡', note: '참고 3건' },
        ],
        excludedNote: 'IRR · DSCR 산정 및 법적 인허가 판정은 지원하지 않습니다.',
        artifactRefs: [
          {
            artifactId: 'profile',
            title: '수주 사전검토 결과',
            subtitle: '사업 개요 및 10개 검토 섹션 (시연 예시)',
            actionLabel: '산출물 열기 ↗',
          },
        ],
        boundaryNote: '이 화면의 수치와 응답은 실제 AX 백엔드 연동 전 UI/UX 시연용 고정 예시입니다.',
      },
    ],
    workspace: createDemoWorkspace(),
  };
}

export function createUnconnectedReviewState(site: AxSiteSelection | null, prompt: string): AxReviewState {
  const displayPrompt = prompt.trim() || `${site?.name ?? '선택 사업지'} 검토 요청`;
  const text = site
    ? `"${site.name}"은(는) 실제 등록·제안 사업지입니다. 현재는 프런트엔드 UX 설계 구현 단계로 실제 AX 실행 엔진이 연결되지 않아, 실제 사업지 명의로 가상 분석 수치를 생성하지 않습니다.`
    : '현재는 프런트엔드 UX 설계 구현 단계이며 실제 AX 실행 엔진이 연결되지 않았습니다. 임의 질의에 대한 분석 결과나 가상 수치를 생성하지 않습니다.';
  return {
    kind: 'unconnected',
    id: 'pending',
    site,
    initialPrompt: displayPrompt,
    turns: [
      { id: 'pending-user-0', role: 'user', text: displayPrompt },
      {
        id: 'pending-peak-0',
        role: 'peak',
        text,
        boundaryNote: '실제 사업 분석은 상단 내비게이션의 기존 직접 검토 도구를 이용하거나, 아래 시연 예시 링크로 NL First 작업 공간을 미리 확인할 수 있습니다.',
      },
    ],
    workspace: null,
  };
}

export function applyDemoAction(
  state: AxReviewState,
  action: AxDemoActionId,
): { nextState: AxReviewState; targetArtifact: AxArtifactId } {
  if (state.kind !== 'demo' || !state.workspace) {
    return { nextState: state, targetArtifact: 'profile' };
  }
  const ws = structuredClone(state.workspace);
  let turn: AxConversationTurn;
  let targetArtifact: AxArtifactId;

  if (action === 'evidence_refinement') {
    if (!ws.evidenceRefined) {
      ws.evidenceRefined = true;
      ws.comparables = [...ws.comparables, ...REFINED_COMPARABLES];
    }
    targetArtifact = 'comparables';
    turn = {
      id: `demo-turn-${state.turns.length}`,
      role: 'peak',
      text: '[시연 상태: 근거 보완] 기존 유사 도급 사례 섹션에 구로·동작구 예시 공시 2건을 보완했습니다. 나머지 섹션과 기준안은 그대로 유지됩니다.',
      artifactRefs: [
        { artifactId: 'comparables', title: '유사 도급 사례 및 계약 근거 (보완됨)', subtitle: '기존 섹션 확장 · 2건 추가', actionLabel: '해당 섹션으로 ↗' },
      ],
    };
  } else if (action === 'alternative') {
    ws.alternativeActive = true;
    ws.baselineStatusLabel = '대안 A 비교 중 · 원본 기준안 유지';
    targetArtifact = 'comparison';
    turn = {
      id: `demo-turn-${state.turns.length}`,
      role: 'peak',
      text: '[시연 상태: 대안 비교] 미채택 대안 A를 기준안과 나란히 비교했습니다. 승인 전까지 원본 기준안은 변경되지 않습니다.',
      partialItems: [
        { label: '일반분양 수입(대안 A)', value: '5,500억 (+100억)' },
        { label: '직접공사비(대안 A)', value: '4,680억 (+200억)' },
        { label: '금융비 포함 부분 차액', value: '690억 (−130억)' },
      ],
      artifactRefs: [
        { artifactId: 'comparison', title: '양방향 경제조건 · 대안 A', subtitle: '우측 결과에 반영 · 원본 기준안 유지', actionLabel: '산출물 열기 ↗', tone: 'alternative' },
        { artifactId: 'cashflow', title: '대안 A 월별 자금수지 비교', subtitle: '기준안 대비 부족액 변화 확인', actionLabel: '차트 보기 ↗' },
      ],
    };
  } else {
    ws.extraInvestigationAdded = true;
    targetArtifact = 'cashflow';
    turn = {
      id: `demo-turn-${state.turns.length}`,
      role: 'peak',
      text: '[시연 상태: 추가 조사] 분양 지연 및 보전 조건 검토 블록을 현금흐름·리스크 섹션 하단에 추가했습니다.',
      artifactRefs: [
        { artifactId: 'cashflow', title: '추가 조사 · 분양 지연 및 보전 조건', subtitle: '기존 산출물 유지 · 신규 블록 추가', actionLabel: '해당 섹션으로 ↗' },
      ],
    };
  }

  return {
    nextState: { ...state, turns: [...state.turns, turn], workspace: ws },
    targetArtifact,
  };
}

export function appendUnconnectedFollowUp(state: AxReviewState, message: string): AxReviewState {
  const trimmed = message.trim();
  if (!trimmed) return state;
  const n = state.turns.length;
  return {
    ...state,
    turns: [
      ...state.turns,
      { id: `user-${n}`, role: 'user', text: trimmed },
      {
        id: `peak-${n + 1}`,
        role: 'peak',
        text: '현재는 UX 설계 검토용 화면이며 실제 AX 실행 엔진이 연결되지 않았습니다. 임의 질의에 대한 분석이나 수치 계산은 수행되지 않습니다.',
      },
    ],
  };
}
