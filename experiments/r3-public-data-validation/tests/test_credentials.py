"""Only synthetic credentials; no .env values are read by tests."""
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import pytest
import requests
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config.env import load_credentials
from acquisition.http import capture, classify


def test_alias_and_single_encoding(tmp_path,monkeypatch):
    env=tmp_path/'synthetic.env'
    env.write_text('v_world_api="synthetic-vworld"\ndata_go_api="a%2Bb%2Fc%3D"\n',encoding='utf8')
    monkeypatch.delenv('VWORLD_API_KEY',raising=False)
    monkeypatch.delenv('DATA_GO_KR_SERVICE_KEY',raising=False)
    assert all(load_credentials(env).values())
    import os
    assert os.environ['VWORLD_API_KEY']=='synthetic-vworld'
    decoded=os.environ['DATA_GO_KR_SERVICE_KEY']
    assert decoded=='a+b/c='
    prepared=requests.Request('GET','https://example.test',params={'serviceKey':decoded}).prepare()
    assert parse_qs(urlsplit(prepared.url).query)['serviceKey']==[decoded]


def test_conflicting_alias_rejected(tmp_path):
    env=tmp_path/'synthetic.env'
    env.write_text('VWORLD_API_KEY=one\nv_world_api=two\n',encoding='utf8')
    with pytest.raises(ValueError,match='conflicting credential variables'):
        load_credentials(env)


def test_auth_metadata_and_echo_redaction(tmp_path,monkeypatch):
    class Response:
        status_code=200
        headers={'Content-Type':'application/xml'}
        content=b'<ServiceExceptionReport><ServiceException code="INCORRECT_KEY">synthetic-secret</ServiceException></ServiceExceptionReport>'
        text=content.decode()
    monkeypatch.setattr(requests,'get',lambda *a,**kw:Response())
    r=capture('probe','https://example.test',{'key':'synthetic-secret'},'capabilities',tmp_path/'body',('synthetic-secret',))
    assert r['authentication']=='provided'
    assert 'synthetic-secret' not in str(r)
    assert 'synthetic-secret' not in (tmp_path/'body').read_text()
    r=capture('public','https://example.test',{},'catalog',tmp_path/'public',('synthetic-secret',))
    assert r['authentication']=='absent'


@pytest.mark.parametrize('status,code',[(403,'30'),(503,'05')])
def test_gateway_code_preserved(status,code):
    body=f'<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>{code}</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>'.encode()
    result=classify(status,body,'rest')
    assert result['outcome']=='http_error' and result['service_code']==code


@pytest.mark.parametrize('body,outcome,code',[
    (b'{"body":{},"header":{"resultCode":"00","resultMsg":"NORMAL SERVICE"}}','invalid_schema','00'),
    (b'{"body":{"totalCount":0},"header":{"resultCode":"00"}}','empty','00'),
    (b'{"body":{"totalCount":1,"items":{"item":{"pk":"synthetic"}}},"header":{"resultCode":"00"}}','success','00'),
    (b'{"body":{"totalCount":1},"header":{"resultCode":"00"}}','invalid_schema','00'),
    (b'','invalid_schema',None),
])
def test_json_service_result_and_incomplete_body(body,outcome,code):
    result=classify(200,body,'rest')
    assert result['outcome']==outcome and result['service_code']==code


def test_keyed_observed_body_integrity():
    import hashlib
    import json
    root=Path(__file__).resolve().parents[1]
    entries=json.loads((root/'reports/keyed-20261105/raw_manifest.json').read_text(encoding='utf8'))
    assert len(entries)==30
    for entry in entries:
        if not entry['body_committed']:
            continue
        body=(root/entry['sample_path']).read_bytes()
        assert hashlib.sha256(body).hexdigest()==entry['saved_sha256']
        result=classify(entry['http_status'],body,entry['kind'])
        assert result['outcome']==entry['outcome']
        assert result['service_code']==entry['service_code']
