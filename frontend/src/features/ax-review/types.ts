import type { BalancePeriod } from '../finance/CashFlowChart';

export type AxArtifactId =
  | 'profile'
  | 'metrics'
  | 'market'
  | 'comparables'
  | 'development'
  | 'legal'
  | 'pf'
  | 'comparison'
  | 'cashflow'
  | 'summary';

export type AxWorkspaceMode = 'closed' | 'split' | 'expanded';

export interface AxSiteOption {
  id: string;
  name: string;
  region: string;
  projectType: string;
  stage: string;
  unitsLabel: string;
  sourceLabel: string;
  isDemo: boolean;
}

export interface AxProgressStep {
  label: string;
  status: 'done' | 'pending' | 'blocked';
  note?: string;
}

export interface AxArtifactRefCard {
  artifactId: AxArtifactId;
  title: string;
  subtitle: string;
  actionLabel?: string;
  tone?: 'neutral' | 'alternative';
}

export interface AxClarification {
  question: string;
  options: { label: string; prompt: string }[];
}

export interface AxConditionChangeCard {
  title: string;
  baselineLabel: string;
  proposedLabel: string;
  deltaSummary: string;
  artifactId: AxArtifactId;
}

export interface AxPartialSummary {
  items: { label: string; value: string; note?: string }[];
  excludedNote?: string;
}

export interface AxConversationTurn {
  id: string;
  role: 'user' | 'peak';
  timestamp: string;
  text: string;
  progress?: AxProgressStep[];
  partialResult?: AxPartialSummary;
  clarification?: AxClarification;
  conditionChange?: AxConditionChangeCard;
  artifactRefs?: AxArtifactRefCard[];
  boundaryNote?: string;
}

export interface AxMetricItem {
  label: string;
  baselineValue: string;
  altValue: string;
  deltaLabel?: string;
  deltaTone?: 'positive' | 'negative' | 'neutral';
  note: string;
}

export interface AxComparableRow {
  project: string;
  region: string;
  contractor: string;
  unitCost: string;
  duration: string;
  sourceDate: string;
  addedByRefinement?: boolean;
}

export interface AxComparisonRow {
  label: string;
  baseline: string;
  alternative: string;
  delta: string;
  deltaTone?: 'positive' | 'negative' | 'neutral';
  strong?: boolean;
}

export interface AxExtraInvestigation {
  id: string;
  title: string;
  summary: string;
  rows: { label: string; value: string; note: string }[];
}

export interface AxWorkspaceSnapshot {
  siteName: string;
  region: string;
  projectType: string;
  stage: string;
  reviewTitle: string;
  isDemoData: boolean;
  baselineStatusLabel: string;
  alternativeActive: boolean;
  alternativeLabel: string;
  evidenceRefined: boolean;
  extraInvestigations: AxExtraInvestigation[];
  profileFacts: { label: string; value: string; source: string }[];
  metrics: AxMetricItem[];
  marketRange: {
    areaName: string;
    q1WonPerM2: string;
    medianWonPerM2: string;
    q3WonPerM2: string;
    assumedWonPerM2: string;
    sampleCount: string;
    complexes: { name: string; distance: string; medianPy: string; recentCount: string }[];
  };
  comparables: AxComparableRow[];
  developmentConditions: { label: string; value: string; status: string }[];
  legalEvidence: {
    statusLabel: string;
    items: { label: string; value: string; state: '확인' | '일부 확인' | '미확인' | '법적 판단 비활성' }[];
    notice: string;
  };
  pfConditions: {
    items: { label: string; value: string; note: string }[];
    excludedMetrics: string[];
  };
  comparisonRows: AxComparisonRow[];
  changedScopes: { label: string; updated: boolean }[];
  cashflowBaseline: BalancePeriod[];
  cashflowAlternative: BalancePeriod[];
  riskSensitivities: { factor: string; change: string; peakShortfall: string; note: string }[];
  summaryFindings: string[];
  summaryPending: string[];
}

export interface AxReviewSession {
  id: string;
  site: AxSiteOption | null;
  initialPrompt: string;
  createdAt: string;
  turns: AxConversationTurn[];
  followUpSuggestions: { label: string; prompt: string }[];
  workspace: AxWorkspaceSnapshot;
}
