"""Construct offline X1 pipelines independently of HTTP transport."""
from copy import deepcopy
import json
import os
from pathlib import Path

from services.data_adapter.service import DataService
from services.screening_adapter import ScreeningService
from .pipeline import Pipeline
from .sessions import SessionError

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CASES = ('manual', 'illustrative', 'synthetic', 'missing_area', 'gocheok_hold', 'edited', 'undo', 'r5_gocheok_hybrid')

# 합성 사업지(`mock:demo-1`)와 합성 스크리닝 규칙으로 만든 오프라인 사례. 제품 서버(HTTP)는 시험·데모가
# `URF_ENABLE_SOURCE_FIXTURES=1`을 명시했을 때만 내놓는다(#247). 직접 호출하는 도구·시험은 영향이 없다.
MOCK_SITE_CASES = ('synthetic', 'missing_area', 'gocheok_hold', 'edited', 'undo')
FIXTURES_ENV = 'URF_ENABLE_SOURCE_FIXTURES'


def fixtures_enabled():
    return os.environ.get(FIXTURES_ENV) == '1'


def guarded_pipeline(case, **options):
    """HTTP 계층이 쓰는 build_pipeline: 합성 사업지 사례는 기본으로 닫는다."""
    if case in MOCK_SITE_CASES and not fixtures_enabled():
        raise SessionError('source_fixture_disabled', 404)
    return build_pipeline(case, **options)


def build_pipeline(case='synthetic', *, calculate=True):
    if case not in CASES:
        raise ValueError('unsupported_example')
    if case in ('manual', 'illustrative'):
        from services.review_ui.project_review import build_project, catalog_only_request
        from services.data_adapter.service import digest
        site_id = 'independent-manual' if case == 'manual' else 'illustrative-scenario'
        unknown_evidence = dict(status='unknown', source_id=None, source_url=None, reference_date=None,
            retrieved_at=None, spatial_scope=None, unit=None, transformation_version='analysis-init-v1',
            source_version=case + '-v1', source_record_id=None, response_sha256=None, saved_sha256=None,
            limitations=['No observed site evidence.'])
        site = dict(site_id=site_id, version=digest(site_id), fields={key: dict(value=None, evidence=dict(unknown_evidence))
            for key in ('parcel_ids', 'geometry', 'legal_site_area_m2', 'land_price_krw_m2',
                        'development_revenue_krw', 'authoritative_rule')})
        source = dict(contract_version='b1-data-v1', source='sites', mode='mock', state='partial',
                      source_version=case + '-v1', freshness=dict(retrieval='unknown', reference='unknown'),
                      records=[site], duplicates=[], total_count=1, limitations=['No official project association.'])
        source['snapshot_id'] = digest(source)
        if case == 'manual':
            request = catalog_only_request(site_id, '2000-01-01', 'independent-manual')
            request['plan']['source_version'] = 'independent-manual-v1'
            request['budget']['scope_note'] = 'Independent analysis; no model inputs supplied.'
            request['finance']['opening_balance_date'] = None
        else:
            from .finance_input import VERSION, convert_legacy_request
            request = convert_legacy_request(json.loads((HERE / 'presets/illustrative_development.json').read_text(encoding='utf-8')))
            construction = request['budget']['base_evidence']['construction']
            request['semantic_scope'] = dict(version=VERSION, source_ref='illustrative-scenario-v1',
                revenue_kinds={},
                cost_finance={'construction': dict(includes_finance=False, evidence_ref='illustrative-scenario-v1',
                    periods=list(request['scenario']['periods']), vat_basis=construction['vat_basis'])})
        pipeline = build_project(source, request)
        if calculate:
            pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
        return pipeline
    if case == 'r5_gocheok_hybrid':
        # Explicit offline R5 scenario; never the standard Recorded selection.
        from .r5_hybrid import R5InputError, build_r5_pipeline
        try:
            return build_r5_pipeline(calculate=calculate)
        except R5InputError as error:
            raise SessionError(str(error)) from None
    source = DataService(now='2026-11-05T10:00:00+00:00').query('sites', mode='mock')
    from .finance_input import convert_legacy_request, fixture_scope
    request = convert_legacy_request(json.loads((HERE / 'fixtures/synthetic_financed.json').read_text(encoding='utf-8')))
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
