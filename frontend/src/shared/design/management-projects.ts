import { useEffect, useState } from 'react';

import { parseProjects, type ManagementState } from './management-model';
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
