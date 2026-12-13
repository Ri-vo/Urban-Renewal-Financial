import { createInitialSession, DEMO_SITES } from './demo-fixtures';
import type { AxReviewSession, AxSiteOption } from './types';

const sessions = new Map<string, AxReviewSession>();
let latestId: string | null = null;
let sequence = 0;

export function createAxReviewSession(site: AxSiteOption | null, prompt: string): AxReviewSession {
  sequence += 1;
  const slug = site ? site.id : 'review';
  const id = `${slug}-${sequence}`;
  const session = createInitialSession(id, site, prompt);
  sessions.set(id, session);
  latestId = id;
  return session;
}

export function getOrHydrateAxReviewSession(id: string | null): AxReviewSession {
  if (id && sessions.has(id)) {
    latestId = id;
    return sessions.get(id)!;
  }
  // Support direct visit to a representative URL like #/ax/review/sample-gocheok4 for design inspection.
  const targetId = id ?? latestId ?? 'sample-gocheok4';
  if (sessions.has(targetId)) {
    return sessions.get(targetId)!;
  }
  const matchedSite =
    DEMO_SITES.find(site => targetId.includes(site.id)) ?? DEMO_SITES[0];
  const hydrated = createInitialSession(
    targetId,
    matchedSite,
    `${matchedSite.name}의 최근 도급 사례와 분양시장, 수주 조건을 검토해 줘.`,
  );
  sessions.set(targetId, hydrated);
  latestId = targetId;
  return hydrated;
}

export function saveAxReviewSession(session: AxReviewSession) {
  sessions.set(session.id, session);
  latestId = session.id;
}

export function getLatestAxReviewSession(): AxReviewSession | null {
  return latestId ? sessions.get(latestId) ?? null : null;
}
