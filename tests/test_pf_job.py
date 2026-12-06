"""Targeted tests for retained PF mapping and independent job reporting."""
import json

import pytest

from services.data_adapter.service import digest
from services.source_geo import pf_job
from services.source_geo.pf_ingest import ROOT, research_aliases, curated_facility
from services.source_geo.pf_site_mapping import prepare


def test_research_aliases_preserve_receipt_context_and_use_duplicate_location():
    aliases, _ = research_aliases(ROOT)
    assert aliases['20261113001569', 3183] == 'YJ7-1-PF'
    assert aliases['20261113001569', 6068] == 'YJ7-1-PF'
    assert aliases['20260814002224', 8187] == 'YJ7-1-PF'
    assert curated_facility(None, '20261113001569', 'L1', aliases, ('L6068',)) == 'YJ7-1-PF'
    assert curated_facility(None, '20261113001569', 'L1', aliases, ('20260814002224.xml#L8187',)) is None
    assert curated_facility(None, '20261113001569', 'L3', {}) is None


def test_mapping_requires_district_parcel_and_reviewed_catalog_digest():
    source = '서울 마포구 합정동 123-7 일원(가나다주택재개발)'
    observation = {'source_location': 'L1', 'source_site': source}
    receipt = '20261201000000'
    batches = [('r10-a', receipt, 'hash', {}, [observation])]
    attrs = {'소재지': '서울 마포구 합정동 123-7'}
    link = {'official_project_id': 'official-id', 'catalog_raw_digest': digest(attrs)}
    base = ('edition', 1, '마포구', '가나다주택재개발', attrs, 'site', link)
    match = prepare(ROOT, batches, [base])[receipt, 'L1']
    assert match['official_project_id'] == 'official-id'
    name_only = prepare(ROOT, batches, [base[:4] + ({'소재지': '마포구 합정동 123-8'}, 'site', link)])
    assert name_only[receipt, 'L1']['status'] == 'candidate'
    assert prepare(ROOT, batches, [base, ('edition', 2, *base[2:5], 'other', link)])[receipt, 'L1'][
        'status'] == 'ambiguous'


def test_failed_job_and_finalizer_do_not_report_sensitive_data(tmp_path, monkeypatch, capsys):
    run_id = 'pf-test-001'
    path = pf_job.result_path(tmp_path, run_id)
    monkeypatch.setenv('SOURCE_GEO_POSTGRES_DSN', 'sample-private-maintenance-value')
    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', 'sample-private-reader-value')
    monkeypatch.setenv('SOURCE_GEO_EXPECTED_WRITER_ROLE', 'writer')
    def fail(_):
        raise RuntimeError('sensitive connection settings')
    monkeypatch.setattr(pf_job, 'retained_batches', fail)
    assert pf_job.run(path, run_id) == 1
    assert json.loads(path.read_text())['error'] == {'step': 'load_retained_inputs', 'type': 'RuntimeError'}
    pf_job.finalize(path, run_id)
    summary = capsys.readouterr().out
    assert json.loads(summary)['status'] == 'failed'
    assert 'private' not in summary and 'sensitive' not in summary


def test_finalizer_records_worker_interruption(tmp_path, monkeypatch, capsys):
    run_id = 'pf-test-002'
    path = pf_job.result_path(tmp_path, run_id)
    monkeypatch.setenv('SERVICE_RESULT', 'signal')
    monkeypatch.setenv('EXIT_STATUS', 'KILL')
    pf_job.finalize(path, run_id)
    assert json.loads(path.read_text())['status'] == 'interrupted'
    assert json.loads(capsys.readouterr().out)['exit_code'] == 'KILL'


def test_rejects_invalid_run_id(tmp_path):
    with pytest.raises(ValueError, match='invalid_execution_id'):
        pf_job.result_path(tmp_path, '../escape')
