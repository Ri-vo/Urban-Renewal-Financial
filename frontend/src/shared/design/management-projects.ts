import { useEffect, useState } from 'react';

/** Read-only management listing from #170. No synthetic projects or assumed status counts. */
export interface ManagementProject {
  id: string;
  proposalId: string;
  baselineVersion: number;
}
export type ManagementState =
  | { status: 'loading' | 'unconfigured' | 'error'; projects: ManagementProject[] }
  | { status: 'ready'; projects: ManagementProject[] };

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
        typeof proposalId !== 'string' || !proposalId ||
        typeof record.baseline_version !== 'number' ||
        !Number.isInteger(record.baseline_version) || record.baseline_version < 1) {
      throw new Error('invalid_management_identity');
    }
    if (seen.has(record.id)) throw new Error('duplicate_management_identity');
    seen.add(record.id);
    return { id: record.id, proposalId, baselineVersion: record.baseline_version };
  });
}

export function useManagementProjects() {
  const [revision, setRevision] = useState(0);
  const [management, setManagement] = useState<ManagementState>({ status: 'loading', projects: [] });
  useEffect(() => {
    const controller = new AbortController();
    setManagement({ status: 'loading', projects: [] });
    void (async () => {
      try {
        const response = await fetch('/api/management/projects', {
          method: 'GET',
          signal: controller.signal,
          headers: { Accept: 'application/json' },
        });
        if (response.status === 503) {
          if (!controller.signal.aborted) setManagement({ status: 'unconfigured', projects: [] });
          return;
        }
        if (!response.ok) throw new Error('management_request_failed');
        const projects = parseProjects(await response.json() as unknown);
        if (!controller.signal.aborted) setManagement({ status: 'ready', projects });
      } catch {
        if (!controller.signal.aborted) setManagement({ status: 'error', projects: [] });
      }
    })();
    return () => controller.abort();
  }, [revision]);
  return { management, reloadManagement: () => setRevision(value => value + 1) };
}
