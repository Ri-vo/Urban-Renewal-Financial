from copy import deepcopy

import pytest

from services.review_ui.disclosure_comparison import review_site_evidence
from services.review_ui.selection import build_selected
from services.review_ui.sources import inspect
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.pipeline import Pipeline


@pytest.fixture
def context():
    catalog = inspect('recorded')['response']
    pipeline = build_selected(catalog)
    initial = pipeline.view()
    # Supply the synthetic F05 inputs explicitly. The recorded catalog selection can be empty.
    request = build_pipeline('synthetic', calculate=False).request
    for key in ('site_id', 'plan_id'):
        request['plan'][key] = pipeline.request['plan'][key]
        request['scenario'][key] = pipeline.request['plan'][key]
    pipeline.edit(pipeline.revision, request)
    mapping = dict(initial['screening_mapping'], plan_version=pipeline.request['plan']['version'])
    pipeline.attach_screening(pipeline.revision, initial['screening_input'], initial['rule_id'], mapping)
    assert pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
    session = dict(session_id='fixture', event_version=2, view=pipeline.view())
    site = catalog['records'][0]
    record = dict(receipt_no='20261121000001', source='opendart', source_sha256='a' * 64,
                  project_name='고척제4구역 주택재개발', contracting_party=None, classification='initial',
                  disclosed_amount_krw='700', vat_basis='included')
    key = (site['site_id'], site['version'], catalog['snapshot_id'], record['receipt_no'], record['source_sha256'])
    relation = {key: dict(status='verified', reason='fictional_official_alias', source_refs=['synthetic-notice'])}
    input_hash = session['view']['result']['binding']['input_hash']
    return catalog, session, record, key, relation, input_hash


def test_candidate_ambiguity_and_unmatched(context):
    catalog, session, record, _, _, _ = context
    def assess():
        return review_site_evidence({'evidence': [record]}, catalog, session)['assessments'][0]
    item = assess()
    assert item['bindings'][0]['status'] == 'candidate'
    assert item['comparison'] is None
    alternate = deepcopy(catalog['records'][0])
    alternate['site_id'] = 'synthetic-other-site'
    catalog['records'].append(alternate)
    assert [r['status'] for r in assess()['bindings']] == ['ambiguous', 'ambiguous']
    record['project_name'] = '고척40구역 주택재개발'
    assert [r['status'] for r in assess()['bindings']] == ['unmatched', 'unmatched']


def test_reviewed_alias_and_comparison_require_exact_evidence(context):
    catalog, session, record, key, relation, input_hash = context
    record['project_name'] = '공식 별칭을 사용하는 합성 계약'
    proof = {(*key, input_hash): dict(effective_version=True, whole_contract_krw='700',
                                    contract_scope=True, financial_period=True, cost_responsibility=True,
                                    duplicate_coverage=True, source_refs=['synthetic-cost-review'])}

    def assess():
        return review_site_evidence({'evidence': [record]}, catalog, session,
                                    bindings=relation, comparisons=proof)['assessments'][0]

    assert assess()['comparison'] == dict(f05_krw='580', f12_krw='700', difference_krw='120',
                                           difference_pct='20.689655')
    proof[(*key, input_hash)]['contract_scope'] = False
    assert assess()['checks']['contract_scope']['status'] == 'conflicting'
    proof[(*key, input_hash)]['contract_scope'] = True
    record['vat_basis'] = 'excluded'
    assert 'different_vat_basis' in assess()['blocking_reasons']
    record['vat_basis'] = 'included'
    record.update(attributable_amount_krw='700', participation_ratio='0.5')
    assert 'contractor_share_only' in assess()['blocking_reasons']
    record.pop('attributable_amount_krw')
    line = next(line for line in session['view']['result']['lines'] if line['id'] == 'construction')
    line['economic_total'] = 0
    assert 'f05_zero' in assess()['blocking_reasons']
    session['view']['freshness']['retrieval'] = 'stale'
    assert 'review_snapshot_missing_or_stale' in assess()['blocking_reasons']
    assert 'f05_unavailable' in assess()['blocking_reasons']


def test_intermediate_corrections_remain_individual_evidence(context):
    catalog, session, record, _, _, _ = context
    intermediate = dict(record, receipt_no='20261122000001', classification='corrected',
                        amendment_receipt_no=record['receipt_no'])
    latest = dict(intermediate, receipt_no='20261123000001', amendment_receipt_no=intermediate['receipt_no'])
    values = review_site_evidence({'evidence': [latest, intermediate, record]}, catalog, session)['assessments']
    assert [v['checks']['contract_version']['reason'] for v in values] == [
        'predecessor_verified_effective_edition_unverified', 'superseded_or_terminated_disclosure',
        'superseded_or_terminated_disclosure']
    assert all(v['comparison'] is None for v in values)
