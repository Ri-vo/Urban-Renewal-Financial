import { ApiError, createApiClient, loadProject } from '../../api';
import { requestSchema, selectable, selectionSchema, type ReviewRequest, type Session, type SourceSelection } from '../../contracts';
import { read as readManagement } from '../project-management/live';
import { sameJson } from '../project-management/finance-boundary';
import { managementAtlasReference } from '../../shared/design/management-model';

const api = createApiClient();

export interface AxSessionTarget {
  siteId: string;
  snapshot: string;
  siteVersion?: string;
  sourceVersion?: string;
  catalogId?: string;
  selection?: SourceSelection;
  request?: ReviewRequest;
  existing?: Session;
}

function matchesTarget(session: Session, target: AxSessionTarget) {
  const { view } = session;
  return view.mapping.site_id === target.siteId && view.snapshot_id === target.snapshot &&
    (target.siteVersion === undefined || target.siteVersion === view.mapping.site_version) &&
    (target.sourceVersion === undefined || target.sourceVersion === view.source.source_version);
}

export async function openAxSession(target: AxSessionTarget, recover = false): Promise<Session> {
  if (target.existing && matchesTarget(target.existing, target)) {
    try {
      const refreshed = await api.refresh(target.existing);
      const changed = refreshed.event_version !== target.existing.event_version ||
        refreshed.view.revision !== target.existing.view.revision ||
        refreshed.view.request_sequence !== target.existing.view.request_sequence;
      if ((!recover && changed) ||
          (recover && !sameJson(refreshed.view.request, target.request ?? target.existing.view.request))) {
        throw new ApiError('binding_mismatch', 409);
      }
      if (!recover || changed) return { ...refreshed, source_selection: target.existing.source_selection };
      // When the cached binding was rejected without a change, recreate it through source resolution.
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 404)) throw error;
    }
  }

  const original = target.catalogId ? await api.projectSource(target.catalogId)
    : target.selection && target.selection.source_case !== 'recorded'
      ? await api.source(target.selection.source_case)
      : await api.projectSource({ siteId: target.siteId });
  const source = target.selection?.use_fallback ? original.response.fallback : original.response;
  const record = source?.records?.find(item => item.site_id === target.siteId);
  if (original.simulated || !source || !selectable(source) || !record || source.snapshot_id !== target.snapshot ||
      (target.siteVersion && record.version !== target.siteVersion) ||
      (target.sourceVersion && source.source_version !== target.sourceVersion)) {
    throw new ApiError('binding_mismatch', 409);
  }
  const selection = selectionSchema.parse(target.selection ?? {
    source_case: 'recorded', catalog_id: source.project_review?.catalog_id, site_id: target.siteId,
    source_snapshot: target.snapshot, use_fallback: false, confirm_assumptions: true,
  });
  const created = await api.select(selection);
  try {
    if (!matchesTarget(created, target) || created.view.mapping.plan_site_id !== target.siteId ||
        created.view.mapping.site_version !== record.version || created.view.source.source_version !== source.source_version) {
      throw new ApiError('binding_mismatch', 409);
    }
    if (!target.request || sameJson(target.request, created.view.request)) return created;
    if (target.request.plan.site_id !== target.siteId || target.request.scenario.site_id !== target.siteId ||
        target.request.plan.plan_id !== created.view.request.plan.plan_id ||
        target.request.scenario.scenario_id !== created.view.request.scenario.scenario_id) {
      throw new ApiError('binding_mismatch', 409);
    }
    const restored = await api.command(created, { operation: 'restore', request: target.request });
    return { ...restored, source_selection: created.source_selection };
  } catch (error) {
    await api.delete(created).catch(() => undefined);
    throw error;
  }
}

export async function managementAxTarget(id: string, baselineVersion: number): Promise<AxSessionTarget> {
  const signal = AbortSignal.timeout(25_000);
  const project = await loadProject(id, signal);
  const reference = managementAtlasReference(project, id);
  if (!reference || project.baseline_version !== baselineVersion) throw new ApiError('binding_mismatch', 409);
  const baseline = await readManagement('/api/management/projects/' + encodeURIComponent(id) +
    '/baselines/' + baselineVersion, signal) as {
      version?: unknown; snapshot?: {request?: unknown; source_snapshot?: unknown};
    };
  const request = requestSchema.safeParse(baseline.snapshot?.request);
  if (!request.success || baseline.version !== baselineVersion ||
      baseline.snapshot?.source_snapshot !== reference.snapshot ||
      (baselineVersion === 1 && (request.data.plan.plan_id !== project.registration.plan_ref ||
        request.data.scenario.scenario_id !== project.registration.scenario_ref))) {
    throw new Error('management_review_baseline_unavailable');
  }
  return { ...reference, request: request.data };
}
