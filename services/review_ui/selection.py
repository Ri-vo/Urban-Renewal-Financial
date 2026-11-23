"""Explicit recorded/mock Site selection into assumed Plan/Finance; no observed-money promotion."""
from copy import deepcopy
from domain.finance.dev1_model import ContractError
from services.data_adapter.service import digest
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.pipeline import Pipeline, ScreeningSnapshotChanged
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
    notices = selected.get('legal_notice_evidence')
    if notices and (notices['site_id'], notices['site_version'], notices['source_version'], notices['source_snapshot']) != (
            matches[0]['site_id'], matches[0]['version'], source['source_version'], source['snapshot_id']):
        selected.pop('legal_notice_evidence')
    context={**deepcopy(body),'selected_mode':source['mode'],
             'original_state':original['state'],'mapping_verified':False}
    return selected,context


def build_selected(source, *, origin=None):
    template=build_pipeline('gocheok_hold' if source['mode']=='recorded' else 'synthetic',calculate=False)
    v=template.view();r=deepcopy(v['request']);site=source['records'][0]
    # Only identity is adopted. Quantities, unit counts, prices and financing stay assumed.
    r['plan']['site_id']=r['scenario']['site_id']=site['site_id']
    r['plan']['source_version']='assumed-plan@'+source['source_version']
    if origin is not None:
        transfer_assumptions(origin, r)
        context = digest(dict(site_id=site['site_id'], snapshot_id=source['snapshot_id']))
        r['plan']['plan_id'] = r['scenario']['plan_id'] = 'rebound-plan-' + context
        r['scenario']['scenario_id'] = 'rebound-finance-' + context
    mapping=dict(site_id=site['site_id'],site_version=site['version'],snapshot_id=source['snapshot_id'],
        plan_site_id=r['plan']['site_id'],basis='User explicitly selected this source Site; all model quantities and finance remain unverified assumptions.')
    if origin is not None:
        mapping['basis'] += ' Four values were carried over from the confirmed synthetic Finance inputs.'
    p=Pipeline(source,r,mapping,template.screening_service)
    sm=deepcopy(v['screening_mapping'])
    sm.update(source_site_id=site['site_id'],source_site_version=site['version'],
        source_snapshot=source['snapshot_id'],plan_site_id=r['plan']['site_id'],plan_version=r['plan']['version'],
        basis='Explicit source Site to assumed Plan; no verified cadastral/financial association or legal approval.')
    p.attach_screening(p.revision,v['screening_input'],v['rule_id'],sm)
    return p


def transfer_assumptions(origin, target):
    """Copy values only, keeping the target's assumed evidence and model defaults."""
    plan, scenario = origin['plan'], origin['scenario']
    price_rows = scenario['price_rows']
    rate = origin['finance']['loan']['annual_rate_bps']
    evidence = origin['budget']['base_evidence']
    target_evidence = target['budget']['base_evidence']
    construction_scope = origin['semantic_scope']['cost_finance']['construction']
    if (plan['site_id'] != 'synthetic' or plan['evidence_status'] != 'assumed'
            or plan['area_unit'] != target['plan']['area_unit']
            or plan['construction_basis'] != target['plan']['construction_basis']
            or scenario['currency'] != target['scenario']['currency']
            or len(price_rows) != 1
            or price_rows[0]['type_id'] != target['scenario']['price_rows'][0]['type_id']
            or not isinstance(rate, dict) or rate.get('status') != 'assumed'
            or rate.get('unit') != 'bps_per_year'
            or construction_scope.get('includes_finance') is not False
            or construction_scope.get('periods') != scenario['periods']
            or construction_scope.get('vat_basis') != evidence['construction']['vat_basis']
            or any(evidence[key]['status'] != 'assumed'
                   or evidence[key]['vat_basis'] != target_evidence[key]['vat_basis']
                   for key in ('general_sale', 'construction'))):
        raise SessionError('rebind_incompatible_assumptions', 422)
    price = price_rows[0]['price_krw']
    cost = scenario['construction_rate_krw_m2']
    interest = rate.get('value')
    footprint = plan['areas']['building_footprint_m2']
    if any(value is None for value in (price, cost, interest, footprint)):
        raise SessionError('rebind_incompatible_assumptions', 422)
    target['scenario']['price_rows'][0]['price_krw'] = price
    target['scenario']['construction_rate_krw_m2'] = cost
    note = 'Carried over from the confirmed synthetic Finance inputs as an assumption.'
    for key in ('general_sale', 'construction'):
        target_evidence[key].update(source_ref='confirmed-synthetic-finance', note=note)
    target['finance']['loan']['annual_rate_bps'].update(value=interest, note=note)
    target['plan']['areas']['building_footprint_m2'] = footprint


def build_rebound(source, origin):
    # The current Review inspection catalog exposes dated Recorded candidates and
    # fictional Mock Sites. Only the former can represent a real candidate.
    if source['mode'] != 'recorded':
        raise SessionError('rebind_recorded_site_required', 409)
    try:
        pipeline = build_selected(source, origin=origin)
    except SessionError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise SessionError('rebind_incompatible_assumptions', 422) from error
    try:
        reply = Pipeline.execute(pipeline.begin(), pipeline.screening_service)
    except (ContractError, ScreeningSnapshotChanged) as error:
        raise SessionError('rebind_calculation_failed', 422) from error
    if not pipeline.accept(reply) or pipeline.current['status'] != 'calculated':
        raise SessionError('rebind_calculation_failed', 422)
    return pipeline
