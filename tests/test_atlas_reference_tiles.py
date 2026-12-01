"""Bounded raster requests and secret handling using synthetic upstream responses."""
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from services.review_ui import atlas_reference_tiles as tiles
from services.review_ui.server import create_server

GOCHEOK = (14, 13965, 6348)


class Image:
    status_code = 200
    headers = {'Content-Type': 'image/png'}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def iter_content(self, chunk_size):
        yield tiles.PNG_SIGNATURE


def test_reference_provider_requests_are_fixed_and_bounded(monkeypatch):
    monkeypatch.setenv('v_world_api', 'fixture/key')
    monkeypatch.setenv('VWORLD_DOMAIN', 'https://atlas.example.test')
    calls = []

    def retrieve(url, **options):
        calls.append((url, options))
        return Image()

    monkeypatch.setattr(tiles.requests, 'get', retrieve)
    assert tiles.fetch_tile('base', *GOCHEOK) == tiles.PNG_SIGNATURE
    assert calls[0][0].endswith('/fixture%2Fkey/Base/14/6348/13965.png')
    assert not calls[0][1]['allow_redirects']
    assert tiles.fetch_tile('zoning', *GOCHEOK) == tiles.PNG_SIGNATURE
    url, options = calls[1]
    assert url == tiles.VWORLD_WMS
    assert options['params']['layers'] == 'lt_c_uq111'
    left, bottom, right, top = (float(value) for value in options['params']['bbox'].split(','))
    assert 14_000_000 < left < right < 15_000_000 and 4_000_000 < bottom < top < 5_000_000
    with pytest.raises(tiles.InvalidTile):
        tiles.fetch_tile('zoning', 11, 1, 1)
    with pytest.raises(tiles.InvalidTile):
        tiles.fetch_tile('base', 14, 1, 1)
    assert len(calls) == 2


def test_reference_http_opt_in_and_origin_checks(monkeypatch):
    monkeypatch.delenv('ATLAS_ENABLE_VWORLD_REFERENCE_TILES', raising=False)
    monkeypatch.setenv('v_world_api', 'fixture')
    monkeypatch.setattr(tiles.requests, 'get', lambda *args, **kwargs: Image())
    with create_server('127.0.0.1', 0, management_memory=True) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f'http://127.0.0.1:{server.server_port}/api/atlas'
            tile = base + '/reference-tiles/base/14/13965/6348.png'
            with urlopen(base+'/reference-tile-status', timeout=5) as response:
                assert b'false' in response.read()
            with pytest.raises(HTTPError) as disabled:
                urlopen(tile, timeout=5)
            assert disabled.value.code == 404
            monkeypatch.setenv('ATLAS_ENABLE_VWORLD_REFERENCE_TILES', '1')
            with pytest.raises(HTTPError) as denied:
                urlopen(Request(tile, headers={'Origin': 'https://other.example.test'}), timeout=5)
            assert denied.value.code == 403
            with urlopen(tile, timeout=5) as response:
                assert response.headers['Cache-Control'] == 'no-store'
                assert response.headers['Cross-Origin-Resource-Policy'] == 'same-origin'
                assert response.read() == tiles.PNG_SIGNATURE
            with pytest.raises(HTTPError) as invalid:
                urlopen(tile + '?layer=arbitrary', timeout=5)
            assert invalid.value.code == 400
            def unavailable(*args, **kwargs):
                raise tiles.requests.ConnectionError('fixture credential must stay private')
            monkeypatch.setattr(tiles.requests, 'get', unavailable)
            with pytest.raises(HTTPError) as failed:
                urlopen(tile, timeout=5)
            assert failed.value.code == 503 and b'fixture' not in failed.value.read()
        finally:
            server.shutdown()
            thread.join()
