"""#404 local UI replay: retained project records + real API/session implementation, no live DB.
Run from repository root: python tests/finance_evidence_404_server.py
The local direct-input entry is replaced ONLY in this test server by the retained Gocheok seed.
"""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from copy import deepcopy
from services.review_ui.server import create_server
from services.review_ui import project_review, identification
from services.source_geo.redevelopment_seed import CATALOG_EDITION, reviewed_seed
from services.x1_consumer.sessions import SessionStore

cid = CATALOG_EDITION + ':806'
row, site, source, request, spatial, finance = reviewed_seed(cid)
catalog = dict(raw_fields=row['raw_fields'], reference_date=row['source_snapshot']['reference_date'], url=row['source_snapshot']['url'])
fields = dict(site=site, source_version=source['source_version'], request=request, spatial=spatial, finance=finance,
              legal_notice_evidence=source.get('legal_notice_evidence'))
evidence = dict(binding=dict(official_project_id='530900000056X73', site_id=site['site_id'], review_key='806'),
                fields=fields, observations=[], notices=[])
# Same isolated provider boundary used by test_project_review_field_keys.py; no backend production code changes.
project_review.database_mode = lambda: True
project_review.project_evidence = lambda _: (deepcopy(catalog), deepcopy(evidence))
identification.project_relationships = lambda _: dict(state='unavailable', catalog_edition=CATALOG_EDITION, relationships=[])
inspection, initial = project_review.inspect_project(cid)

def factory(_case):
    return project_review.build_project(deepcopy(inspection['response']), deepcopy(initial))

server = create_server('127.0.0.1', 18804, management_memory=True)
server.sessions = SessionStore(factory)
print('Recorded replay only: http://127.0.0.1:18804/#/finance', flush=True)
server.serve_forever()
