"""Create a separately versioned closed-scope, assumed financial scenario."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
source = HERE / 'fixtures/gocheok4.scenario.v1.json'
request = json.loads(source.read_bytes())
request['plan'].update(plan_id='p33-data-gocheok4-scenario-v2', version=2,
                       source_version='p33-data-gocheok4-v2')
request['scenario'].update(plan_id=request['plan']['plan_id'],
                           scenario_id='p33-data-gocheok4-scenario-v2',
                           version=2, plan_version=2)
request['budget']['coverage'] = 'declared_complete'
request['budget']['scope_note'] = (
    'Closed research account only. Initial 576 advertised units assumed sold and collected in full; '
    'construction 300bn KRW assumed; each other modeled economic revenue and cost category '
    'assumed zero for this account. Debt 30bn and 500bps assumed. '
    'Excluded actual categories remain unknown. Not an actual project budget or realized profit.')
target = HERE / 'fixtures/gocheok4.scenario.v2.json'
target.write_bytes((json.dumps(request, ensure_ascii=False, indent=2) + '\n').encode())
(HERE / 'fixture_manifest_v2.json').write_text(json.dumps({
    'version': 2,
    'source_fixture_sha256': hashlib.sha256(source.read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
    'fixtures_lf_sha256': {target.name: hashlib.sha256(target.read_bytes()).hexdigest()},
    'limitations': 'Declared complete only for an assumed closed research account.'
}, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
