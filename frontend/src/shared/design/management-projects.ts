import { useEffect, useState } from 'react';

import { parseProjects, type ManagementState } from './management-model';
import { managementFetch } from '../../features/project-management/live';
export { parseProjects } from './management-model';
export type { ManagementProject, ManagementState } from './management-model';

export function useManagementProjects() {
  const [revision, setRevision] = useState(0);
  const [management, setManagement] = useState<ManagementState>({ status: 'loading', projects: [] });
  useEffect(() => {
    const controller = new AbortController();
    setManagement({ status: 'loading', projects: [] });
    void (async () => {
      try {
        const response = await managementFetch('/api/management/projects', {
          method: 'GET',
          signal: controller.signal,
          headers: { Accept: 'application/json' },
        });
        if (response.status === 503) {
          const payload = await response.json().catch(() => null);
          if (!controller.signal.aborted) setManagement({
            status: payload?.error === 'management_storage_unconfigured' ? 'unconfigured' : 'error', projects: [],
          });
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
