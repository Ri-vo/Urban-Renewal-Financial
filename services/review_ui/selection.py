"""Explicit recorded/mock Site selection into assumed Plan/Finance; no observed-money promotion."""
from copy import deepcopy
from services.x1_consumer.api import build_pipeline
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionError
from .sources import inspect

FIELDS={'source_case','source_snapshot','site_id','use_fallback','confirm_assumptions'}


def select_source(body):
    if (not isinstance(body,dict) or set(body)!=FIELDS or body['confirm_assumptions'] is not True
            or type(body['use_fallback']) is not bool or not isinstance(body['source_case'],str)
            or not isinstance(body['site_id'],str) or not isinstance(body['source_snapshot'],str)):
        raise SessionError('explicit_assumed_mapping_required')
    try:inspection=inspect(body['source_case'])
    except ValueError:raise SessionError('invalid_source_case') from None
    original=inspection['response']
    source=original.get('fallback') if body['use_fallback'] else original
    if not source or source['state'] not in ('ready','partial','missing_fields'):
        raise SessionError('source_not_selectable',409)
    if source['snapshot_id']!=body['source_snapshot']:
        raise SessionError('source_snapshot_changed',409)
    matches=[s for s in source['records'] or [] if s['site_id']==body['site_id']]
    if len(matches)!=1:raise SessionError('selected_site_not_found',409)
    # Filter to one selected Site, but preserve the original response snapshot identity.
    selected=deepcopy(source);selected['records']=deepcopy(matches)
    context={**deepcopy(body),'selected_mode':source['mode'],
             'original_state':original['state'],'mapping_verified':False}
    return selected,context


def build_selected(source):
    template=build_pipeline('gocheok_hold' if source['mode']=='recorded' else 'synthetic',calculate=False)
    v=template.view();r=deepcopy(v['request']);site=source['records'][0]
    # Only identity is adopted. Quantities, unit counts, prices and financing stay assumed.
    r['plan']['site_id']=r['scenario']['site_id']=site['site_id']
    r['plan']['source_version']='assumed-plan@'+source['source_version']
    mapping=dict(site_id=site['site_id'],site_version=site['version'],snapshot_id=source['snapshot_id'],
        plan_site_id=r['plan']['site_id'],basis='User explicitly selected this source Site; all model quantities and finance remain unverified assumptions.')
    p=Pipeline(source,r,mapping,template.screening_service)
    sm=deepcopy(v['screening_mapping'])
    sm.update(source_site_id=site['site_id'],source_site_version=site['version'],
        source_snapshot=source['snapshot_id'],plan_site_id=r['plan']['site_id'],plan_version=r['plan']['version'],
        basis='Explicit source Site to assumed Plan; no verified cadastral/financial association or legal approval.')
    p.attach_screening(p.revision,v['screening_input'],v['rule_id'],sm)
    return p
