"""Verify regeneration against all five frozen CSVs without changing either EOL policy."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for task in ('r10-b1', 'r10-b2', 'r10-b'):
    sys.path.insert(0, str(ROOT / task))

import b2_pipeline  # noqa: E402
import pipeline as b1_pipeline  # noqa: E402
import rb_summary  # noqa: E402


def write_integrated(out_dir):
    b1, b2, _, _ = rb_summary.load()
    rb_summary.write_csv(out_dir / 'case_matrix.csv', rb_summary.slot_table(b1, b2) + rb_summary.out_of_slot(b1, b2))


@pytest.mark.parametrize(('task', 'generate', 'files'), [
    ('r10-b', write_integrated, ('case_matrix.csv',)),
    ('r10-b1', b1_pipeline.write_case_tables, ('case_matrix.csv', 'coverage_gap.csv')),
    ('r10-b2', b2_pipeline.write_case_tables, ('case_matrix.csv', 'coverage_gap.csv')),
])
def test_frozen_csv_content_regenerates(task, generate, files, tmp_path):
    generate(tmp_path)
    for name in files:
        assert (tmp_path / name).read_bytes().replace(b'\r\n', b'\n') == (
            ROOT / task / name).read_bytes().replace(b'\r\n', b'\n'), name
