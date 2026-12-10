"""Purpose-specific, read-only access to existing benchmark and market evidence."""
from urllib.parse import urlencode
from datetime import date, datetime

from services.market_intelligence.geographic import address_region, parse, query
from services.review_ui.construction_benchmarks import recommend_for_session


PURPOSES = frozenset({'construction_cost', 'construction_duration', 'development_scale', 'market'})


def _dates(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _dates(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_dates(item) for item in value]
    return value


def collect(view, purposes):
    """Return independent evidence sections without changing the review session."""
    result = {}
    if {'construction_cost', 'construction_duration', 'development_scale'} & purposes:
        recommendation = recommend_for_session(view)
        for purpose, key in (('construction_cost', 'cost'), ('construction_duration', 'duration')):
            if purpose in purposes:
                item = recommendation[key]
                result[purpose] = dict(evidence=item, inputs_used=recommendation['inputs_used'],
                                       unconfirmed_contract_candidates=recommendation['unconfirmed_contract_candidates'])
        if 'development_scale' in purposes:
            result['development_scale'] = dict(
                classification='insufficient_data', observations=[], sample_count=None,
                missing_fields=['scope_and_edition_matched_gfa_and_households'],
                exclusion_reasons=['Eligibility of the research sample household and GFA scope and edition has not been established.'],
                limitations=['A per-household GFA reference is not an empirically validated target prediction.'])
    if 'market' in purposes:
        project = (view.get('source') or {}).get('project_review') or {}
        vicinity = project.get('vicinity') or ''
        if isinstance(vicinity, dict):
            vicinity = vicinity.get('address') or ''
        region = address_region(vicinity)
        if not region:
            basic = (project.get('basic_information') or {}).get('fields') or {}
            region = ' '.join(filter(None, (basic.get('시도'), basic.get('시군구')))) or None
        if not region:
            result['market'] = dict(state='unsupported', reason='region_missing')
        else:
            try:
                # Defaults and source editions are owned by the P32 geographic contract.
                market = query(*parse(urlencode({'region': region})))
                result['market'] = dict(state='partial', observations=_dates(market),
                    limitations=['Regional supply candidates are not confirmed project relationships.',
                                 'Supply composition is not demand; competition is not a contract rate.',
                                 'Initial, remaining and resupply status requires a reviewed notice lineage.'])
            except Exception:
                result['market'] = dict(state='unavailable', reason='market_retrieval_failed',
                                        limitations=['Construction evidence is independent of market availability.'])
    return result
