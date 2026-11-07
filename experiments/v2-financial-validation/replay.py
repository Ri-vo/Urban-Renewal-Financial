
"""Replay three R9 negatives against DEV1 and X1. Run with the repository root on PYTHONPATH."""
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from services.x1_consumer.api import build_pipeline, decimal_json
from services.x1_consumer.client import ViewConsumer
from services.x1_consumer.comparison import compare
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.session import binding, calculate
from dev1_model import ContractError


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R9 = HERE.parent / 'r9-financial-generalization'
MAIN = '55e6de31837d5bfa49e0727e763827466e030aca'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def encode(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, default=decimal_json) + '\n').encode('utf-8')


def normalized_hash(path):
    return sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def validators():
    schema = read(ROOT / 'urban-renewal-data/contracts/dev1-v1.schema.json')
    results = {'$schema': schema['$schema'], '$defs': schema['$defs'], '$ref': '#/$defs/result'}
    paths = ['services/x1_consumer/schema.json', 'services/x1_consumer/comparison.schema.json']
    upstream = [read(ROOT / f'services/{name}/schema.json') for name in ('data_adapter', 'screening_adapter')]
    registry = Registry().with_resources((doc['$id'], Resource.from_contents(doc)) for doc in upstream)
    return [Draft202012Validator(doc, format_checker=FormatChecker(), registry=registry)
            for doc in [schema, results, *(read(ROOT / path) for path in paths)]]


def frozen(case):
    return read(R9 / 'fixtures' / f'{case}.json')


def requests():
    s1, s2 = frozen('S1'), frozen('S2')
    deposit, overlap, distribution = deepcopy(s1), deepcopy(s1), s2
    deposit['budget']['revenues']['rental']['basis_note'] = (
        'REFUNDABLE DEPOSIT, incorrectly classified as revenue; deliberately unsafe negative fixture.')
    other = overlap['budget']['costs']['other']
    other['economic_total']['value'] = other['cash_total']['value'] = 2_000_000
    other['basis_note'] = 'Same 2m finance fee already in finance.schedule; deliberately duplicated.'
    distribution['finance']['schedule'][3]['equity_distribution']['value'] = 1_000_000
    return {'V2-01': deposit, 'V2-02': overlap, 'V2-03': distribution}


def pipeline_for(request):
    seed = build_pipeline(calculate=False)
    view = seed.view()
    mapping = dict(view['mapping'], plan_site_id=request['plan']['site_id'])
    pipeline = Pipeline(view['source'], request, mapping, seed.screening_service)
    screening_mapping = dict(view['screening_mapping'], plan_site_id=mapping['plan_site_id'],
                             plan_version=request['plan']['version'])
    pipeline.attach_screening(pipeline.revision, view['screening_input'], view['rule_id'], screening_mapping)
    return pipeline


def publish(pipeline):
    reply = pipeline.execute(pipeline.begin(), pipeline.screening_service)
    assert pipeline.accept(reply)
    view = pipeline.view()
    assert ViewConsumer('v2').accept(dict(session_id='v2', event_version=0, view=view))
    return view


def oracle(case):
    spec = spec_from_file_location('r9_independent_oracle', R9 / 'oracle.py')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.expected(case)


