"""Explicit schedule events and the bridge maturity condition."""

EVENTS = ('bridge_maturity', 'first_pf_expected_draw')


def schedule_view(project):
    schedule = project.get('pf_schedule', {})
    maturity, expected_draw = (schedule.get(event) for event in EVENTS)
    if maturity is None or expected_draw is None:
        status = 'undetermined'
        reason = (
            'both_dates_missing' if maturity is None and expected_draw is None
            else 'bridge_maturity_missing' if maturity is None
            else 'first_pf_expected_draw_missing'
        )
    elif expected_draw > maturity:
        status, reason = 'review_required', 'expected_draw_after_bridge_maturity'
    else:
        status = 'condition_not_met'
        reason = (
            'expected_draw_on_bridge_maturity' if expected_draw == maturity
            else 'expected_draw_before_bridge_maturity'
        )
    return dict(
        project_id=project['id'], forecast_version=project['forecast_version'],
        bridge_maturity=maturity, first_pf_expected_draw=expected_draw,
        status=status, reason=reason, change_id=schedule.get('change_id'),
        risk_id=schedule.get('risk_id'),
    )
