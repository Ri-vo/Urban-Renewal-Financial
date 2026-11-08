"""P9 projection of existing X1 evidence; no new identity, legal or finance engine."""
from copy import deepcopy
from .finance_safety import finance_safety

VERSION = 'x1-claim-boundary-1'
AXES = ('catalog', 'official_identity', 'spatial', 'administrative_edition',
        'legal_applicability', 'finance_input', 'scenario')


def claim_boundary(view):
    source = view['source']
    fields = [dict(field=k, **deepcopy(v['evidence']))
              for row in (source['records'] or []) for k, v in row['fields'].items()]
    dates = sorted({e['reference_date'] for e in fields if e.get('reference_date')})
    # These references support source observations only, never an official crosswalk.
    def item(state, reason, scope, action, evidence=()):
        evidence = list(evidence)
        return dict(state=state, reason=reason, source=evidence,
                    as_of=sorted({e['reference_date'] for e in evidence if e.get('reference_date')}),
                    scope=scope, next_action=action)
    state = source['state']
    available = state in ('ready', 'partial', 'missing_fields') and bool(source['records'])
    source_reason = ('catalogued_snapshot' if available else
                     'filter_empty' if state == 'empty' else state)
    result = view.get('result') if view['calculation_state'] == 'current' else None
    finance_reason = ('scenario_only' if result and result['status'] == 'calculated' else
                      'not_calculable' if result and result['status'] == 'blocked_missing_inputs' else
                      view['calculation_state'])
    finance_action = finance_safety(view)['next_action']
    catalog_action = {
        'empty': 'Change or clear search filters; this is a successful zero-result response',
        'auth_error': 'Restore source authorization, then retry; explicitly select a dated Recorded source if permitted',
        'stale': 'Inspect original source dates and refresh the snapshot; do not claim current coverage',
        'version_changed': 'Refresh the changed source snapshot and reselect the current version',
        'unsupported': 'Inspect provider support and coverage limitations; do not infer zero candidates',
    }.get(state, 'Inspect source/date; retry or explicitly select a dated fallback')
    if state == 'empty' and 'stale' in source['freshness'].values():
        catalog_action = 'Refresh the snapshot before relying on the recorded zero-result response'
    elif available:
        catalog_action = 'Review candidate evidence, dates and coverage before choosing the next task'
        if source['mode'] == 'recorded':
            catalog_action = 'Review the dated Recorded evidence and its coverage before choosing the next task'
    axes = {
        'catalog': item('limited' if available else 'unknown', source_reason,
                        'Dated source catalog; current participation opportunity not assessed',
                        catalog_action, fields),
        'official_identity': item('unknown', 'official_crosswalk_unverified',
                        'Catalog/source-local IDs only; no official project-to-HUB join',
                        'Obtain authoritative project/notice-to-permit crosswalk'),
        'spatial': item('unknown', 'official_boundary_unverified',
                        'No verified project polygon, full PNU set or legal site area',
                        'Inspect dated official boundary; separate assumptions may continue'),
        'administrative_edition': item('unknown', 'version_unverified',
                        'Address/date/partial-area agreement does not establish controlling edition',
                        'Obtain the applicable approval/amendment and authoritative linkage'),
        'legal_applicability': item('blocked', 'needs_expert',
                        'Actual legal suitability not assessed; Rule OFF; legal threshold null',
                        'Confirm legal definitions, edition, exceptions and independent reference'),
        'finance_input': item('limited' if finance_reason == 'scenario_only' else 'unknown',
                        finance_reason, 'Explicit scenario budget and modeled horizon only',
                        finance_action),
        'scenario': item('limited' if finance_reason == 'scenario_only' else 'blocked',
                        finance_reason, 'Same-Site version-bound scenario; no actual PF approval',
                        ('Compare only compatible current runs within the declared scope'
                         if finance_reason == 'scenario_only' else finance_action)),
    }
    return dict(version=VERSION, source_snapshot=view['snapshot_id'],
                plan_version=view['request']['plan']['version'], axes=axes,
                source_state=state, mode=source['mode'],
                retrieved_at=source.get('retrieved_at'), reference_dates=dates,
                usage_rights='unverified', limitations=deepcopy(source.get('limitations', [])),
                legal_rule_active=False, legal_threshold=None,
                missing_inputs=deepcopy(result.get('missing_inputs', [])) if result else [])