def expectations(case_id):
    """Apply separately reasoned deltas to the R9 hand-tabulated control, in KRW."""
    if case_id == 'V2-01':
        expected = oracle('S1')
        # Hypothetical liability ledger if the two 10m receipts are fully refundable.
        # No refund timing was supplied, so model no refund for this bridge only.
        economics = expected['economics']
        for key in ('revenue', 'scoped_margin_before_finance', 'scoped_margin_after_finance', 'project_profit'):
            economics[key] -= 20_000_000
        liability = 0
        for index, row in enumerate(expected['periods']):
            principal = 10_000_000 if index in (1, 3) else 0
            row['opening_refundable_liability'] = liability
            row['refundable_receipt'] = principal
            liability += principal
            row['closing_refundable_liability'] = liability
            row['receipts'] -= principal
            row['project_cf'] -= principal
        expected['closing_refundable_liability'] = liability
        return expected
    if case_id == 'V2-02':
        return oracle('S1')  # One known 2m fee, already included in the finance schedule.
    expected = oracle('S2')
    row = expected['periods'][3]
    row['equity_distribution'] = row['investor_cf'] = 1_000_000
    row['equity_cf'] = -1_000_000
    row['cash_deficit'] += 1_000_000
    for index, row in enumerate(expected['periods']):
        if index > 3:
            row['opening_cash'] -= 1_000_000
        if index >= 3:
            row['closing_cash'] -= 1_000_000
    expected['closing_cash'] -= 1_000_000
    expected['maximum_cash_deficit'] += 1_000_000
    return expected


def project(result):
    keys = ('status', 'currency', 'period_unit', 'economics', 'periods', 'closing_cash', 'closing_debt',
            'maximum_cash_deficit', 'financing_sufficient', 'terminal_debt_unpaid', 'actual_project_verified')
    value = deepcopy({key: result[key] for key in keys})
    value['quantity_total_gfa_m2'] = int(result['quantity']['values']['total_gfa_m2'])
    del value['economics']['profit_basis']
    for row in value['periods']:
        del row['interest_provenance']
    return value


def differences(expected, actual, path=''):
    if isinstance(expected, dict) and isinstance(actual, dict):
        return {key: pair for key in sorted(set(expected) | set(actual))
                for key, pair in differences(expected.get(key), actual.get(key), f'{path}.{key}').items()}
    if isinstance(expected, list) and isinstance(actual, list):
        assert len(expected) == len(actual)
        return {key: pair for index, (a, b) in enumerate(zip(expected, actual))
                for key, pair in differences(a, b, f'{path}[{index}]').items()}
    if type(expected) is type(actual) and expected == actual:
        return {}
    delta = actual - expected if type(expected) is type(actual) is int else None
    return {path.lstrip('.'): dict(expected=expected, actual=actual, actual_minus_expected=delta)}


