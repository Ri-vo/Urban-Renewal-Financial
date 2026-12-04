"""Offline synthetic copy benchmark; no database or external acquisition."""
import argparse
from copy import copy, deepcopy
import gc
import json
from statistics import median
from time import perf_counter_ns, process_time_ns
import tracemalloc

from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.session import Session


def prepare(history_size):
    pipeline = build_pipeline('synthetic', calculate=False)
    payload, mapping, rule = deepcopy(pipeline.screening_input), deepcopy(pipeline.screening_mapping), pipeline.rule_id
    for index in range(history_size):
        request = deepcopy(pipeline.request)
        request['budget']['scope_note'] += f' edit-{index}'
        pipeline.edit(pipeline.revision, request)
    if history_size:
        mapping['plan_version'] = pipeline.request['plan']['version']
        pipeline.attach_screening(pipeline.revision, payload, rule, mapping)
    return pipeline


def legacy_snapshot(pipeline):
    """Exact copy boundary used by main 2d7718c, retained only for comparison."""
    result = copy(pipeline)
    result.__dict__ = deepcopy({key: value for key, value in vars(pipeline).items()
                               if key != 'screening_service'})
    result.screening_service = pipeline.screening_service
    return result


def measure(create, payload, repeats):
    wall, cpu, peaks = [], [], []
    for _ in range(repeats):
        gc.collect()
        tracemalloc.start()
        cpu_start, start = process_time_ns(), perf_counter_ns()
        value = create()
        wall.append((perf_counter_ns() - start) / 1_000_000)
        cpu.append((process_time_ns() - cpu_start) / 1_000_000)
        peaks.append(tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
        size = len(json.dumps(payload(value), ensure_ascii=False).encode('utf-8'))
        del value
    return dict(median_traced_wall_ms=round(median(wall), 3), total_traced_cpu_ms=round(sum(cpu), 3),
                max_python_peak_bytes=max(peaks), logical_json_bytes=size)


def run(repeats):
    for history_size in (0, 16, 64):
        pipeline = prepare(history_size)
        old, new = legacy_snapshot(pipeline), pipeline._execution_snapshot()
        without_history = lambda value: {key: item for key, item in vars(value).items()
                                         if key not in ('history', 'screening_service')}
        assert without_history(old) == without_history(new)
        payload = lambda value: {key: item for key, item in vars(value).items() if key != 'screening_service'}
        del old, new
        print(json.dumps(dict(kind='execution_snapshot', history_entries=history_size, repeats=repeats,
            before=dict(history_entries_copied=history_size, **measure(lambda: legacy_snapshot(pipeline), payload, repeats)),
            after=dict(history_entries_copied=0, **measure(pipeline._execution_snapshot, payload, repeats)))))
    pipeline = prepare(0)
    finance = Session.begin(pipeline)
    screening = dict(screening_input=pipeline.screening_input, rule_id=pipeline.rule_id,
                     screening_mapping=pipeline.screening_mapping,
                     screening_expected_binding=pipeline.screening_service.snapshot_binding(pipeline.screening_input, pipeline.rule_id))
    before = lambda: deepcopy(dict(finance=finance, **screening))
    after = lambda: dict(finance=finance, **deepcopy(screening))
    assert before() == after()
    assert before()['finance'] is not finance and after()['finance'] is finance
    print(json.dumps(dict(kind='outer_ticket', additional_finance_ticket_copies_before=1,
        additional_finance_ticket_copies_after=0, repeats=repeats,
        before=measure(before, lambda value: value, repeats), after=measure(after, lambda value: value, repeats))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeats', type=int, default=7)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 100:
        parser.error('--repeats must be between 1 and 100')
    run(args.repeats)
