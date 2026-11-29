"""Offline unit tests for experiments/pf_offline_followup.py."""

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import pf_offline_followup as pf  # noqa: E402


def _setup_raw_tree(tmp_path):
    for folder in set(pf.SOURCE_ENV.values()):
        (tmp_path / folder).mkdir(parents=True, exist_ok=True)
    pf.sources(tmp_path)


def test_r10_c2_extraction_error_is_not_reported_as_measured(tmp_path, monkeypatch):
    _setup_raw_tree(tmp_path)
    src = '20260331000251_00760.xml'
    with zipfile.ZipFile(tmp_path / 'r10c_raw' / f'doc_{src[:14]}.zip', 'w') as zf:
        zf.writestr(src, '<html><body><p>dummy line</p></body></html>')

    sys.path.insert(0, str(ROOT / 'r10-c1'))
    sys.path.insert(0, str(ROOT / 'r10-c2'))
    import c1_fetch  # noqa: E402
    import c1_text  # noqa: E402
    import c2_pipeline  # noqa: E402

    monkeypatch.setattr(c1_fetch, 'C_RAW', tmp_path / 'r10c_raw')
    monkeypatch.setattr(c1_fetch, 'READONLY_RAWS', [tmp_path / 'r10b2_raw', tmp_path / 'r10b1_raw'])
    c1_text.load_lines.cache_clear() if hasattr(c1_text.load_lines, 'cache_clear') else None
    monkeypatch.setattr(c2_pipeline, 'SPECS', {'F001': (src, {'row': 'NOT_FOUND_PATTERN', 'parse': 'float'})})
    monkeypatch.setattr(c2_pipeline, 'SUPP_SPECS', {})

    task_dir = tmp_path / 'r10-c2'
    task_dir.mkdir()
    (task_dir / 'expected_values.csv').write_text(
        'exp_id,case_id,facility_id,tranche_id,lender,field,as_of_date,source_file,locator,expected_value,unit,split,note\n'
        f'F001,C2-C01,ESC,A,L,interest_rate,2025-12-31,{src},L1,13.0,percent,dev,\n',
        encoding='utf-8',
    )
    monkeypatch.setattr(pf, 'HERE', tmp_path)
    pairs, extra = pf.field_checks('r10-c2')
    assert len(pairs) == 1
    assert pairs[0]['status'] == 'extraction_error'
    assert pairs[0]['error']
    assert extra['checks'] == 'not_measured'


def test_bridge_restores_specs_and_handles_bad_zip(tmp_path, monkeypatch):
    _setup_raw_tree(tmp_path)
    sys.path.insert(0, str(ROOT / 'r10-b1'))
    import pipeline as b1_pipeline  # noqa: E402

    monkeypatch.setattr(b1_pipeline, 'RAW', tmp_path / 'r10b1_raw')
    (tmp_path / 'r10b1_raw' / 'doc_20240516001454.zip').write_bytes(b'not a zip')
    orig_specs = list(b1_pipeline.SPECS)
    monkeypatch.setattr(b1_pipeline, 'SPECS', orig_specs[:1])
    expected_head = list(b1_pipeline.SPECS)

    pairs, extra = pf.bridge('r10-b1')
    assert b1_pipeline.SPECS == expected_head
    assert '20240516001454.xml' in extra['missing_sources']
    assert any(p['status'] == 'missing_source' for p in pairs)
