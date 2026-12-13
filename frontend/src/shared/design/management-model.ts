export const pages = ['landing', 'home', 'proposals', 'atlas', 'screening', 'spatial', 'finance', 'reverse', 'decision', 'manage', 'ax-review'] as const;
export type WorkspacePage = typeof pages[number];
export function axReviewIdFromHash(hash: string): string | null {
  return /^#\/ax\/review\/([A-Za-z0-9_-]{1,128})$/.exec(hash)?.[1] ?? null;
}
export function managementIdFromHash(hash: string): string | null {
  return /^#\/(?:manage|management)\/([A-Za-z0-9-]{1,128})$/.exec(hash)?.[1] ?? null;
}
/** Management Atlas is a read-only reference to the recorded registration.
 * Never substitute a plan ID, synthetic point or unbound current selection. */
export function managementAtlasProjectIdFromHash(hash: string): string | null {
  return /^#\/atlas\/management\/([a-f0-9]{32})$/.exec(hash)?.[1] ?? null;
}
function record(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : null;
}
export function managementAtlasReference(project: unknown, expectedId: string) {
  const p = record(project), reg = record(p?.registration), site = record(reg?.site);
  const source = record(reg?.source_snapshot), evidence = record(record(reg?.provenance)?.judgment_evidence);
  if (!/^[a-f0-9]{32}$/.test(expectedId) || p?.id !== expectedId || !site || !source || !evidence ||
      (evidence.mode !== 'recorded' && evidence.mode !== 'live') ||
      typeof site.id !== 'string' || !site.id.trim() || site.id === 'synthetic' ||
      evidence.siteId !== site.id || typeof evidence.siteVersion !== 'string' || !evidence.siteVersion.trim() ||
      typeof source.source_version !== 'string' || !source.source_version.trim() || evidence.sourceVersion !== source.source_version ||
      typeof source.snapshot_id !== 'string' || !/^[a-f0-9]{64}$/.test(source.snapshot_id) || evidence.snapshot !== source.snapshot_id) return null;
  return { siteId: site.id, siteVersion: evidence.siteVersion, sourceVersion: source.source_version, snapshot: source.snapshot_id };
}

export function pageFromHash(hash: string): WorkspacePage | null {
  if (/^#\/decision\/policy\/[a-f0-9]{32}$/.test(hash)) return 'decision';
  if (hash === '#/ax/review' || axReviewIdFromHash(hash)) return 'ax-review';
  if (proposalIdFromHash(hash)) return 'proposals';
  if (managementAtlasProjectIdFromHash(hash)) return 'atlas';
  if (managementIdFromHash(hash) || hash === '#/management') return 'manage';
  if (!hash || hash === '#/') return 'landing';
  const candidate = hash.replace(/^#\//, '');
  return pages.find(page => page === candidate) ?? null;
}

export function proposalIdFromHash(hash: string): string | null {
  return /^#\/home\/proposal\/([A-Za-z0-9-]{1,128})$/.exec(hash)?.[1] ?? null;
}

export interface ManagementProject {
  id: string;
  proposalId: string;
  name: string;
  pendingChanges: number | null;
  baselineVersion: number;
}
export type ManagementState =
  | { status: 'loading' | 'unconfigured' | 'error'; projects: ManagementProject[] }
  | { status: 'ready'; projects: ManagementProject[] };

function recordSite(site: unknown) {
  const value = record(site);
  if (typeof value?.name === 'string' && value.name.trim()) return value.name;
  return null;
}

export function parseProjects(value: unknown): ManagementProject[] {
  if (!Array.isArray(value)) throw new Error('invalid_management_list');
  const seen = new Set<string>();
  return value.map((item: unknown) => {
    if (!item || typeof item !== 'object') throw new Error('invalid_management_project');
    const record = item as Record<string, unknown>;
    const registration = record.registration;
    if (!registration || typeof registration !== 'object') throw new Error('invalid_management_registration');
    const proposalId = (registration as Record<string, unknown>).proposal_id;
    if (typeof record.id !== 'string' || !/^[A-Za-z0-9-]{1,128}$/.test(record.id) ||
        typeof proposalId !== 'string' || !proposalId.trim() ||
        typeof record.baseline_version !== 'number' ||
        !Number.isSafeInteger(record.baseline_version) || record.baseline_version < 1) {
      throw new Error('invalid_management_identity');
    }
    if (seen.has(record.id)) throw new Error('duplicate_management_identity');
    seen.add(record.id);
    const site = (registration as Record<string, unknown>).site;
    const identity = recordSite(site);
    const pending = record.pending_change_count;
    return { id: record.id, proposalId, baselineVersion: record.baseline_version, name: identity ?? '사업지명 미확인',
      pendingChanges: typeof pending === 'number' && Number.isSafeInteger(pending) && pending >= 0 ? pending : null };
  });
}

function validDay(value: string | null): value is string {
  if (!value || !/^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])$/.test(value) || value.startsWith('0000-')) return false;
  const date = new Date(value + 'T00:00:00Z');
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0,10) === value;
}

/** Date markers, not inferred durations. At most 14 months in the approved chart. */
export function timeline(dates: readonly (string | null)[]) {
  const valid = dates.filter(validDay).sort();
  if (!valid.length) return [] as string[];
  const year = Number(valid[0].slice(0,4)), month = Number(valid[0].slice(5,7))-1;
  return Array.from({length:14}, (_,i) => String(year+Math.floor((month+i)/12)).padStart(4,'0')+'-'+String((month+i)%12+1).padStart(2,'0'));
}
export function actualLabel(status: string, value: number | null) {
  return status === 'confirmed' && value !== null && Number.isSafeInteger(value) && value >= 0
    ? value.toLocaleString('ko-KR') + '원'
    : status === 'missing' ? '미입력' : status === 'unsupported' ? '미지원' : '미확인';
}

/** Keyboard navigation for the three management tabs; unknown keys retain native behavior. */
export function nextManagementTab(current: number, key: string): number | null {
  if (!Number.isInteger(current) || current < 0 || current > 2) return null;
  switch (key) {
    case 'ArrowRight': return (current + 1) % 3;
    case 'ArrowLeft': return (current + 2) % 3;
    case 'Home': return 0;
    case 'End': return 2;
    default: return null;
  }
}
