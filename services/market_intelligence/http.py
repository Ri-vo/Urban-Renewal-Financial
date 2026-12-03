"""Read-only Review UI contract for a reviewed market evidence snapshot."""
from decimal import Decimal
import re
from urllib.parse import parse_qs

from services.x1_consumer.claims import IDENTITY_VALUES, project_binding, selected_project
from services.x1_consumer.sessions import SessionError

from .analysis import (FILTER_KEYS, InvalidComparableSelection, evidence_version,
                       market_analysis, parse_filters)
from .housing_price import convert_indicative
from .snapshot import SCHEMA_VERSION
from .repository import get_sites

PUBLIC_ENTRY_KEYS = ('site', 'indicators', 'finance')
QUERY_KEYS = FILTER_KEYS | {'site', 'area_m2', 'session_id', 'scenario_id', 'event_version', 'evidence_version'}


def resolve_product_site(sites, envelope, scenario_id, requested_site=None, *, allow_reference=False):
    view = envelope['view']
    if view['request']['scenario']['scenario_id'] != scenario_id:
        raise SessionError('market_scenario_changed', 409)
    mapping = view.get('mapping') or {}
    context = {'session_id': envelope['session_id'], 'scenario_id': scenario_id, 'event_version': envelope['event_version']}
    identity = view.get('claim_boundary', {}).get('verified_site_identity')
    if not identity or any(not identity.get(key) for key in IDENTITY_VALUES):
        project = selected_project(view) if allow_reference and project_binding(view) else None
        if project:
            site = project['key']
            entry = sites.get(site, {})
            # Historical P32 official_ref uses the Seoul provider namespace.
            # An exact retained review key and provider identifier are both required.
            if (isinstance(entry, dict) and project['official_project_id']
                    and entry.get('site', {}).get('official_ref') == ['seoul_cleanup', project['official_project_id']]):
                if requested_site is not None and requested_site != site:
                    raise SessionError('market_site_changed', 409)
                return site, {**context, 'scope': 'reviewed_project_reference',
                              'site_id': mapping['site_id'], 'site_version': mapping['site_version'],
                              'source_snapshot': view['snapshot_id'], 'source_version': view['source']['source_version']}
        raise SessionError('market_site_binding_unverified', 409)
    expected = {key: identity[key] for key in IDENTITY_VALUES}
    matches = [key for key, entry in sites.items() if isinstance(entry, dict)
               and entry.get('verified_product_identity') == expected
               and (entry.get('site', {}).get('official_ref') or [None])[-1] == identity['official_site_id']]
    if len(matches) != 1:
        raise SessionError('market_site_binding_unverified', 409)
    site, = matches
    if requested_site is not None and site != requested_site:
        raise SessionError('market_site_changed', 409)
    return site, {**context, **{key: identity[key] for key in
                             ('site_id', 'site_version', 'source_snapshot', 'source_version')}}


def _parse(query):
    params = parse_qs(query, keep_blank_values=True, max_num_fields=len(QUERY_KEYS), errors='strict')
    if set(params) - QUERY_KEYS or any(len(items) != 1 or not items[0] for items in params.values()):
        raise ValueError('invalid market query')
    args = {key: items[0] for key, items in params.items()}
    site, session, scenario = (args.get(key) for key in ('site', 'session_id', 'scenario_id'))
    if ((site is None and session is None) or (session is None) != (scenario is None)
            or site is not None and not re.fullmatch(r'[a-z0-9_]{1,64}', site)
            or session is not None and (not re.fullmatch(r'[a-f0-9]{32}', session)
                                        or not re.fullmatch(r'[^\r\n]{1,128}', scenario))):
        raise ValueError('invalid market context')
    event = args.get('event_version')
    if event is not None and (session is None or not re.fullmatch(r'[0-9]{1,12}', event)):
        raise ValueError('invalid event version')
    version = args.get('evidence_version')
    if version is not None and not re.fullmatch(r'[a-f0-9]{64}', version):
        raise ValueError('invalid evidence version')
    area = args.get('area_m2')
    if area is not None:
        if not re.fullmatch(r'[0-9]{1,3}(?:\.[0-9]{1,4})?', area):
            raise ValueError('invalid hypothetical area')
        area = Decimal(area)
        if not 10 <= area <= 500:
            raise ValueError('hypothetical area is outside the supported range')
    filters = parse_filters(args) if session or set(args) & FILTER_KEYS else None
    return site, session, scenario, event, version, area, filters


def dispatch(handler, query):
    try:
        handler.check_origin()
        site, session, scenario, event, expected_version, area, filters = _parse(query)
        # Resolve a session in the authenticated user's store before loading
        # reference data. Missing/foreign IDs cannot trigger a snapshot lookup.
        envelope = handler.store().get(session) if session else None
        sites = get_sites()
        if sites is None:
            raise SessionError('market_snapshot_unavailable', 503)
        binding = None
        if envelope is not None:
            if event is not None and int(event) != envelope['event_version']:
                raise SessionError('market_scenario_changed', 409)
            site, binding = resolve_product_site(sites, envelope, scenario, requested_site=site, allow_reference=True)
        if site not in sites:
            raise SessionError('unknown_market_site', 404)
        entry = sites[site]
        if not isinstance(entry, dict) or not isinstance(entry.get('indicators'), dict):
            raise SessionError('market_snapshot_unavailable', 503)
        version = evidence_version(entry)
        if expected_version is not None and expected_version != version:
            raise SessionError('market_evidence_changed', 409)
        result = {key: entry[key] for key in PUBLIC_ENTRY_KEYS if key in entry}
        if area is not None:
            indicators = result['indicators']
            market = indicators.get('resale_market') or {}
            housing = market.get('exploratory_housing_prices') or {}
            hypothetical = convert_indicative(housing.get('indicative_basis'), area, hypothetical=True)
            result['indicators'] = {**indicators, 'resale_market': {
                **market, 'hypothetical_housing_price': hypothetical,
            }}
        if filters:
            try:
                result['analysis'] = market_analysis(entry, filters, version)
            except InvalidComparableSelection:
                raise SessionError('market_comparable_selection_out_of_scope', 400) from None
            except (KeyError, ValueError, TypeError, ArithmeticError):
                raise SessionError('market_snapshot_unavailable', 503) from None
        if envelope is not None:
            if handler.store().get(session)['event_version'] != envelope['event_version']:
                raise SessionError('market_scenario_changed', 409)
            result['binding'] = binding
        return handler.respond(200, {**result, 'schema_version': SCHEMA_VERSION})
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except ValueError:
        return handler.respond(400, {'error': 'invalid_market_site_query'})
