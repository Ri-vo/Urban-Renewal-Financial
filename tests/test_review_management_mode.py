"""Local server CLI management mode is explicit and never persistent."""
import json
import os
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest


@pytest.mark.parametrize('mode', ['unconfigured', 'flag', 'environment'])
def test_loopback_management_mode(mode, tmp_path):
    env = {key: value for key, value in os.environ.items()
           if key.upper() != 'URF_MANAGEMENT_MEMORY'}
    command = [sys.executable, '-B', '-m', 'services.review_ui.server', '--port', '0']
    if mode == 'flag':
        command.append('--management-memory')
    elif mode == 'environment':
        env['URF_MANAGEMENT_MEMORY'] = '1'
    with (tmp_path / 'server.stderr').open('w', encoding='utf-8') as log, subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=log, text=True, encoding='utf-8', env=env,
    ) as server:
        try:
            ready = server.stdout.readline()
            assert ready.startswith('Review UI: ')
            url = ready.removeprefix('Review UI: ').strip().rstrip('/') + '/api/management/projects'
            if mode == 'unconfigured':
                with pytest.raises(HTTPError) as failure:
                    urlopen(url, timeout=5)
                with failure.value as response:
                    assert response.code == 503
                    assert json.load(response)['error'] == 'management_storage_unconfigured'
            else:
                with urlopen(url, timeout=5) as response:
                    assert response.code == 200
                    assert json.load(response) == []
        finally:
            server.terminate()
            server.wait(timeout=10)
