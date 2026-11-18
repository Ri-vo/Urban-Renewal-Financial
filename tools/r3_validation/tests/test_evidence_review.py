"""New real responses validate extraction and diagnosis, not legal/source ground truth."""
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from processing.normalize import aggregate_market
from validation.review_market import items_from_body
from acquisition.http import classify

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'reports/review-20261105'


def test_real_exact_market_service_and_complete_pages():
    entries=json.loads((REPORT/'market_manifest.json').read_text(encoding='utf8'))
    assert len(entries)==4 and [e['record_count'] for e in entries]==[100,100,100,2]
    rows=[]
    for i,e in enumerate(entries,1):
        assert e['endpoint']=='https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade'
        assert e['params']['LAWD_CD']=='11530' and e['params']['DEAL_YMD']=='202606' and e['params']['pageNo']==str(i)
        assert e['params']['serviceKey']=='[REDACTED]'
        body=(ROOT/e['sample_path']).read_bytes()
        assert hashlib.sha256(body).hexdigest()==e['saved_sha256']
        assert classify(200,body,'rest')['service_code']=='000'
        rows.extend(items_from_body(body))
    assert len(rows)==302
    result=aggregate_market(rows,'11530','202606')
    assert (result['valid_count'],result['cancelled_count'],result['invalid_count'])==(296,6,0)
    assert result['median_amount_krw']==731500000
    assert result['population_coverage'] is None


@pytest.mark.parametrize('area',['NaN','Infinity','-10'])
def test_market_invalid_area_excluded(area):
    record={'dealYear':'2026','dealMonth':'6','dealDay':'1','dealAmount':'100','excluUseAr':area,'sggCd':'11530'}
    assert aggregate_market([record],'11530','202606')['invalid_count']==1


def test_real_pnu_alternatives_do_not_prove_missing_geometry():
    audit=json.loads((REPORT/'pnu_diagnosis.json').read_text(encoding='utf8'))
    assert len(audit)==9 and sum(x['current_bubun_count']>0 for x in audit)==3
    missing=[x for x in audit if not x['current_bubun_count']]
    assert len(missing)==6 and all(x['alternative_data_count']==0 for x in missing)
    assert all(x['bonbun_error']=='InvalidParameterValue' for x in audit)
    schema=ET.fromstring((ROOT/'data/samples/review-bonbun-schema.xml').read_bytes())
    assert 'pnu' not in {e.attrib.get('name') for e in schema.iter() if e.tag.split('}')[-1]=='element'}
    parent9=next(x for x in audit if x['candidate_pnu']=='1153010600100090000')
    assert set(parent9['same_main_number_current_pnus'])=={'1153010600100090005','1153010600100090007'}
    controls=json.loads((REPORT/'zero_subnumber_manifest.json').read_text(encoding='utf8'))
    assert controls[0]['record_count']==5 and controls[0]['total_count']==87
    control_body=json.loads((ROOT/controls[0]['sample_path']).read_text(encoding='utf8'))
    assert all(f['properties']['pnu'].endswith('0000') for f in control_body['features'])
    for name in ('parcel_manifest.json','parcel_prefix_manifest.json','alternative_manifest.json','bonbun_inspection_manifest.json','zero_subnumber_manifest.json'):
        for e in json.loads((REPORT/name).read_text(encoding='utf8')):
            body=(ROOT/e['sample_path']).read_bytes()
            assert hashlib.sha256(body).hexdigest()==e['saved_sha256']
            assert classify(e['http_status'],body,e['kind'])['outcome']==e['outcome']


def test_official_boundary_fallback_evidence():
    docs=json.loads((REPORT/'source_documents.json').read_text(encoding='utf8'))
    assert any(d.get('name')=='seoul3480.pdf' and d['http_status']==200 and d['bytes']>30000000 for d in docs)
    assert any(d.get('name')=='eum2018.pdf' and d['http_status']==500 for d in docs)
    assert (ROOT/'data/samples/review-gocheok-boundary-2018.png').read_bytes().startswith(b'\x89PNG')
