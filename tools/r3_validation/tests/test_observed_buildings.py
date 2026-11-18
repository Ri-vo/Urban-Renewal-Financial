"""Validate successful response parsing without claiming site/legal accuracy."""
import hashlib
import json
import sys
from io import StringIO
from pathlib import Path
import pytest
from dotenv import dotenv_values
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from acquisition.http import classify
from processing.normalize import normalize_buildings


@pytest.mark.parametrize('value',['synthetic-vworld-key','synthetic+portal/value==','synthetic%2Bencoded%3D'])
def test_quotes_do_not_change_key(value):
    plain=dotenv_values(stream=StringIO('key='+value),interpolate=False)['key']
    quoted=dotenv_values(stream=StringIO('key="'+value+'"'),interpolate=False)['key']
    assert plain==quoted==value


def test_source_component_pnu_is_derived_not_independent():
    raw={'mgmBldrgstPk':'synthetic','sigunguCd':'11530','bjdongCd':'10600','platGbCd':'0','bun':'0001','ji':'0000','platArea':'0','archArea':'100','totArea':'200','newPlatPlc':''}
    evidence={'retrieved_at':'2026-11-05T00:00:00+00:00','endpoint':'https://example.test','response_sha256':'synthetic'}
    row=normalize_buildings([raw],evidence)[0]
    assert row['pnu']=='1153010600100010000' and row['pnu_status']=='derived'
    assert row['independent_pnu_match'] is None and row['site_membership']=='not_verified'
    assert row['site_area_m2']==0 and row['road_address'] is None
    assert normalize_buildings([{**raw,'platGbCd':'2'}],evidence)[0]['pnu'] is None


@pytest.mark.parametrize('area',['NaN','inf','-1'])
def test_invalid_area_is_unknown(area):
    evidence={'retrieved_at':'2026-11-05','endpoint':'https://example.test','response_sha256':'synthetic'}
    assert normalize_buildings([{'platArea':area}],evidence)[0]['site_area_m2'] is None


def test_successful_observed_building_sample():
    root=Path(__file__).resolve().parents[1]
    entries=json.loads((root/'reports/quoted-20261105/raw_manifest.json').read_text(encoding='utf8'))
    for entry in entries:
        if not entry['body_committed']:
            continue
        body=(root/entry['sample_path']).read_bytes()
        assert hashlib.sha256(body).hexdigest()==entry['saved_sha256']
        assert classify(entry['http_status'],body,entry['kind'])['outcome']==entry['outcome']
    observed=json.loads((root.parents[1]/'services/data_adapter/_r3/data/processed/building_dong_observed_sample.json').read_text(encoding='utf8'))
    assert len(observed['records'])==10 and observed['total_count']==2978
    assert all(r['site_membership']=='not_verified' for r in observed['records'])
