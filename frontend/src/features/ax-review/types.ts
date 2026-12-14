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

export type AxDemoActionId = 'evidence_refinement' | 'alternative' | 'extra_investigation';

export interface AxSiteSelection {
  address?: string;
  id: string;
  name: string;
  subtitle: string;
  isDemo: boolean;
}

export interface AxArtifactRefCard {
  artifactId: string;
  title: string;
  subtitle: string;
  actionLabel?: string;
  tone?: 'neutral' | 'alternative';
}

export interface AxConversationTurn {
  id: string;
  role: 'user' | 'peak';
  text: string;
  progress?: { label: string; status: 'done' | 'blocked'; note?: string }[];
  partialItems?: { label: string; value: string; note?: string }[];
  excludedNote?: string;
  artifactRefs?: AxArtifactRefCard[];
  boundaryNote?: string;
  followUps?: { label: string; prompt: string }[];
}

export type AxReportChange = { id: string; label: string; status: 'updated' | 'unchanged' | 'stale' };

export interface AxWorkspaceSnapshot {
  siteName: string;
  region: string;
  baselineStatusLabel: string;
  alternativeActive: boolean;
  evidenceRefined: boolean;
  extraInvestigationAdded: boolean;
  profileFacts: { label: string; value: string; source: string }[];
  metrics: {
    label: string;
    baselineValue: string;
    altValue: string;
    deltaLabel: string;
    deltaTone: 'positive' | 'negative';
    note: string;
  }[];
  marketRange: {
    areaName: string;
    q1WonPerM2: string;
    medianWonPerM2: string;
    q3WonPerM2: string;
    assumedWonPerM2: string;
    sampleCount: string;
    complexes: { name: string; distance: string; medianPy: string; recentCount: string }[];
  };
  comparables: {
    project: string;
    region: string;
    contractor: string;
    unitCost: string;
    duration: string;
    sourceDate: string;
    addedByRefinement?: boolean;
  }[];
  developmentConditions: { label: string; value: string; status: string }[];
  legalEvidence: {
    statusLabel: string;
    notice: string;
    items: { label: string; value: string; state: string; tone: 'brown' | 'sand' | 'neutral' }[];
  };
  pfConditions: {
    items: { label: string; value: string; note: string }[];
    excludedMetrics: string[];
  };
  comparisonRows: {
    label: string;
    baseline: string;
    alternative: string;
    delta: string;
    deltaTone: 'positive' | 'negative';
    strong?: boolean;
  }[];
  changedScopes: { label: string; updated: boolean }[];
  cashflowBaseline: BalancePeriod[];
  cashflowAlternative: BalancePeriod[];
  riskSensitivities: { factor: string; change: string; peakShortfall: string; note: string }[];
  extraInvestigation: {
    title: string;
    summary: string;
    rows: { label: string; value: string; status: string }[];
  };
  summaryFindings: string[];
  summaryPending: string[];
}

export interface AxReviewState {
  kind: 'demo' | 'live';
  id: string;
  site: AxSiteSelection | null;
  initialPrompt: string;
  turns: AxConversationTurn[];
  workspace: AxWorkspaceSnapshot | null;
}
