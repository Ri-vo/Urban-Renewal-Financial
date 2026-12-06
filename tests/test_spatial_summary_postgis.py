"""Optional isolated PostGIS test: URF_TEST_POSTGIS_DSN must target a disposable test DB."""
from contextlib import contextmanager
import os
from unittest.mock import patch

import pytest

from services.review_ui.spatial_summary import summary


@pytest.mark.skipif(not os.environ.get('URF_TEST_POSTGIS_DSN'), reason='requires disposable PostGIS database')
def test_full_geometries_deduplicated_and_boundary_touch_excluded():
    import psycopg
    with psycopg.connect(os.environ['URF_TEST_POSTGIS_DSN']) as raw:
        raw.execute('CREATE TEMP TABLE parcels (edition text,pnu text,area_m2 float8,geom public.geometry(Polygon,5186))')
        raw.execute('CREATE TEMP TABLE buildings (edition text,source_shard text,source_row integer,attributes jsonb,geom public.geometry(Polygon,5186))')
        parcel_edition = 'AL_D002_11_20261108'
        building_edition = 'AL_D010_11_20261109'
        for pnu, start in [('1111010100100010000', 0), ('1111010100100020000', 10), ('1111010100100030000', 30),
                           ('1111010100100040000', 0)]:
            raw.execute('INSERT INTO parcels VALUES (%s,%s,100,public.ST_MakeEnvelope(%s,0,%s,10,5186))',
                        (parcel_edition, pnu, start, start + 10))
        raw.execute("INSERT INTO buildings VALUES (%s,'a',1,%s,public.ST_MakeEnvelope(8,2,12,7,5186))",
                    (building_edition, '{"category":"multifamily"}'))
        raw.execute("INSERT INTO buildings VALUES (%s,'a',2,%s,public.ST_MakeEnvelope(20,2,23,7,5186))",
                    (building_edition, '{}'))

        class TempDb:
            def transaction(self):
                return raw.transaction()

            def execute(self, sql, params=()):
                if sql.startswith('SET TRANSACTION'):
                    return None  # The temporary fixture is already in a transaction.
                return raw.execute(sql.replace('geo.parcels', 'pg_temp.parcels').replace('geo.buildings', 'pg_temp.buildings'), params)

        @contextmanager
        def db():
            yield TempDb()

        with patch('services.review_ui.spatial_summary.connection', db), \
                patch('services.review_ui.spatial_summary.active_spatial_editions', return_value={}), \
                patch('services.review_ui.source_geo_postgres.editions'):
            multi = summary('pnu=1111010100100010000&pnu=1111010100100020000&pnu=1111010100100010000')
            empty = summary('pnu=1111010100100030000')
            duplicate = summary('pnu=1111010100100010000&pnu=1111010100100040000')
            outside = summary('pnu=2650010500101480004')
        assert multi['parcel_count'] == 2
        assert multi['parcel_area_m2'] == 200
        assert multi['mapped_building_count'] == 1
        assert multi['geometry_footprint_m2'] == pytest.approx(20)
        assert multi['building_use_distribution'] == [{'category': 'multifamily', 'count': 1}]
        assert empty['mapped_building_count'] == 0
        assert duplicate['parcel_area_m2'] is None
        assert duplicate['duplicate_geometry_pnus'] == ['1111010100100010000', '1111010100100040000']
        assert outside['building_state'] == 'outside_or_missing'
        assert outside['mapped_building_count'] is None
