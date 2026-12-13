import type { BalancePeriod } from '../finance/CashFlowChart';
import type {
  AxArtifactId,
  AxConversationTurn,
  AxReviewSession,
  AxSiteOption,
  AxWorkspaceSnapshot,
} from './types';

export const DEMO_SITES: AxSiteOption[] = [
  {
    id: 'gocheok4',
    name: '고척4구역',
    region: '서울 구로구',
    projectType: '주택재개발',
    stage: '사업시행인가·시공사 선정 검토',
    unitsLabel: '983세대 (예시)',
    sourceLabel: '시연 예시 · 카탈로그 기준',
    isDemo: true,
  },
  {
    id: 'songwol',
    name: '송월아파트',
    region: '서울 종로구',
    projectType: '재건축',
    stage: '정비계획 검토',
    unitsLabel: '412세대 (예시)',
    sourceLabel: '시연 예시 · 자료 확인 중',
    isDemo: true,
  },
  {
    id: 'jangwi10',
    name: '장위10구역',
    region: '서울 성북구',
    projectType: '주택재개발',
    stage: '관리처분 변경 검토',
    unitsLabel: '1,931세대 (예시)',
    sourceLabel: '시연 예시 · 도급 사례 참고',
    isDemo: true,
  },
];

export const SUGGESTED_HOME_REQUESTS: {
  label: string;
  promptForSite: (siteName?: string) => string;
}[] = [
  {
    label: '수주 사전검토',
    promptForSite: siteName =>
      `${siteName ?? '고척4구역'}의 사업 개요, 최근 도급 사례와 분양시장, 수주 조건을 사전검토해 줘.`,
  },
  {
    label: '유사 도급 사례 비교',
    promptForSite: siteName =>
      `${siteName ?? '고척4구역'}과 유사한 서울 정비사업지의 최근 도급공사비와 공사기간 사례를 비교해 줘.`,
  },
  {
    label: '개발·경제조건 검토',
    promptForSite: siteName =>
      `${siteName ?? '고척4구역'}의 개발 규모와 공사비·분양가 조건 변화에 따른 경제조건 차이를 검토해 줘.`,
  },
];

const BASELINE_CASHFLOW: BalancePeriod[] = [
  { month: '2026-06', closing_cash: 12000000000, cash_deficit: 0, receipts: 0, payments: 8000000000 },
  { month: '2026-12', closing_cash: 0, cash_deficit: 24000000000, receipts: 0, payments: 36000000000 },
  { month: '2027-06', closing_cash: 0, cash_deficit: 68000000000, receipts: 42000000000, payments: 86000000000 },
  { month: '2027-12', closing_cash: 0, cash_deficit: 94000000000, receipts: 88000000000, payments: 114000000000 },
  { month: '2028-06', closing_cash: 0, cash_deficit: 71000000000, receipts: 112000000000, payments: 89000000000 },
  { month: '2028-12', closing_cash: 0, cash_deficit: 28000000000, receipts: 128000000000, payments: 85000000000 },
  { month: '2029-06', closing_cash: 34000000000, cash_deficit: 0, receipts: 108000000000, payments: 46000000000 },
  { month: '2029-12', closing_cash: 82000000000, cash_deficit: 0, receipts: 62000000000, payments: 14000000000 },
];

const ALT_CASHFLOW: BalancePeriod[] = [
  { month: '2026-06', closing_cash: 12000000000, cash_deficit: 0, receipts: 0, payments: 8000000000 },
  { month: '2026-12', closing_cash: 0, cash_deficit: 27000000000, receipts: 0, payments: 39000000000 },
  { month: '2027-06', closing_cash: 0, cash_deficit: 76000000000, receipts: 42000000000, payments: 94000000000 },
  { month: '2027-12', closing_cash: 0, cash_deficit: 109000000000, receipts: 88000000000, payments: 121000000000 },
  { month: '2028-06', closing_cash: 0, cash_deficit: 85000000000, receipts: 114000000000, payments: 90000000000 },
  { month: '2028-12', closing_cash: 0, cash_deficit: 41000000000, receipts: 132000000000, payments: 88000000000 },
  { month: '2029-06', closing_cash: 21000000000, cash_deficit: 0, receipts: 110000000000, payments: 48000000000 },
  { month: '2029-12', closing_cash: 69000000000, cash_deficit: 0, receipts: 64000000000, payments: 16000000000 },
];

