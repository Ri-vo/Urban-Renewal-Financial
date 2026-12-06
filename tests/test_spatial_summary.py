from contextlib import contextmanager, nullcontext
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
        def transaction(self):
            return nullcontext()

        def execute(self, sql, params=()):
            if sql.startswith('SET TRANSACTION'):
                return None
            if 'SELECT pnu, area_m2' in sql:
                return Result([('1111010100100010000', 100.0, 1)])
            assert 'SELECT DISTINCT' in sql and 'ST_Relate' in sql and 'LIMIT' not in sql
            return Result([('multifamily', 2, 45.5), ('unknown', 1, 12.0)])

    @contextmanager
    def db():
        yield Database()

    with patch('services.review_ui.spatial_summary.connection', db), patch(
            'services.review_ui.spatial_summary.active_spatial_editions', return_value={}), patch(
            'services.review_ui.source_geo_postgres.editions'):
        result = summary('pnu=1111010100100010000&pnu=1111010100100020000')
    assert result['parcel_count'] == 1
    assert result['missing_pnus'] == ['1111010100100020000']
    assert result['parcel_area_m2'] is None
    assert result['mapped_building_count'] == 3
    assert result['geometry_footprint_m2'] == 57.5
    assert result['parcel_coverage'] == 'partial_selection'
    assert result['parcel_sources'] == [{'edition': 'AL_D002_11_20261108', 'region': '11', 'reference_date': None}]


def test_duplicate_geometry_and_building_failure_are_independent():
    from services.review_ui.atlas_parcels import InventoryUnavailable

    pnus = ['1111010100100010000', '1111010100100020000']

    @contextmanager
    def db():
        from types import SimpleNamespace
        yield SimpleNamespace(transaction=nullcontext, execute=lambda sql, params=(): SimpleNamespace(
            fetchall=lambda: [(pnu, 20.0, 2) for pnu in pnus]))

    with patch('services.review_ui.spatial_summary.connection', db), \
            patch('services.review_ui.spatial_summary.active_spatial_editions', return_value={}), \
            patch('services.review_ui.source_geo_postgres.editions'), \
            patch('services.review_ui.spatial_summary._building_summary', side_effect=InventoryUnavailable):
        result = summary('&'.join('pnu='+pnu for pnu in pnus))
    assert result['parcel_area_m2'] is None
    assert result['duplicate_geometry_pnus'] == pnus
    assert result['building_state'] == 'unavailable'
    assert result['mapped_building_count'] is None
