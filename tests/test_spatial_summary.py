from contextlib import contextmanager
from unittest.mock import patch

import pytest

from services.review_ui.spatial_summary import parse_selection, summary


def test_selection_is_bounded_and_deduplicated():
    pnu = '1111010100100010000'
    assert parse_selection(f'pnu={pnu}&pnu={pnu}') == [pnu]
    for query in ('', 'pnu=x', f'pnu={pnu}&extra=1', '&'.join([f'pnu={pnu}'] * 1001)):
        with pytest.raises(ValueError):
            parse_selection(query)


def test_summary_reports_missing_and_does_not_use_map_limits():
    class Result:
        def __init__(self, rows): self.rows = rows
        def fetchall(self): return self.rows

    class Database:
        def execute(self, sql, params):
            if 'SELECT pnu, area_m2' in sql:
                return Result([('1111010100100010000', 100.0)])
            assert 'SELECT DISTINCT' in sql and 'ST_Relate' in sql and 'LIMIT' not in sql
            return Result([('multifamily', 2, 45.5), ('unknown', 1, 12.0)])

    @contextmanager
    def db():
        yield Database()

    with patch('services.review_ui.spatial_summary.connection', db), patch('services.review_ui.spatial_summary.editions'):
        result = summary('pnu=1111010100100010000&pnu=1111010100100020000')
    assert result['parcel_count'] == 1
    assert result['missing_pnus'] == ['1111010100100020000']
    assert result['parcel_area_m2'] is None
    assert result['mapped_building_count'] == 3
    assert result['geometry_footprint_m2'] == 57.5
