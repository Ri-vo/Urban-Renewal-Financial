import { useState } from 'react';
import type { createApiClient } from '../../api';
import { PfEvidenceSearch } from '../finance/PfEvidenceSearch';
import { RetainedConstructionEvidence } from '../finance/RetainedConstructionEvidence';

export function AtlasDisclosureSearch({ api, onClose }: {
  api: ReturnType<typeof createApiClient>;
  onClose: () => void;
}) {
  const [kind, setKind] = useState<'pf' | 'contract'>('pf');
  return <section aria-label="공시 검색">
    <div className="atlas-evidence-toolbar">
      <div className="atlas-segment" role="group" aria-label="공시 종류">
        <button type="button" aria-pressed={kind === 'pf'} onClick={() => setKind('pf')}>PF</button>
        <button type="button" aria-pressed={kind === 'contract'} onClick={() => setKind('contract')}>시공·도급</button>
      </div>
      <button type="button" className="cv-link-button atlas-evidence-close" aria-label="공시 검색 닫기" onClick={onClose}>×</button>
    </div>
    <div hidden={kind !== 'pf'}><PfEvidenceSearch api={api} readOnly inline showSearchExample showObservationPeriod={false} /></div>
    <div hidden={kind !== 'contract'}><RetainedConstructionEvidence search={api.retainedContracts} inline showSearchExample /></div>
  </section>;
}
