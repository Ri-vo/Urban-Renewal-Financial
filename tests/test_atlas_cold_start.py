"""Exercise the real Review UI server's cold Atlas request path."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Barrier
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest
from tests.atlas_parcel_fixture import write_synthetic_extract


@pytest.mark.parametrize('cold_start', range(8))
@pytest.mark.parametrize('inventory_mode', ['unconfigured', 'missing', 'synthetic_file'])
def test_concurrent_first_atlas_requests(cold_start, inventory_mode, tmp_path):
    has_extract = inventory_mode == 'synthetic_file'
    bounds = 'bbox=126.85,37.50,126.86,37.51'
    cases = [
        ('reference-intersections?site_id=unbound', 200, 'unbound'),
        (f'planning?{bounds}&layer=LT_C_UQ111', 200, 'unavailable'),
        (f'buildings?{bounds}&zoom=17', 200, 'unavailable'),
        (f'redevelopment-boundaries?{bounds}&zoom=17', 200, 'unavailable'),
        (f'parcels?{bounds}&zoom=17', 200 if has_extract else 503,
         'ok' if has_extract else 'query_failed'),
        ('parcel-details?pnu=1153010600101480001&edition=stale', 409 if has_extract else 503,
         'parcel_selection_stale' if has_extract else 'inventory_unavailable'),
        ('planning?bbox=invalid', 400, None),
    ]
    env = {key: value for key, value in os.environ.items() if key.lower() not in {
        'v_world_api', 'atlas_postgis_dsn', 'atlas_parcel_extract', 'atlas_parcel_index', 'atlas_building_index',
    }}
    if inventory_mode == 'missing':
        env['ATLAS_PARCEL_EXTRACT'] = str(tmp_path / 'missing.geojson')
    elif has_extract:
        env['ATLAS_PARCEL_EXTRACT'] = str(write_synthetic_extract(tmp_path / 'synthetic.geojson'))
    stderr = tmp_path / 'server.stderr'
    with stderr.open('w', encoding='utf-8') as log, subprocess.Popen(
        [sys.executable, '-B', '-m', 'services.review_ui.server', '--port', '0'],
        stdout=subprocess.PIPE, stderr=log, text=True, encoding='utf-8', env=env,
    ) as server:
        try:
            ready = server.stdout.readline()
            assert ready.startswith('Review UI: '), stderr.read_text(encoding='utf-8')
            origin = ready.removeprefix('Review UI: ').strip().rstrip('/')
            start = Barrier(len(cases))

            def fetch(case):
                path, status, state = case
                start.wait(timeout=10)
                try:
                    response = urlopen(origin + '/api/atlas/' + path, timeout=12)
                except HTTPError as error:
                    response = error
                with response:
                    payload = json.load(response)
                    assert response.code == status, (path, payload)
                    if state is not None:
                        assert payload.get('state', payload.get('error')) == state, (path, payload)

            with ThreadPoolExecutor(max_workers=len(cases)) as pool:
                list(pool.map(fetch, cases))
        finally:
            server.terminate()
            server.wait(timeout=10)
            diagnostics = stderr.read_text(encoding='utf-8', errors='replace')
            assert 'Traceback' not in diagnostics, diagnostics
            assert 'partially initialized' not in diagnostics, diagnostics
