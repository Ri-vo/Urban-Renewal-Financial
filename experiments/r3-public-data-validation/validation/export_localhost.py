"""Export actual localhost-domain evidence and spatial joins for bounded observed samples."""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from pyproj import Transformer
from shapely.geometry import shape,mapping
from shapely.ops import transform
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run import ROOT,dump,table
from acquisition.http import classify
from processing.normalize import spatial_join


def main():
    out=ROOT/'reports/localhost-20261105';entries=[]
    for folder,file in [('localhost-param-20261105','raw_manifest.json'),('localhost-features-20261105','schema_manifest.json'),('localhost-features-20261105','feature_manifest.json'),('localhost-zones-20261105','raw_manifest.json')]:
        for index,record in enumerate(json.loads((ROOT/'runs'/folder/'reports'/file).read_text(encoding='utf8'))):
            body=(ROOT/'runs'/folder/'data/raw'/record['saved_path']).read_bytes()
            assert hashlib.sha256(body).hexdigest()==record['saved_sha256']
            entry={**record,'original_classification':{k:record.get(k) for k in ('outcome','service_code','record_count')},'stage':folder}
            entry.update(classify(entry['http_status'],body,entry['kind']))
            # Capabilities echo a key in service URLs; capture redacts that response before export.
            name='localhost-'+folder.replace('localhost-','')+'-'+record['saved_path']
            (ROOT/'data/samples'/name).write_bytes(body)
            entry['sample_path']='data/samples/'+name
            entries.append(entry)
    dump(out/'raw_manifest.json',entries)
    parcel_entries=[e for e in entries if e['source'].startswith('parcel-') and e['kind']=='features']
    parcels=[];lookups=[]
    for e in parcel_entries:
        body=json.loads((ROOT/e['sample_path']).read_text(encoding='utf8'))
        matches=[f for f in body['features'] if f['properties'].get('pnu')==e['candidate_pnu']]
        lookups.append({'candidate_pnu':e['candidate_pnu'],'returned_count':len(body['features']),
                        'exact_match_count':len(matches),'reason':'matched' if matches else 'source_returned_zero_features;reason_unknown'})
        for f in matches:
            parcels.append({'pnu':f['properties']['pnu'],'geometry':f['geometry'],'crs':'EPSG:4326','properties':f['properties'],
                            'source_url':e['endpoint'],'retrieved_at':e['retrieved_at'],'source_sha256':e['response_sha256'],
                            'site_membership':'not_verified'})
    zone_entry=next(e for e in entries if e['stage']=='localhost-zones-20261105' and e['source']=='zone')
    zone_body=json.loads((ROOT/zone_entry['sample_path']).read_text(encoding='utf8'))
    zones=[{'zone_id':f.get('id',str(i)),'geometry':f['geometry'],'properties':f['properties'],'crs':'EPSG:4326'} for i,f in enumerate(zone_body['response']['result']['featureCollection']['features'])]
    valid_parcels=[p for p in parcels if shape(p['geometry']).is_valid and not shape(p['geometry']).is_empty]
    valid_zones=[z for z in zones if shape(z['geometry']).is_valid and not shape(z['geometry']).is_empty]
    converter=Transformer.from_crs('EPSG:4326','EPSG:5179',always_xy=True)
    def projected(item):
        geometry=shape(item['geometry'])
        if not (120<geometry.bounds[0]<=geometry.bounds[2]<140 and 30<geometry.bounds[1]<=geometry.bounds[3]<45):
            raise ValueError('unexpected source coordinate axes')
        return {**item,'geometry':mapping(transform(converter.transform,geometry)),'crs':'EPSG:5179'}
    intersections=spatial_join([projected(p) for p in valid_parcels],[projected(z) for z in valid_zones],'EPSG:5179')
    building_sample=json.loads((ROOT/'data/processed/building_dong_observed_sample.json').read_text(encoding='utf8'))
    observed_ids={p['pnu'] for p in parcels}
    building_join=[{'building_pk':b['building_pk'],'derived_pnu':b['pnu'],'cadastral_feature_matched':b['pnu'] in observed_ids,
                    'site_membership':'not_verified'} for b in building_sample['records']]
    dump(ROOT/'data/processed/localhost_parcel_zone_sample.json',{'scope':'Gocheok building first-page source-derived PNU lookup; NOT Gocheok4 boundary',
         'parcels':parcels,'urban_zones':[{k:v for k,v in z.items() if k!='geometry'} | {'geometry_source':zone_entry['sample_path'],'source_feature_index':i} for i,z in enumerate(zones)],'join_crs':'EPSG:5179','intersections':intersections,
         'building_join':building_join,'legal_accuracy':'not_verified','area_reference_comparison':None,
         'zone_scope':'LT_C_UQ111 urban zoning only; no complete legal overlay claim'})
    dump(out/'pnu_lookup_audit.json',lookups)
    metrics=[]
    def metric(name,n,d,note):
        metrics.append({'metric':name,'numerator':n,'denominator':d,'value':n/d if n is not None and d else None,
                        'scope':'bounded_Gocheok_sample_not_site_population','note':note})
    metric('parcel_request_valid_response',sum(e['outcome'] in ('success','empty') for e in parcel_entries),len(parcel_entries),'normal empty features are valid responses')
    metric('cross_source_PNU_lookup_match',sum(x['exact_match_count']>0 for x in lookups),len(lookups),'building-derived candidates to cadastral source; NOT independent truth/site population')
    metric('building_record_to_parcel_match',sum(b['cadastral_feature_matched'] for b in building_join),len(building_join),'multiple building records may share a derived PNU')
    metric('parcel_geometry_validity',len(valid_parcels),len(parcels),'Shapely validity; not survey/legal accuracy')
    metric('zone_geometry_validity',len(valid_zones),len(zones),'invalid originals excluded, never silently repaired')
    metric('parcel_has_urban_zone_intersection',sum(bool(x['zones']) for x in intersections),len(intersections),'bounded sample; multiple urban zones preserved')
    for name in ('site_spatial_coverage','independent_PNU_match','area_relative_error','source_freshness'):
        metric(name,None,None,'independent site list/areas/reference dates absent; do not substitute historic zoning dates')
    table(out/'quality_metrics.csv',metrics)
    dump(out/'summary.json',{'requests':len(entries),'domain_parameter':'http://localhost','domainless_control':'INCORRECT_KEY',
         'capabilities_successes':sum(e['outcome']=='capabilities' for e in entries),'schema_successes':sum(e['outcome']=='schema' for e in entries),
         'candidate_pnus':len(lookups),'matched_pnus':sum(x['exact_match_count']>0 for x in lookups),'returned_parcel_features':len(parcels),
         'urban_zone_features':len(zones),'valid_parcel_geometries':len(valid_parcels),'valid_zone_geometries':len(valid_zones),
         'matched_building_records':sum(b['cadastral_feature_matched'] for b in building_join),
         'land_use_outcome':next(e['outcome'] for e in entries if e['source']=='land-use'),'site_boundary':None,
         'note':'Controlled domain parameter comparison resolves VWorld authentication. API URL remains https://api.vworld.kr; no fake Origin/Referer headers or unrelated domains were used.'})
    print((out/'summary.json').read_text(encoding='utf8'))


if __name__=='__main__':
    main()
