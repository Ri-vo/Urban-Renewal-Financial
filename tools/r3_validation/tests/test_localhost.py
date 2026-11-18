"""Localhost-domain classification, decoding, actual feature integrity and joins."""
import hashlib
import json
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from acquisition.http import capture,classify


def test_wms_capabilities_exception_format_is_not_error():
    body=b'<WMS_Capabilities xmlns="http://www.opengis.net/wms"><Capability><Exception><Format>XML</Format></Exception></Capability></WMS_Capabilities>'
    assert classify(200,body,'capabilities')['outcome']=='capabilities'


def test_feature_type_schema():
    assert classify(200,b'<xsd:schema xmlns:xsd="http://www.w3.org/2001/XMLSchema"/>','schema')['outcome']=='schema'


@pytest.mark.parametrize('body,outcome,count',[
    ({'type':'FeatureCollection','features':[]},'empty',0),
    ({'type':'FeatureCollection','features':[{'type':'Feature','properties':{},'geometry':None}]},'success',1),
    ({'response':{'status':'NOT_FOUND','record':{'total':'0','current':'0'}}},'empty',0),
    ({'response':{'status':'OK','record':{'total':'1'},'result':{'featureCollection':{'features':[{'type':'Feature','properties':{},'geometry':None}]}}}},'success',1),
])
def test_feature_results(body,outcome,count):
    result=classify(200,json.dumps(body).encode(),'features')
    assert result['outcome']==outcome and result['record_count']==count


def test_provider_non_utf8_json_decoded_before_classification(tmp_path,monkeypatch):
    import requests
    response=requests.Response();response.status_code=200
    response.encoding='euc-kr'
    response._content=json.dumps({'response':{'status':'ERROR','error':{'code':'INVALID_RANGE','text':'검색 조건 필요'}}},ensure_ascii=False).encode('euc-kr')
    response.headers['Content-Type']='application/json; charset=EUC-KR'
    monkeypatch.setattr(requests,'get',lambda *a,**kw:response)
    result=capture('synthetic','https://example.test',{},'auth_probe',tmp_path/'body')
    assert result['outcome']=='service_error' and result['service_code']=='INVALID_RANGE'
    assert classify(200,(tmp_path/'body').read_bytes(),'auth_probe')['outcome']=='service_error'


def test_observed_localhost_control_and_spatial_sample():
    root=Path(__file__).resolve().parents[1]
    entries=json.loads((root/'reports/localhost-20261105/raw_manifest.json').read_text(encoding='utf8'))
    assert len(entries)==19
    for entry in entries:
        body=(root/entry['sample_path']).read_bytes()
        assert hashlib.sha256(body).hexdigest()==entry['saved_sha256']
        assert classify(entry['http_status'],body,entry['kind'])['outcome']==entry['outcome']
    control=next(e for e in entries if e['source']=='wfs-control')
    actual=next(e for e in entries if e['source']=='wfs-localhost')
    assert control['service_code']=='INCORRECT_KEY' and actual['outcome']=='capabilities'
    assert {**control['params'],'domain':'http://localhost'}==actual['params']
    sample=json.loads((root.parents[1]/'services/data_adapter/_r3/data/processed/localhost_parcel_zone_sample.json').read_text(encoding='utf8'))
    assert len(sample['parcels'])==3 and len(sample['urban_zones'])==13
    assert all(r['zones'] for r in sample['intersections'])
    assert sample['area_reference_comparison'] is None


def test_main_acquisition_domain_only_sent_to_vworld(tmp_path,monkeypatch):
    import run
    recorded=[]
    def fake_capture(source,endpoint,params,kind,output,secrets):
        recorded.append((endpoint,dict(params)))
        return {'source':source,'http_status':200,'outcome':'synthetic'}
    monkeypatch.setattr(run,'capture',fake_capture)
    contract={'snapshots':[],'market':{'lawd_cd':'11530','deal_ymd':'202606'}}
    run.acquire(tmp_path,tmp_path,contract,'http://localhost')
    assert all(params.get('domain')=='http://localhost' for url,params in recorded if 'api.vworld.kr' in url)
    assert all('domain' not in params for url,params in recorded if 'api.vworld.kr' not in url)
