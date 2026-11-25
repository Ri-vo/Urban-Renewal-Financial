"""Targeted follow-up, independent of the frozen v1 acquisition log."""
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import sys

from dotenv import dotenv_values
from acquire import HERE, ROOT, run, load_credentials

env_file = ROOT.parent.parent / '.env'
raw = ROOT.parent.parent / 'tmp/p33-data-followup-20261125'
raw.mkdir(parents=True, exist_ok=True)
values = dotenv_values(env_file, interpolate=False)
load_credentials(env_file)
secrets = {v for v in [*values.values(), os.getenv('DATA_GO_KR_SERVICE_KEY')] if v and len(v) >= 8}
jobs = [
 ('apply_initial_api_gateway', 'https://apis.data.go.kr/1613000/ApplyhomeInfoDetailSvc/v1/getAPTLttotPblancDetail',
  {'page': 1, 'perPage': 10, 'cond[HOUSE_MANAGE_NO::EQ]': '2025000164'}, ('serviceKey', 'DATA_GO_KR_SERVICE_KEY')),
 ('apply_type_api_gateway', 'https://apis.data.go.kr/1613000/ApplyhomeInfoDetailSvc/v1/getAPTLttotPblancMdl',
  {'page': 1, 'perPage': 10, 'cond[HOUSE_MANAGE_NO::EQ]': '2025000164'}, ('serviceKey', 'DATA_GO_KR_SERVICE_KEY')),
 ('seoul_plan_archive', 'https://news.seoul.go.kr/citybuild/archives/531474', {'listPage': 8}, None),
 ('notice_mirror', 'https://files-scs.pstatic.net/2023/09/01/3LhUXzuAmo/%EC%8B%A0%EB%8B%B910%EA%B5%AC%EC%97%AD_%EC%A0%95%EB%B9%84%EA%B5%AC%EC%97%AD%EC%A7%80%EC%A0%95_20230622.pdf', {}, None),
 ('land_notice_2026', 'https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp', {'seq': '636884'}, None),
]
results = [run(job, raw, secrets) for job in jobs]
(HERE / 'acquisition_followup.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
