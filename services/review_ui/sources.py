"""Offline B1 source inspection. Failure cases are explicit UI fixtures, never live claims."""
from copy import deepcopy
from services.data_adapter.service import DataService, VERSION, digest
from services.x1_consumer.session import source_view
from .legal_notices import attach_legal_notices

CASES=('mock','recorded','empty','auth_error','timeout','source_failure','stale','version_changed')


def inspect(case):
    if case not in CASES:
        raise ValueError('invalid_source_case')
    service=DataService(now='2026-11-06T00:00:00+00:00')
    response=service.query('sites',mode='recorded' if case=='recorded' else 'mock')
    if case == 'recorded':
        attach_legal_notices(response)
    simulated=case not in ('mock','recorded')
    if simulated:
        response=deepcopy(response)
        response.update(state=case,mode='mock')
        response['limitations'].append('Simulated UI boundary fixture; no live request was made.')
        if case=='empty':
            response.update(records=[],total_count=0)
        elif case not in ('stale',):
            response['records']=None
        if case=='stale':response['freshness']['retrieval']='stale'
        if case in ('auth_error','timeout','source_failure'):
            # Explicit candidate, not automatic selection or promotion of the failed source.
            response['fallback']=service.query('sites',mode='recorded')
        response.pop('snapshot_id',None)
        response['snapshot_id']=digest(response)
        if response.get('fallback'):
            attach_legal_notices(response['fallback'])
    return dict(contract_version='review-source-1',fixture_case=case,simulated=simulated,
                response=response,view=source_view(response),financial_mapping_verified=False)
