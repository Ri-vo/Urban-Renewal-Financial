import { useEffect, useState } from 'react';

import type { ManagementState } from './management-model';
import { listManagementProjects } from '../../api';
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
        const projects = await listManagementProjects(controller.signal);
        if (!controller.signal.aborted) setManagement({ status: 'ready', projects });
      } catch (error) {
        if (!controller.signal.aborted) setManagement({
          status: error instanceof Error && error.message === 'management_unconfigured' ? 'unconfigured' : 'error',
          projects: [],
        });
      }
    })();
    return () => controller.abort();
  }, [revision]);
  return { management, reloadManagement: () => setRevision(value => value + 1) };
}
