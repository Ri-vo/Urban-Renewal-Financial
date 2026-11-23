import { ApiError, LatestRequest, createApiClient } from './api';
import type { RatioDiagnostic, RatioEvidenceInput, Session } from './contracts';

export type RatioSelection = { session: Session; evidence: RatioEvidenceInput };
export type RatioDiagnosticState =
  | { state: 'unavailable'; reason: 'missing_evidence' | 'unsupported_operation' }
  | { state: 'loading'; selection: RatioSelection }
  | { state: 'success'; selection: RatioSelection; result: RatioDiagnostic }
  | { state: 'error'; selection: RatioSelection; error: ApiError | { kind: 'unexpected' } };

type Client = Pick<ReturnType<typeof createApiClient>, 'diagnoseRatio'>;

// Call select synchronously on every site, snapshot, notice or evidence change.
export function createRatioDiagnosticState(publish: (state: RatioDiagnosticState) => void,
  client: Client = createApiClient()) {
  const latest = new LatestRequest();
  let generation = 0;
  return {
    unavailable(reason: 'missing_evidence' | 'unsupported_operation') {
      generation++;
      latest.invalidate();
      publish({ state: 'unavailable', reason });
    },
    select(selection: RatioSelection) {
      const current = ++generation;
      // Remove the previous result before starting a request, even for the same site.
      latest.invalidate();
      publish({ state: 'loading', selection });
      if (generation !== current) return Promise.resolve();
      return latest.run(signal => client.diagnoseRatio(selection.session, selection.evidence, signal), outcome => {
        if ('value' in outcome) publish({ state: 'success', selection, result: outcome.value });
        else publish({ state: 'error', selection, error: outcome.error instanceof ApiError
          ? outcome.error : { kind: 'unexpected' } });
      });
    },
    dispose() { generation++; latest.invalidate(); },
  };
}
