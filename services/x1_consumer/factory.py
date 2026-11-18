"""Construct offline X1 pipelines independently of HTTP transport."""
from copy import deepcopy
import json
from pathlib import Path

from services.data_adapter.service import DataService
from services.screening_adapter import ScreeningService
from .pipeline import Pipeline
from .sessions import SessionError

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CASES = ('synthetic', 'missing_area', 'gocheok_hold', 'edited', 'undo', 'r5_gocheok_hybrid')


def build_pipeline(case='synthetic', *, calculate=True):
    if case not in CASES:
        raise ValueError('unsupported_example')
    if case == 'r5_gocheok_hybrid':
        # Explicit offline R5 scenario; never the standard Recorded selection.
        from .r5_hybrid import R5InputError, build_r5_pipeline
        try:
            return build_r5_pipeline(calculate=calculate)
        except R5InputError as error:
            raise SessionError(str(error)) from None
    source = DataService(now='2026-11-05T10:00:00+00:00').query('sites', mode='mock')
    request = json.loads((HERE / 'fixtures/synthetic_financed.json').read_text(encoding='utf-8'))
    from .finance_input import fixture_scope
    request['semantic_scope']=fixture_scope(request)
    fixture = json.loads((ROOT/'services/screening_adapter/fixtures/synthetic.json').read_text(encoding='utf-8'))
    service = ScreeningService(synthetic_rules=[fixture['rule']])
    payload = fixture['input']
    if case == 'gocheok_hold':
        payload = json.loads((ROOT/'services/screening_adapter/fixtures/gocheok4.json').read_text(encoding='utf-8'))[0]['input']
    if case == 'missing_area':
        payload['areas']['legal_site_area_m2']['value'] = None
    site = source['records'][0]
    mapping = dict(site_id=site['site_id'], site_version=site['version'], snapshot_id=source['snapshot_id'],
                   plan_site_id=request['plan']['site_id'], basis='Offline synthetic mapping; no verified real-site association')
    pipeline = Pipeline(source, request, mapping, service)
    screening_mapping = dict(source_site_id=site['site_id'], source_site_version=site['version'],
        source_snapshot=source['snapshot_id'], plan_site_id=request['plan']['site_id'],
        plan_version=request['plan']['version'], screening_site_id=payload['site_id'],
        screening_site_version=payload['site_version'], screening_plan_version=payload['plan_version'],
        basis='Offline cross-module fixture association only; not verified cadastral membership')
    pipeline.attach_screening(pipeline.revision, payload, 'SC-03', screening_mapping)
    if calculate:
        pipeline.accept(Pipeline.execute(pipeline.begin(),service))
    if case in ('edited','undo'):
        changed = deepcopy(request)
        changed['budget']['scope_note'] += ' edited offline example'
        pipeline.edit(pipeline.revision,changed)
        if case == 'undo':
            pipeline.undo(pipeline.revision)
    return pipeline

