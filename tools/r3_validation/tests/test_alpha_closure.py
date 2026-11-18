"""Safety checks for the revised Alpha handoff, independent of full-district GIS."""
import csv
import json
from pathlib import Path
import jsonschema

ROOT=Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT/path).read_text(encoding='utf8'))


def test_handoff_uses_current_b1_field_schema_and_retains_unknowns():
    handoff=read('data/processed/r3_alpha_handoff.json')
    schema=json.loads((ROOT.parents[1]/'services/data_adapter/schema.json').read_text(encoding='utf8'))
    validator=jsonschema.Draft202012Validator({'$ref':'#/$defs/field','$defs':schema['$defs']})
    fields=handoff['field_examples']
    for group in fields.values():
        for field in group.values():
            validator.validate(field)
            if field['value'] is None:
                assert field['evidence']['status']=='unknown'
                assert field['evidence']['limitations']
    assert fields['building']['pnu']['evidence']['status']=='derived'
    assert fields['parcel']['pnu']['evidence']['status']=='observed'
    for key in ('parcel_ids','geometry','legal_site_area_m2','authoritative_rule','land_price_krw_m2','development_revenue_krw'):
        assert fields['site'][key]['value'] is None
    assert fields['market']['valid_count']['value']==296
    assert fields['market']['cancelled_count']['value']==6
    assert fields['market']['median_amount_krw']['value']==731500000


def test_each_source_has_explicit_production_hold_owner_and_due_gate():
    rows=list(csv.DictReader((ROOT/'reports/source_matrix.csv').open(encoding='utf-8-sig')))
    assert {r['source_id'] for r in rows}=={'OA-22856','15123899','15123895','15123973','15134735','15126469'}
    for row in rows:
        assert row['catalogue_url'].startswith('https://')
        assert row['development_approval']
        assert row['production_publish_enabled']=='false'
        assert row['restriction_owner']=='service_account_owner+B1_data_governance'
        assert row['verify_before']=='before_production_launch_or_public_redistribution'
        assert 'unverified' in row['production_quota']
        assert 'unverified' in row['cache_redistribution']
    assert next(r for r in rows if r['source_id']=='15123973')['development_access']=='observed_normal_empty'


def test_fallback_does_not_turn_partial_geometry_into_site_or_legal_truth():
    handoff=read('data/processed/r3_alpha_handoff.json')
    assert handoff['consumers']==['B1','X1','DEV2']
    assert not handoff['production_enabled']
    assert {p['class'] for p in handoff['policies'].values()}=={'A','B','C','D'}
    assert handoff['policies']['missing_official_site']['class']=='C'
    assert handoff['policies']['legal_decision_and_missing_source']['class']=='D'
    assert not handoff['g1_handoff']['blocks_r3']
    assert handoff['g1_handoff']['task'].endswith('40ffdcc06fc781bc9654f4030c94f6fa')
    assert 'synthetic' in handoff['error_scenarios']['transport_timeout']


def test_closure_retains_sample_denominators_and_unavailable_metrics():
    audit=read('reports/closure-20261105/offline_verification.json')
    assert audit['public_data_api_calls']==0
    assert audit['verified_response_bodies']==audit['unique_body_paths']==63
    assert [r['expected_rows'] for r in audit['oa']]==[472,496]
    assert audit['building_records']==10 and audit['building_zero_site_area']==7
    assert audit['building_road_address_present']==3
    assert audit['market_query_total']==302 and audit['market_pages']==4
    assert audit['market']['population_coverage'] is None
    assert (audit['parcel_geometry_valid'],audit['parcel_geometry_n'])==(3,3)
    assert (audit['zone_geometry_valid'],audit['zone_geometry_n'])==(13,13)
    assert audit['source_crs']=='EPSG:4326' and audit['join_crs']=='EPSG:5179'
    assert set(audit['unavailable_metrics'])=={'independent_pnu_match','site_spatial_coverage','area_relative_error','api_source_freshness'}
    assert all(audit['unavailable_metrics'].values())
