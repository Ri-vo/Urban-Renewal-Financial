"""Explicit, bounded R5 Gocheok4 offline example for X1/RS1.

This is not a public data importer or official Site identity verification.
Historical R5 reports remain byte-for-byte unchanged. Classification is
based on this fixed and documented scenario, never inferred from free text.
"""
from hashlib import sha256
import json
from pathlib import Path

from domain.finance.dev1_model import binding as dev1_binding
from services.screening_adapter import ScreeningService
from services.review_ui.sources import inspect

from .finance_input import VERSION
from .pipeline import Pipeline


ROOT = Path(__file__).resolve().parents[2]
R5_INPUT = ROOT / 'experiments/r5-input-validation/reports/baseline_input.json'
R5_BINDING = ROOT / 'experiments/r5-input-validation/reports/baseline_binding.json'
SCREENING_INPUT = ROOT / 'services/screening_adapter/fixtures/gocheok4.json'
SOURCE_SHA256 = '69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6'
# Pin the LF-normalized input independently of the archived binding.
R5_INPUT_SHA256 = 'ea661a1b66db5593943cba1e485dc83afdf05719f28917b45be28d87b8ce98ff'


class R5InputError(ValueError):
    """Stable rejection reason for the fixed R5 example."""


def classified_r5_request():
    """Add an explicit semantic declaration only for the fixed R5 scenario.

    Rejection, rather than guessing, is intentional for unknown/changed
    source fixtures and nonzero excluded revenue or cost streams.
    """
    try:
        source = R5_INPUT.read_text(encoding='utf-8')
        archived_binding = json.loads(R5_BINDING.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise R5InputError('r5_fixed_source_unavailable') from None
    if sha256(source.encode('utf-8')).hexdigest() != R5_INPUT_SHA256:
        raise R5InputError('r5_fixed_source_or_scope_changed')
    request = json.loads(source)
    if dev1_binding(request) != archived_binding:
        raise R5InputError('r5_fixed_source_or_scope_changed')
    plan, budget, scenario = (request[key] for key in ('plan', 'budget', 'scenario'))
    evidence = budget['base_evidence']
    if (plan['site_id'] != 'gocheok4'
            or plan['source_version'] != 'r5-gocheok4-1'
            or plan['reference_date'] != '2025-05-08'
            or SOURCE_SHA256 not in evidence['general_sale']['source_ref']
            or evidence['general_sale']['status'] != 'derived'
            or evidence['construction']['status'] != 'assumed'
            or budget['coverage'] != 'partial'
            or len(scenario['price_rows']) != 33
            or sum(row['units'] for row in scenario['price_rows']) != 576
            or sum(row['units'] * row['price_krw'] for row in scenario['price_rows']) != 584_993_500_000
            or len(scenario['periods']) != 40):
        raise R5InputError('r5_fixed_source_or_scope_changed')

    # Excluded streams are scenario assumptions of zero, not observed
    # absence of real revenue or cost. Do not classify a nonzero stream
    # without separate evidence of refundability and finance inclusion.
    for collection in (budget['revenues'], budget['costs']):
        for row in collection.values():
            if (row['economic_total']['value'] != 0
                    or row['cash_total']['value'] != 0
                    or row['economic_total']['status'] != 'assumed'
                    or row['cash_total']['status'] != 'assumed'):
                raise R5InputError('r5_excluded_stream_not_explicit_zero')

    definitions = dict(construction=evidence['construction'], **budget['costs'])
    request['semantic_scope'] = dict(
        version=VERSION,
        source_ref='R5 fixed Gocheok4 offline scenario assumptions; S01 baseline sale notice',
        revenue_kinds={key: 'unknown' for key in budget['revenues']},
        cost_finance={
            key: dict(includes_finance=False,
                      evidence_ref='R5 explicitly assumed separate financing: ' + key,
                      periods=list(scenario['periods']),
                      vat_basis=value['vat_basis'])
            for key, value in definitions.items()
        },
    )
    return request


def build_r5_pipeline(*, calculate=True):
    """Opt-in offline X1 example; not the standard Review Recorded entry."""
    request = classified_r5_request()
    source = inspect('recorded')['response']
    site, = source['records']
    if site['fields']['site_name']['value'] != '고척4':
        raise R5InputError('r5_recorded_candidate_changed')
    mapping = dict(
        site_id=site['site_id'], site_version=site['version'],
        snapshot_id=source['snapshot_id'], plan_site_id=request['plan']['site_id'],
        basis='R5 offline named-candidate association only; official identity unverified',
    )
    service = ScreeningService()
    payload = json.loads(SCREENING_INPUT.read_text(encoding='utf-8'))[0]['input']
    pipeline = Pipeline(source, request, mapping, service)
    screening_mapping = dict(
        source_site_id=site['site_id'],
        source_site_version=site['version'],
        source_snapshot=source['snapshot_id'],
        plan_site_id=request['plan']['site_id'],
        plan_version=request['plan']['version'],
        screening_site_id=payload['site_id'],
        screening_site_version=payload['site_version'],
        screening_plan_version=payload['plan_version'],
        basis=mapping['basis'],
    )
    pipeline.attach_screening(pipeline.revision, payload, 'SC-03', screening_mapping)
    if calculate:
        pipeline.accept(Pipeline.execute(pipeline.begin(), service))
    return pipeline
