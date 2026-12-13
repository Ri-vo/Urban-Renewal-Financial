import { createDemoReviewState, createUnconnectedReviewState } from './demo-fixtures';
import type { AxReviewState, AxSiteSelection } from './types';

let demoState: AxReviewState | null = null;
let pendingState: AxReviewState | null = null;

export function startAxReview(site: AxSiteSelection | null, prompt: string): string {
  if (site?.isDemo) {
    demoState = createDemoReviewState(prompt);
    return 'demo';
  }
  pendingState = createUnconnectedReviewState(site, prompt);
  return 'pending';
}

export function startDemoAxReview(): string {
  demoState = createDemoReviewState();
  return 'demo';
}

export function resetDemoAxReview(): AxReviewState {
  demoState = createDemoReviewState();
  return demoState;
}

export function resolveAxReviewRoute(id: string | null): AxReviewState | null {
  if (id === 'demo') {
    demoState ??= createDemoReviewState();
    return demoState;
  }
  if (id === 'pending') {
    return pendingState;
  }
  return null;
}

export function saveAxReviewState(next: AxReviewState) {
  if (next.kind === 'demo') demoState = next;
  else pendingState = next;
}
