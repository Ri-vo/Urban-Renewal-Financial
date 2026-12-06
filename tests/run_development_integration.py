"""Run the C3–C5 client against an actual Review server and a synthetic spatial read."""
from contextlib import contextmanager
import subprocess
from threading import Thread
from types import SimpleNamespace
from unittest.mock import patch

from services.review_ui.server import create_server


class SpatialFixture:
    def execute(self, sql, params):
        if 'SELECT pnu, area_m2' in sql:
            assert params[1] == ['1111010100100010000', '1111010100100020000']
            rows = [(params[1][0], 4000, 1), (params[1][1], 6000, 1)]
        else:
            rows = [('multifamily', 1, 250)]
        return SimpleNamespace(fetchall=lambda: rows)


@contextmanager
def connection():
    yield SpatialFixture()


def main():
    with create_server('127.0.0.1', 0) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch('services.review_ui.source_geo_postgres.database_mode', return_value=True), \
                    patch('services.review_ui.spatial_summary.connection', connection), \
                    patch('services.review_ui.spatial_summary.editions'):
                return subprocess.run(
                    ['node', '--import', 'tsx', 'tests/c3-c5-development.integration.ts',
                     f'http://127.0.0.1:{server.server_port}'], cwd='frontend', check=False,
                ).returncode
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    raise SystemExit(main())