export function createDemoWorkspace(site: AxSiteOption | null, reviewTitle: string): AxWorkspaceSnapshot {
  const siteName = site?.name ?? '고척4구역 (예시)';
  const region = site?.region ?? '서울 구로구';
  const projectType = site?.projectType ?? '주택재개발';
  const stage = site?.stage ?? '사업시행인가·시공사 선정 검토';
  const units = site?.unitsLabel ?? '983세대 (예시)';

  return {
    siteName,
    region,
    projectType,
    stage,
    reviewTitle,
    isDemoData: true,
    baselineStatusLabel: '기준안 유지',
    alternativeActive: false,
    alternativeLabel: '대안 A · 공사비 상향 가정',
    evidenceRefined: false,
    extraInvestigations: [],
    profileFacts: [
      { label: '사업지명', value: siteName, source: '시연 예시 카탈로그' },
      { label: '소재지 · 유형', value: `${region} · ${projectType}`, source: '정비사업 현황' },
      { label: '추진 단계', value: stage, source: '단계 확인 기준' },
      { label: '계획 세대수', value: units, source: '시연 예시 계획안' },
      { label: '대지면적', value: '41,820 m² (예시)', source: '기초 대장 참고' },
      { label: '자료 준비도', value: '부분 자료 확보 · 가정 입력 병행', source: 'PEAK 자료 기준' },
    ],
    metrics: [
      {
        label: '일반분양 수입',
        baselineValue: '5,400억',
        altValue: '5,500억',
        deltaLabel: '기준안 대비 +100억',
        deltaTone: 'positive',
        note: '일반분양 382세대 가정 기준',
      },
      {
        label: '직접공사비',
        baselineValue: '4,480억',
        altValue: '4,680억',
        deltaLabel: '기준안 대비 +200억',
        deltaTone: 'negative',
        note: '연면적 기준 단가 가정',
      },
      {
        label: '금융비 포함 부분 차액',
        baselineValue: '820억',
        altValue: '690억',
        deltaLabel: '기준안 대비 −130억',
        deltaTone: 'negative',
        note: '전체 사업이익이 아닌 지원 범위 지표',
      },
      {
        label: '최대 월말 부족액',
        baselineValue: '940억',
        altValue: '1,090억',
        deltaLabel: '기준안 대비 +150억',
        deltaTone: 'negative',
        note: '2027-12 시점 피크 예상(가정)',
      },
    ],
    marketRange: {
      areaName: `${region} 반경 1.5km 인근 단지`,
      q1WonPerM2: '1,020만/㎡',
      medianWonPerM2: '1,145만/㎡',
      q3WonPerM2: '1,260만/㎡',
      assumedWonPerM2: '1,180만/㎡',
      sampleCount: '6개 단지 · 최근 12개월 142건 (시연 예시)',
      complexes: [
        { name: '고척 파크푸르지오 (예시)', distance: '0.4 km', medianPy: '3,840만/3.3㎡', recentCount: '48건' },
        { name: '개봉 아이파크 (예시)', distance: '1.1 km', medianPy: '3,690만/3.3㎡', recentCount: '54건' },
        { name: '목동 센트럴 (예시)', distance: '1.4 km', medianPy: '4,120만/3.3㎡', recentCount: '40건' },
      ],
    },
    comparables: [
      {
        project: '서남권 A재개발 (예시)',
        region: '서울 영등포구',
        contractor: '주요 건설사 A',
        unitCost: '815만/3.3㎡',
        duration: '42개월',
        sourceDate: 'DART 공시 2025-11',
      },
      {
        project: '서부권 B재건축 (예시)',
        region: '서울 양천구',
        contractor: '주요 건설사 B',
        unitCost: '842만/3.3㎡',
        duration: '44개월',
        sourceDate: 'DART 공시 2026-02',
      },
      {
        project: '동북권 C재개발 (예시)',
        region: '서울 성북구',
        contractor: '주요 건설사 C',
        unitCost: '798만/3.3㎡',
        duration: '40개월',
        sourceDate: 'DART 공시 2026-04',
      },
    ],
    developmentConditions: [
      { label: '총 연면적 (가정)', value: '148,500 m²', status: '가정 입력' },
      { label: '공사비 기준면적', value: '148,500 m² (건축연면적 기준)', status: '가정 입력' },
      { label: '계획 용적률 / 건폐율', value: '268.4% / 21.5%', status: '자료 참고' },
      { label: '세대 구성 (일반 / 조합원·임대)', value: '382세대 / 601세대', status: '시연 예시' },
      { label: 'VAT 및 금융비 포함 기준', value: '직접공사비 VAT 별도 · 금융비 제외 선언', status: '범위 명시' },
    ],
    legalEvidence: {
      statusLabel: '법적 판단 비활성',
      items: [
        { label: '정비구역 지정 고시', value: '고시 판본 확인됨 (2024-08)', state: '확인' },
        { label: '용적률 완화·기부채납 기준', value: '조례 상한 수치 별도 확인 필요', state: '일부 확인' },
        { label: '경계·필지 대표 지번', value: '법정 대지 범위 확정 전', state: '미확인' },
        { label: '인허가·법규 적정성 판정', value: '자동 법적 판정 꺼짐 · 전문가 검토 대상', state: '법적 판단 비활성' },
      ],
      notice: 'PEAK는 법규 적합 여부를 자동 판정하지 않습니다. 확인된 고시 사실과 미확인 항목을 구분해 표시합니다.',
    },
    pfConditions: {
      items: [
        { label: 'PF 조달 금리 (가정)', value: '연 5.8% · 수수료 별도 명시 일정', note: '월별 명시 이자 일정 기준' },
        { label: '공사비 지급 방식', value: '기성불 · 42개월 균등/S-커브 혼합', note: '유사 도급 기간 반영' },
        { label: '일반분양 수납 일정', value: '계약 10% · 중도 60% · 잔금 30%', note: '분양 개시 8개월차 가정' },
        { label: '기초 현금 잔액', value: '200억 원', note: '가정 입력' },
      ],
      excludedMetrics: ['IRR', 'DSCR', '조합원 분담금 신규 산정', '대출 트랜치별 워터폴 약정'],
    },
    comparisonRows: [
      { label: '일반분양 수입', baseline: '5,400', alternative: '5,500', delta: '+100', deltaTone: 'positive' },
      { label: '직접공사비', baseline: '4,480', alternative: '4,680', delta: '+200', deltaTone: 'negative' },
      { label: '금융비용', baseline: '100', alternative: '130', delta: '+30', deltaTone: 'negative' },
      {
        label: '금융비 포함 부분 차액',
        baseline: '820',
        alternative: '690',
        delta: '−130',
        deltaTone: 'negative',
        strong: true,
      },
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
    summaryFindings: [
      '인근 6개 단지 실거래 중앙값(1,145만/㎡) 대비 현재 분양가 가정(1,180만/㎡)은 상단 범위 내에 위치합니다.',
      '최근 서울 정비사업 도급 사례(798~842만/3.3㎡)와 비교해 공사비 단가 상향 압력을 대안 비교로 점검해야 합니다.',
      '금융비 포함 부분 차액은 기준안 820억 원(시연 예시)이나, 최대 월말 부족액 940억 원 구간의 브릿지·본PF 한도 확인이 필수입니다.',
    ],
    summaryPending: [
      '시공사 공사비 확정 견적(VAT 및 금융비 포함 범위) 확인',
      '법정 대지 경계 및 용적률 완화 고시 원문 확인 (법적 판단 비활성)',
      '검토 결과를 공식 의사결정 문서로 남기려면 우측 상단 판단 보고서에서 메모와 판단을 기록하세요.',
    ],
  };
}

export function createInitialSession(
  id: string,
  site: AxSiteOption | null,
  rawPrompt: string,
): AxReviewSession {
  const prompt = rawPrompt.trim() || `${site?.name ?? '선택 사업지'}의 기본 수주 사전검토를 시작해 줘.`;
  const reviewTitle = site ? `${site.name} · 수주 사전검토` : '자연어 기반 수주 사전검토';
  const workspace = createDemoWorkspace(site, reviewTitle);

  const unsupportedNotice = detectUnsupportedPart(prompt);
  const initialPeakTurn: AxConversationTurn = {
    id: `turn-peak-${Date.now()}`,
    role: 'peak',
    timestamp: '방금 전',
    text: site
      ? `${site.name} 기준으로 수주 사전검토 산출물을 구성했습니다. 사업 개요, 인근 분양시장, 유사 도급 사례, 개발·자금 조건 등 10개 검토 섹션을 작업 공간에 배치했습니다.`
      : '요청하신 내용을 바탕으로 수주 사전검토 산출물을 구성했습니다. 대상 사업지가 지정되면 실제 카탈로그·원천 판본에 맞춰 범위를 좁혀 확인할 수 있습니다.',
    progress: [
      { label: '요청 범위 및 검토 항목 정리', status: 'done' },
      { label: '유사 도급 사례 · 분양시장 시안 구성', status: 'done' },
      { label: '법규·대지 경계 항목', status: 'blocked', note: '법적 판단 비활성 · 2건 미확인' },
    ],
    partialResult: {
      items: [
        { label: '일반분양 수입(가정)', value: '5,400억', note: '시연 예시' },
        { label: '금융비 포함 부분 차액', value: '820억', note: '전체 이익 아님' },
        { label: '유사 도급 단가 범위', value: '798~842만/3.3㎡', note: '참고 3건' },
      ],
      excludedNote: unsupportedNotice ?? 'IRR · DSCR 산정 및 법적 인허가 판정은 지원하지 않습니다.',
    },
    artifactRefs: [
      {
        artifactId: 'profile',
        title: '수주 사전검토 결과',
        subtitle: '사업 개요 및 10개 검토 섹션 · 근거와 미확인 항목 포함',
        actionLabel: '산출물 열기 ↗',
        tone: 'neutral',
      },
    ],
    clarification: site
      ? {
          question: '우선 확인할 조건 변경이나 상세 근거가 있나요?',
          options: [
            { label: '공사비 상향 대안 비교', prompt: '공사비를 200억 높이고 분양가를 100억 조정한 대안 A를 기존 조건과 비교해 줘.' },
            { label: '도급 사례 근거 보완', prompt: '유사 도급 사례의 최근 계약 근거를 더 자세히 보완해 줘.' },
            { label: '분양 지연 리스크 추가 검토', prompt: '분양 개시가 6개월 지연될 때의 자금 리스크를 추가로 조사해 줘.' },
          ],
        }
      : {
          question: '어떤 사업지를 기준으로 검토할까요?',
          options: [
            { label: '고척4구역 연결', prompt: '고척4구역 기준으로 최근 도급 사례와 수주 조건을 정리해 줘.' },
            { label: '송월아파트 연결', prompt: '송월아파트 기준으로 개발 조건과 자료 상태를 정리해 줘.' },
          ],
        },
    boundaryNote: '현재 화면은 #414 UX 설계 검토용 시연 예시 데이터이며, 실제 #427 AX 백엔드 연동 전 상태입니다.',
  };

  return {
    id,
    site,
    initialPrompt: prompt,
    createdAt: new Date().toISOString(),
    turns: [
      {
        id: `turn-user-${Date.now()}`,
        role: 'user',
        timestamp: '방금 전',
        text: prompt,
      },
      initialPeakTurn,
    ],
    followUpSuggestions: [
      { label: '공사비 상향 대안 비교', prompt: '공사비를 높인 대안 A를 기존 기준안과 비교해 줘.' },
      { label: '공사비 근거 보기', prompt: '유사 도급 사례 계약 근거를 보완해서 보여줘.' },
      { label: '분양가 보전·리스크 검토', prompt: '분양 지연 시 자금 부족 리스크를 추가로 조사해 줘.' },
    ],
    workspace,
  };
}

function detectUnsupportedPart(text: string): string | null {
  const lowered = text.toLowerCase();
  if (lowered.includes('irr') || lowered.includes('dscr') || lowered.includes('분담금 계산')) {
    return 'IRR·DSCR 및 조합원 분담금 신규 계산 요청은 지원 범위 밖이므로 제외하고, 지원되는 수지·현금흐름 범위만 정리했습니다.';
  }
  if (lowered.includes('김치볶음밥') || lowered.includes('레시피') || lowered.includes('날씨')) {
    return '정비사업 검토와 무관한 질의는 처리하지 않고, 사업 검토에 해당하는 내용만 유지했습니다.';
  }
  if (lowered.includes('인허가 통과') || lowered.includes('법적 승인') || lowered.includes('위법')) {
    return '법적 적법성·인허가 통과 여부 판정은 비활성 상태이며, 확인된 고시 사실만 표시합니다.';
  }
  return null;
}

export function applyFollowUpTurn(
  session: AxReviewSession,
  rawMessage: string,
): { nextSession: AxReviewSession; targetArtifact?: AxArtifactId } {
  const text = rawMessage.trim();
  const unsupportedNotice = detectUnsupportedPart(text);
  const nowLabel = '방금 전';

  const userTurn: AxConversationTurn = {
    id: `turn-user-${Date.now()}`,
    role: 'user',
    timestamp: nowLabel,
    text,
  };

  const nextWorkspace: AxWorkspaceSnapshot = structuredClone(session.workspace);
  let peakTurn: AxConversationTurn;
  let targetArtifact: AxArtifactId | undefined;

  const isConditionChange = /대안|공사비.*높|공사비.*상향|조건.*비교|200억|단가.*조정/.test(text);
  const isEvidenceRefinement = /근거|도급.*사례|계약.*보완|유사.*사례/.test(text);
  const isNewInvestigation = /리스크|지연|추가.*조사|분양가.*보전|민감도|현금/.test(text);
  const isSiteSwitch = /송월|고척|장위/.test(text) && !session.site;

  if (isConditionChange) {
    nextWorkspace.alternativeActive = true;
    nextWorkspace.baselineStatusLabel = '대안 A 비교 중 · 원본 기준안 유지';
    targetArtifact = 'comparison';
    peakTurn = {
      id: `turn-peak-${Date.now() + 1}`,
      role: 'peak',
      timestamp: nowLabel,
      text: '대안 A의 경제조건을 기존 기준안과 나란히 비교했습니다. 직접공사비는 200억 원 증가하고 금융비용 30억 원이 추가되어, 금융비 포함 부분 차액은 130억 원 감소합니다.',
      partialResult: {
        items: [
          { label: '일반분양 수입(대안 A)', value: '5,500억 (+100억)' },
          { label: '직접공사비(대안 A)', value: '4,680억 (+200억)' },
          { label: '금융비 포함 부분 차액', value: '690억 (−130억)' },
        ],
        excludedNote: unsupportedNotice ?? '이는 전체 사업이익이 아닌 지원 범위의 비교이며, 승인 전 기준안은 변경되지 않습니다.',
      },
      conditionChange: {
        title: '대안 A 조건 반영 (원본 기준안 보존)',
        baselineLabel: '기준안: 차액 820억',
        proposedLabel: '대안 A: 차액 690억',
        deltaSummary: '공사비 +200억 · 분양수입 +100억 · 금융비 +30억',
        artifactId: 'comparison',
      },
      artifactRefs: [
        {
          artifactId: 'comparison',
          title: '양방향 경제조건 · 대안 A',
          subtitle: '우측 결과에 반영 · 원본 기준안 유지',
          actionLabel: '산출물 열기 ↗',
          tone: 'alternative',
        },
        {
          artifactId: 'cashflow',
          title: '대안 A 월별 자금수지 비교',
          subtitle: '기준안 대비 부족액 피크 변화 확인',
          actionLabel: '차트 보기 ↗',
          tone: 'neutral',
        },
      ],
    };
  } else if (isEvidenceRefinement) {
    if (!nextWorkspace.evidenceRefined) {
      nextWorkspace.evidenceRefined = true;
      nextWorkspace.comparables = [
        ...nextWorkspace.comparables,
        {
          project: '서남권 D재개발 (근거 보완)',
          region: '서울 구로구',
          contractor: '주요 건설사 D',
          unitCost: '830만/3.3㎡',
          duration: '43개월',
          sourceDate: 'DART 공시 2026-06',
          addedByRefinement: true,
        },
        {
          project: '수도권 E재건축 (근거 보완)',
          region: '서울 동작구',
          contractor: '주요 건설사 E',
          unitCost: '855만/3.3㎡',
          duration: '45개월',
          sourceDate: 'DART 공시 2026-08',
          addedByRefinement: true,
        },
      ];
    }
    targetArtifact = 'comparables';
    peakTurn = {
      id: `turn-peak-${Date.now() + 1}`,
      role: 'peak',
      timestamp: nowLabel,
      text: '기존 유사 도급 사례 섹션에 구로·동작구 최근 공시 사례 2건을 보완했습니다. 나머지 시장·법률 근거와 기준안은 그대로 유지됩니다.',
      progress: [
        { label: '도급 공시 표본 확장 (3건 → 5건)', status: 'done' },
        { label: '기존 기준안 · 타 섹션 유지', status: 'done' },
      ],
      artifactRefs: [
        {
          artifactId: 'comparables',
          title: '유사 도급 사례 및 계약 근거 (보완됨)',
          subtitle: '기존 섹션 확장 · 구로/동작구 2건 추가',
          actionLabel: '해당 섹션으로 ↗',
          tone: 'neutral',
        },
      ],
      boundaryNote: unsupportedNotice ?? undefined,
    };
  } else if (isNewInvestigation) {
    if (!nextWorkspace.extraInvestigations.some(item => item.id === 'delay-sensitivity')) {
      nextWorkspace.extraInvestigations.push({
        id: 'delay-sensitivity',
        title: '추가 조사 · 분양 지연 및 보전 조건 검토',
        summary: '분양 개시 6개월 지연 가정 시 추가 브릿지·본PF 조달 한도 및 분양가 보전 폭을 정리한 추가 산출물입니다.',
        rows: [
          { label: '지연 6개월 시 최대 월말 부족액', value: '1,230억 원 (기준 대비 +290억)', note: '2028-06 시점' },
          { label: '최대 부족액 방어를 위한 필요 계약금 비중', value: '분양 계약금 15% 이상 또는 착공비 이연', note: '단순 민감도 시안' },
          { label: '미확인·보류 항목', value: '시공사 기성 유예 약정 여부', note: '도급계약서 특약 확인 필요' },
        ],
      });
    }
    targetArtifact = 'cashflow';
    peakTurn = {
      id: `turn-peak-${Date.now() + 1}`,
      role: 'peak',
      timestamp: nowLabel,
      text: '분양 개시 지연 시의 자금 부족 민감도 및 분양가 보전 조건을 추가 조사해 우측 작업 공간 하단에 반영했습니다.',
      artifactRefs: [
        {
          artifactId: 'cashflow',
          title: '현금흐름 및 지연 리스크 추가 조사',
          subtitle: '기존 산출물 유지 · 신규 조사 섹션 추가',
          actionLabel: '리스크 보기 ↗',
          tone: 'neutral',
        },
      ],
      boundaryNote: unsupportedNotice ?? undefined,
    };
  } else if (isSiteSwitch) {
    const matched = DEMO_SITES.find(s => text.includes(s.name.replace('구역', '').replace('아파트', ''))) ?? DEMO_SITES[0];
    nextWorkspace.siteName = matched.name;
    nextWorkspace.region = matched.region;
    nextWorkspace.projectType = matched.projectType;
    nextWorkspace.stage = matched.stage;
    nextWorkspace.profileFacts[0] = { label: '사업지명', value: matched.name, source: '시연 예시 카탈로그' };
    targetArtifact = 'profile';
    peakTurn = {
      id: `turn-peak-${Date.now() + 1}`,
      role: 'peak',
      timestamp: nowLabel,
      text: `${matched.name} 기준으로 사업지 개요를 연결했습니다. 우측 작업 공간에서 사업지 기본 정보와 검토 섹션을 확인하세요.`,
      artifactRefs: [
        {
          artifactId: 'profile',
          title: `${matched.name} · 사전검토 결과`,
          subtitle: '사업지 개요 및 10개 검토 섹션',
          actionLabel: '산출물 열기 ↗',
          tone: 'neutral',
        },
      ],
      boundaryNote: unsupportedNotice ?? undefined,
    };
  } else if (unsupportedNotice) {
    peakTurn = {
      id: `turn-peak-${Date.now() + 1}`,
      role: 'peak',
      timestamp: nowLabel,
      text: unsupportedNotice,
      boundaryNote: '지원되지 않는 항목은 임의 추정하지 않으며, 기존 검토 결과와 기준안은 그대로 유지됩니다.',
    };
  } else {
    targetArtifact = 'summary';
    peakTurn = {
      id: `turn-peak-${Date.now() + 1}`,
      role: 'peak',
      timestamp: nowLabel,
      text: `요청하신 "${text}" 관점으로 핵심 확인 포인트를 정리했습니다. 우측 작업 공간의 검토 요약과 각 섹션에서 상세 수치를 확인할 수 있습니다.`,
      artifactRefs: [
        {
          artifactId: 'summary',
          title: '검토 요약 및 후속 확인',
          subtitle: '핵심 발견 사항 및 미확인 항목 목록',
          actionLabel: '요약으로 이동 ↗',
          tone: 'neutral',
        },
      ],
    };
  }

  return {
    nextSession: {
      ...session,
      turns: [...session.turns, userTurn, peakTurn],
      workspace: nextWorkspace,
    },
    targetArtifact,
  };
}
