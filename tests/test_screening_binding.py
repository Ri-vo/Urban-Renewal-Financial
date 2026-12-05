from unittest.mock import patch

import pytest

from services.screening_adapter import service as adapter
from services.x1_consumer.api import build_pipeline
from services.x1_consumer.pipeline import Pipeline, ScreeningSnapshotChanged


def test_pipeline_evaluates_twice_and_acceptance_recomputes_forged_numbers():
    pipeline = build_pipeline('synthetic', calculate=False)
    original = adapter.evaluate
    with patch.object(adapter, 'evaluate', wraps=original) as evaluate:
        ticket = pipeline.begin()
        assert evaluate.call_count == 0
        reply = Pipeline.execute(ticket, pipeline.screening_service)
        assert evaluate.call_count == 1
        reply['screening']['result']['observed_value'] = '999'
        reply['screening']['result']['outcome'] = 'precheck_fail'
        assert pipeline.accept(reply)
        assert evaluate.call_count == 2
    assert pipeline.screening_result['result']['observed_value'] == '29.9900'
    assert pipeline.screening_result['state'] == 'precheck_pass'
    assert pipeline.view()['result']['closing_cash'] == 522


def test_binding_matches_existing_envelope_and_observes_equal_version_mutation():
    pipeline = build_pipeline('synthetic', calculate=False)
    service, payload = pipeline.screening_service, pipeline.screening_input
    expected = service.evaluate(payload, pipeline.rule_id)['binding']
    assert service.snapshot_binding(payload, pipeline.rule_id) == expected
    ticket = pipeline.begin()
    key = (payload['site_id'], pipeline.rule_id)
    service._rules[key]['threshold_percent'] = '1'
    assert service.snapshot_binding(payload, pipeline.rule_id) != expected
    with pytest.raises(ScreeningSnapshotChanged):
        Pipeline.execute(ticket, service)


@pytest.mark.parametrize('payload', [{}, {'site_id': 'unsupported'}, {'site_id': []}])
def test_invalid_or_unsupported_binding_has_no_successful_result(payload):
    pipeline = build_pipeline('synthetic', calculate=False)
    service = pipeline.screening_service
    assert service.snapshot_binding(payload, 'SC-03') is None
    assert service.evaluate(payload, 'SC-03')['binding'] is None


def test_acceptance_rejects_rule_change_and_cancel_after_execution():
    for change in ('rule', 'cancel'):
        pipeline = build_pipeline('synthetic', calculate=False)
        ticket = pipeline.begin()
        reply = Pipeline.execute(ticket, pipeline.screening_service)
        if change == 'rule':
            key = (pipeline.screening_input['site_id'], pipeline.rule_id)
            pipeline.screening_service._rules[key]['threshold_percent'] = '1'
        else:
            pipeline.abort(ticket, 'calculation_cancelled')
        assert not pipeline.accept(reply)
        assert pipeline.current is None