def collect():
    inputs, outputs, x1, comparison = validators()
    report = {'audited_main': MAIN, 'target_hashes': {}, 'cases': {}, 'controls': {}}
    lock = read(R9 / 'target_lock.json')
    for path, locked in lock['files'].items():
        current = normalized_hash(ROOT / path)
        report['target_hashes'][path] = dict(r9=locked, audited=current, identical=current == locked)
    seeds = {key: publish(pipeline_for(frozen(key))) for key in ('S1', 'S2')}
    for key, view in seeds.items():
        assert project(view['result']) == oracle(key)
    for case_id, request in requests().items():
        seed = seeds['S2' if case_id == 'V2-03' else 'S1']
        inputs.validate(request)
        result = calculate(request, binding(request))
        outputs.validate(json.loads(encode(result)))
        pipeline = pipeline_for(request)
        view = publish(pipeline)
        x1.validate(json.loads(encode(view)))
        assert view['result'] == result
        pair = compare(seed, view)
        comparison.validate(pair)
        actual, expected = project(result), expectations(case_id)
        report['cases'][case_id] = dict(
            fixture_sha256=sha256(encode(request)).hexdigest(), binding=result['binding'],
            actual=actual, expected=expected, expected_actual_differences=differences(expected, actual),
            delta_from_frozen_control=differences(project(seed['result']), actual), x1_comparison=pair,
            result_keys=sorted(result), economics_keys=sorted(result['economics']),
            limitations=result['limitations'])
        for row in actual['periods']:
            assert row['opening_cash'] + row['project_cf'] + row['financing_cf'] + row['equity_cf'] == row['closing_cash']
            assert row['opening_debt'] + row['debt_draw'] - row['principal_repayment'] == row['closing_debt']

    for name, mutate in (
        ('typed_refundable', lambda r: r['budget']['revenues']['rental'].update(refundable=True)),
        ('typed_covenant', lambda r: r['finance']['loan'].update(covenants={'minimum_cash': 0})),
        ('typed_waterfall', lambda r: r['finance'].update(waterfall=['senior', 'equity'])),
    ):
        request = frozen('S1')
        mutate(request)
        assert not inputs.is_valid(request)
        try:
            calculate(request, binding(request))
        except ContractError as exc:
            report['controls'][name] = str(exc)
        else:
            raise AssertionError(name)

    request = frozen('S1')
    dispatch = binding(request)
    fee = request['finance']['schedule'][0]['fees_paid']
    fee['value'] = 0
    zero = calculate(request, binding(request))
    assert zero['status'] == 'calculated' and zero['economics']['finance_cost'] == 2_750_000
    report['controls']['explicit_assumed_zero'] = zero['economics']
    fee.update(value=None, status='unknown')
    for name, expected_binding, status in (
        ('unknown_fee', binding(request), 'blocked_missing_inputs'), ('stale', dispatch, 'stale')
    ):
        rejected = calculate(request, expected_binding)
        outputs.validate(json.loads(encode(rejected)))
        assert rejected['status'] == status and rejected['economics'] is rejected['periods'] is None
        report['controls'][name] = {key: rejected.get(key) for key in ('status', 'reason', 'missing_inputs', 'economics', 'periods')}
    blocked = publish(pipeline_for(request))
    pair = compare(seeds['S1'], blocked)
    assert pair['reason'] == 'missing_financial_inputs' and pair['metrics'] is None
    report['controls']['x1_unknown_fee'] = pair

    pipeline = pipeline_for(frozen('S2'))
    previous = publish(pipeline)
    pending = pipeline.begin()
    pipeline.edit(pipeline.revision, requests()['V2-03'])
    late = pipeline.execute(pending, pipeline.screening_service)
    assert not pipeline.accept(late)
    pipeline.undo(pipeline.revision)
    assert not pipeline.accept(late)
    view = pipeline.view()
    assert view['calculation_state'] == 'stale' and view['result'] is None
    report['controls']['x1_after_edit_undo'] = compare(previous, view)

    disjoint = requests()['V2-02']
    disjoint['budget']['costs']['other']['basis_note'] = 'Separate assumed 2m permit administration cost.'
    disjoint_result = calculate(disjoint, binding(disjoint))
    assert project(disjoint_result) == report['cases']['V2-02']['actual']
    report['controls']['equal_amount_disjoint'] = project(disjoint_result)['economics']

    same_evidence = requests()['V2-02']
    other = same_evidence['budget']['costs']['other']
    for item in (other['economic_total'], other['cash_total'], same_evidence['finance']['schedule'][0]['fees_paid']):
        item['source_ref'] = 'synthetic:fee-2026-11-line-1'
    shared = publish(pipeline_for(same_evidence))
    assert project(shared['result']) == report['cases']['V2-02']['actual']
    report['controls']['shared_source_ref'] = project(shared['result'])['economics']

    same_basis = requests()['V2-02']
    same_basis['budget']['costs']['other']['basis_note'] = 'Assumed project cost schedule.'
    inclusive_basis = deepcopy(same_basis)
    inclusive_basis['budget']['costs']['other']['economic_total']['value'] = 0
    inclusive_basis['budget']['costs']['other']['cash_total']['value'] = 0
    report['controls']['x1_same_basis_overlap_delta'] = compare(
        publish(pipeline_for(inclusive_basis)), publish(pipeline_for(same_basis)))
    return report


def write_evidence():
    report = collect()
    folder = HERE / 'evidence'
    folder.mkdir(exist_ok=True)
    for name, request in requests().items():
        (folder / f'{name}.json').write_bytes(encode(request))
    (folder / 'results.json').write_bytes(encode(report))


if __name__ == '__main__':
    write_evidence()
