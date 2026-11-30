"""Release controller tests with a fake Docker CLI, never a real deployment."""
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parent
if ROOT.name == 'tests':
    ROOT = ROOT.parent
NEW = 'peak-local:' + 'a' * 40
OLD = 'peak-local:' + 'b' * 40


@pytest.mark.parametrize('compatible,fail,code,expected', [
    (NEW, True, 1, ['up:' + NEW, 'rm:' + NEW]),
    (NEW + ',' + OLD, True, 1, ['up:' + NEW, 'up:' + OLD, 'exec:' + OLD]),
    (NEW + ',' + OLD, False, 0, ['up:' + NEW, 'exec:' + NEW]),
    ('', False, 2, []),
])
def test_release_guard_and_rollback(tmp_path, compatible, fail, code, expected):
    root = tmp_path / 'install'
    root.mkdir()
    (root / 'secrets').mkdir()
    (root / 'deploy.env').write_text('')
    (root / 'runtime.env').write_text('URF_ALPHA_WORKSPACE_SECRET_FILE=/not-a-real-secret\n')
    for name in ('new', 'old'):
        bundle = root / 'releases' / name
        bundle.mkdir(parents=True)
        (bundle / 'compose.release.yaml').write_text('')
    (root / 'current').write_text(OLD + '\n' + str(root / 'releases' / 'old') + '\n')
    mock = tmp_path / 'docker'
    mock.write_text('''#!/usr/bin/env python3
import os, sys
from pathlib import Path
args = sys.argv[1:]
if args[:2] == ['image', 'inspect']:
    image = args[-1]
    if 'org.opencontainers.image.revision' in args[3]:
        print(image.split(':')[1])
    elif 'org.peak.alpha-workspace-contract' in args[3]:
        print('1' if image in os.environ['COMPATIBLE'].split(',') else '')
    sys.exit(0)
if args[0] == 'compose':
    cmd = args[args.index('-f') + 2]
    image = os.environ['PEAK_IMAGE']
    if cmd in ('up', 'exec', 'rm'):
        with Path(os.environ['MOCK_LOG']).open('a') as stream:
            stream.write(cmd + ':' + image + '\\n')
    sys.exit(1 if cmd == 'up' and image == os.environ.get('FAIL_IMAGE') else 0)
sys.exit(3)
''')
    mock.chmod(0o755)
    log = tmp_path / 'calls'
    env = dict(os.environ, PATH=str(tmp_path) + os.pathsep + os.environ['PATH'],
               COMPATIBLE=compatible, FAIL_IMAGE=NEW if fail else '', MOCK_LOG=str(log))
    result = subprocess.run(['bash', str(ROOT / 'deploy/release.sh'), str(root), NEW,
                             str(root / 'releases' / 'new')], env=env,
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == code, result.stderr
    assert (log.read_text().splitlines() if log.exists() else []) == expected
    assert (root / 'current').read_text().splitlines()[0] == (NEW if code == 0 else OLD)
