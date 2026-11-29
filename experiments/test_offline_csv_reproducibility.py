import importlib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


@pytest.mark.parametrize(('folder', 'module', 'files'), [
    ('r10-b', 'rb_summary', ('case_matrix.csv',)),
    ('r10-b1', 'pipeline', ('case_matrix.csv', 'coverage_gap.csv')),
    ('r10-b2', 'b2_pipeline', ('case_matrix.csv', 'coverage_gap.csv')),
])
def test_frozen_records_match_regeneration_without_csv_line_ending_dependency(folder, module, files,
                                                                            tmp_path, monkeypatch):
    root = HERE / folder
    monkeypatch.syspath_prepend(str(root))
    implementation = importlib.import_module(module)
    if module == 'rb_summary':
        b1, b2, _, _ = implementation.load()
        implementation.write_csv(tmp_path / files[0], implementation.slot_table(b1, b2)
                                 + implementation.out_of_slot(b1, b2))
    else:
        implementation.write_case_tables(tmp_path)
    for name in files:
        regenerated = (tmp_path / name).read_bytes().replace(b'\r\n', b'\n')
        frozen = (root / name).read_bytes().replace(b'\r\n', b'\n')
        assert regenerated == frozen, name
