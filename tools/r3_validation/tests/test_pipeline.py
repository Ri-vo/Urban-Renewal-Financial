"""Synthetic fixtures test code, not external truth. Real replay tests are separate."""
import io
import json
import sys
from pathlib import Path
import pytest
from shapely.geometry import box, mapping

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from acquisition.http import classify, redact, capture
from processing.normalize import clean, pnu, make_pnu, parse_workbook, spatial_join, left_join_buildings, aggregate_market


@pytest.mark.parametrize('status,body,kind,outcome', [
    (401,b'Unauthorized','rest','http_error'), (429,b'quota','rest','http_error'),
    (200,b'<response><header><resultCode>30</resultCode></header></response>','rest','service_error'),
    (200,b'<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>30</returnReasonCode><errMsg>KEY</errMsg></cmmMsgHeader></OpenAPI_ServiceResponse>','rest','service_error'),
    (200,b'<ServiceExceptionReport><ServiceException>INVALID_KEY</ServiceException></ServiceExceptionReport>','capabilities','service_error'),
    (200,b'{"response":{"status":"ERROR","error":{"code":"INVALID_KEY"}}}','auth_probe','service_error'),
    (200,b'<response><header><resultCode>000</resultCode></header><body><totalCount>0</totalCount></body></response>','rest','empty'),
    (200,b'<response><header><resultCode>00</resultCode></header><body><totalCount>1</totalCount><items><item><x>1</x></item></items></body></response>','rest','success'),
    (200,b'<WFS_Capabilities/>','capabilities','capabilities'),
    (200,b'<html>login</html>','rest','invalid_schema'), (200,b'bad','xlsx','invalid_schema'),
    (200,b'<html>OA-22856</html>','catalog','catalogue_only')])
def test_response(status, body, kind, outcome):
    assert classify(status,body,kind)['outcome'] == outcome


def test_timeout_and_redaction(monkeypatch, tmp_path):
    import requests
    def fail(*args, **kwargs):
        raise requests.Timeout('key=secret-value')
    monkeypatch.setattr(requests,'get',fail)
    r = capture('test','https://example.test',{'key':'secret-value'},'rest',tmp_path/'body',('secret-value',))
    assert r['outcome'] == 'transport_error'
    assert 'secret-value' not in json.dumps(r)


def test_secret_encoding():
    assert 'secret' not in redact('key=secret&foo=bar')
    assert 'a%2Bb' not in redact('echo a%2Bb', ['a+b'])


@pytest.mark.parametrize('v',[None,123,'115301070010148000','1153010700301480000','1153010700100000000'])
def test_invalid_pnu(v):
    assert pnu(v) is None


def test_pnu_generation_requires_inputs():
    # SYNTHETIC syntax example, not verified Gocheok parcel.
    value = make_pnu('1153010700','1',148,0)
    assert pnu(value) == value
    with pytest.raises(ValueError):
        make_pnu('11530','1',148,0)
    with pytest.raises(ValueError):
        make_pnu('1153010700','0',148,0)


def feature(g, **kwargs):
    return {'geometry':mapping(g), 'crs':'EPSG:5179', **kwargs}


def test_multiple_overlapping_zones_and_uncovered():
    parcels=[feature(box(0,0,10,10),pnu='synthetic')]
    zones=[feature(box(0,0,6,10),zone_id='a'),feature(box(4,0,8,10),zone_id='b')]
    result=spatial_join(parcels,zones,'EPSG:5179')[0]
    assert len(result['zones']) == 2
    assert result['overlap_fraction'] == pytest.approx(.2)
    assert result['uncovered_fraction'] == pytest.approx(.2)


def test_spatial_rejects_crs_and_invalid_geometry():
    with pytest.raises(ValueError):
        spatial_join([],[],'EPSG:4326')
    with pytest.raises(ValueError):
        spatial_join([{'geometry':mapping(box(0,0,1,1)), 'pnu':'x','crs':'EPSG:4326'}],[],'EPSG:5179')
    from shapely.geometry import Polygon
    with pytest.raises(ValueError):
        spatial_join([feature(Polygon([(0,0),(1,1),(0,1),(1,0),(0,0)]),pnu='x')],[],'EPSG:5179')


def test_many_buildings_many_parcels_duplicate_pk():
    a,b=make_pnu('1153010700','1',148,0), make_pnu('1153010700','1',149,0)
    buildings=[{'source_id':'synthetic','building_pk':'a','pnus':[a,b]},
               {'source_id':'synthetic','building_pk':'b','pnus':[a]},
               {'source_id':'synthetic','building_pk':'b','pnus':[a]}]
    rows,duplicates=left_join_buildings([{'pnu':a},{'pnu':b},{'pnu':'unmatched'}],buildings)
    assert [len(x['buildings']) for x in rows] == [2,1,0]
    assert len(duplicates) == 1


def test_market_scope_units_cancelled_invalid():
    item={'dealYear':'2026','dealMonth':'6','dealDay':'1','dealAmount':'100,000','excluUseAr':'84','sggCd':'11530'}
    result=aggregate_market([item,{**item,'cdealType':'O'},{**item,'sggCd':'11110'},{**item,'dealDay':'32'}],'11530','202606')
    assert result['median_amount_krw'] == 1000000000
    assert (result['valid_count'],result['cancelled_count'],result['invalid_count']) == (1,1,2)
    assert aggregate_market([],'11530','202606')['median_amount_krw'] is None


def test_synthetic_workbook_header_variants(tmp_path):
    import openpyxl
    for extra_header in (False,True):
        book=openpyxl.Workbook(); sheet=book.active
        for _ in range(4): sheet.append(['CODE']+[None]*25)
        sheet.cell(1,3,'자치구'); sheet.cell(1,4,'구역명')
        if extra_header: sheet.append(['CODE']+[None]*25)
        sheet.append([1,1,'district','site']+[None]*21+[0])
        path=tmp_path/'synthetic.xlsx'; book.save(path)
        rows,audit=parse_workbook(path,'2026-06-30')
        assert len(rows)==1 and rows[0]['geometry'] is None


def test_real_response_replay():
    manifest=json.loads((ROOT/'reports/raw_manifest.json').read_text(encoding='utf8'))
    for entry in manifest:
        path=ROOT/'data/raw'/entry.get('saved_path','absent')
        if not path.exists():
            pytest.skip('Run acquisition first; raw data intentionally untracked')
        assert classify(entry['http_status'],path.read_bytes(),entry['kind'])['outcome']==entry['outcome']


def test_real_normalized_sample():
    # Tracked observed sample. Does not assert that source attributes are legally correct.
    sample=json.loads((ROOT.parents[1]/'services/data_adapter/_r3/data/processed/atlas_contract_sample.json').read_text(encoding='utf8'))
    assert sample['site']['source_code']=='1081'
    assert sample['site']['site_name']=='고척4'
    assert sample['parcel_ids'] is None and sample['geometry'] is None
    assert sample['site']['housing_total']==983


def test_committed_real_error_samples():
    import hashlib
    manifest=json.loads((ROOT/'reports/raw_manifest.json').read_text(encoding='utf8'))
    for entry in manifest:
        if entry['source'] not in ('parcel-wfs','parcel-wms','zone','land-use','building','market'):
            continue
        body=(ROOT/'data/samples'/entry['saved_path']).read_bytes()
        assert hashlib.sha256(body).hexdigest()==entry['saved_sha256']
        result=classify(entry['http_status'],body,entry['kind'])
        assert result['outcome']==entry['outcome']
        assert result['service_code']==entry['service_code']
