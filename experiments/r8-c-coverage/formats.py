"""Inspect real source formats and derive jurisdiction/stage capability matrices.

This is an evidence inspector, not a boundary extraction/validation engine.
Public rebuild uses sanitized inspections; exact byte inspection needs private originals.
"""
import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from measure import HERE,ROOT,PROVINCES,STAGES,catalog,load,dump,digest,now

FORMAT_NAMES=['CSV','XLSX','HTML','JSON_metadata','GeoJSON','XML_GML','SHP','GeoPackage',
              'PDF_vector_or_mixed','PDF_raster','JPG','PNG','WMS_image']


def semantic_hash(value):
    return digest(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())


def detect(data):
    """Content first. A .pdf URL returning error HTML is HTML, never PDF."""
    raw=data.lstrip()
    if raw.startswith(b'%PDF-'):return 'PDF'
    if raw.startswith(b'\xff\xd8\xff'):return 'JPG'
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):return 'PNG'
    if raw.startswith(b'SQLite format 3\x00'):return 'SQLite_candidate'
    if raw.startswith(b'PK\x03\x04'):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names={n.lower() for n in z.namelist()}
                if any(n.endswith('.shp') for n in names):return 'SHP'
                if '[content_types].xml' in names and any(n.startswith('xl/') for n in names):return 'XLSX'
        except zipfile.BadZipFile: return 'invalid_zip'
        return 'ZIP_uninspected_contents'
    if raw[:100].lower().startswith((b'<!doctype html',b'<html')):return 'HTML'
    if raw.startswith((b'{',b'[')):
        try:
            d=json.loads(raw)
            return 'GeoJSON' if isinstance(d,dict) and d.get('type') in ('FeatureCollection','Feature') else 'JSON_metadata'
        except ValueError:return 'invalid_json'
    if raw.startswith(b'<'):
        try:
            root=ET.fromstring(raw)
            if root.tag.split('}')[-1].lower()=='html':return 'HTML'
            return 'XML_GML' if b'http://www.opengis.net/gml' in raw else 'XML_metadata'
        except ET.ParseError:return 'invalid_xml'
    if raw.startswith(bytes.fromhex('d0cf11e0a1b11ae1')):return 'OLE_document'
    return 'unknown'


def inspect_file(path,metadata):
    data=path.read_bytes()
    expected=metadata.get('saved_sha256',metadata.get('sha256'))
    if not expected or digest(data)!=expected: raise ValueError('source hash mismatch: '+metadata['id'])
    result={**metadata,'actual_sha256':digest(data),'bytes_inspected':len(data),'format':detect(data),
            'inspected_at':now(),'geometry_available':False,'crs':None,'official_boundary_verified':False,
            'notice_version_linkage':'not_independently_verified','independent_reference_points_n':0,
            'independent_checkpoints_n':0,'positional_rmse_m':None,
            'error_limitation':'No independently surveyed, same-version control/check points; positional accuracy is not measurable.',
            'source_coordinates_exported':False,'derived_boundary':None}
    kind=result['format']
    if kind=='GeoJSON':
        d=json.loads(data);features=d.get('features',[]) if d.get('type')=='FeatureCollection' else [d]
        result.update(feature_count=len(features),geometry_available=any(f.get('geometry') for f in features),
                      geometry_types=dict(Counter((f.get('geometry') or {}).get('type','null') for f in features)),
                      crs=(d.get('crs') or {}).get('properties',{}).get('name'),
                      schema_fields=sorted({k for f in features for k in (f.get('properties') or {})}),
                      meaning='native_geometry_not_authoritative_legal_boundary')
        result['observed_update_dates']=sorted({str(f.get('properties',{}).get('last_updt_dt')) for f in features if f.get('properties',{}).get('last_updt_dt')})
        result['observed_notice_dates']=sorted({str(f.get('properties',{}).get('ntfc_de')) for f in features if f.get('properties',{}).get('ntfc_de')})
        result['drawing_identifier_present_count']=sum(bool(f.get('properties',{}).get('manage_no')) for f in features)
        result['date_limitation']='Source feed, price assessment and notice dates do not identify independently verified legal effect/currentness.'
    elif kind=='JSON_metadata':
        d=json.loads(data)
        result.update(schema_fields=sorted(d) if isinstance(d,dict) else [],meaning='administrative_or_planning_attributes_not_geometry')
    elif kind=='XML_GML':
        root=ET.fromstring(data)
        tags=Counter(n.tag.split('}')[-1] for n in root.iter())
        geometry_tags=('Polygon','MultiPolygon','MultiSurface','Surface','LineString','Point')
        crs=sorted({n.attrib['srsName'] for n in root.iter() if n.attrib.get('srsName')})
        result.update(root_schema=root.tag,feature_count=tags['featureMember']+tags['member'],
                      geometry_available=any(tags[t] for t in geometry_tags),
                      geometry_types={t:tags[t] for t in geometry_tags if tags[t]},crs=crs,
                      schema_fields=sorted(tags),meaning='GML_features_are_not_WFS_GetCapabilities_or_notice_verification')
        result['observed_layers']=sorted(k for k in tags if re.fullmatch(r'dt_d\d+',k))
        result['redevelopment_layer_present']=bool(set(result['observed_layers']) & {'dt_d027','dt_d028','dt_d029'})
        if not result['redevelopment_layer_present']:
            result['meaning']='Default non-target planning layers: GML format evidence only, not redevelopment geometry coverage.'
    elif kind=='SHP':
        import shapefile
        from pyproj import CRS
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            shp=next(n for n in z.namelist() if n.lower().endswith('.shp'));base=shp[:-4]
            crs=CRS.from_wkt(z.read(base+'.prj').decode()) if base+'.prj' in z.namelist() else None
            reader=shapefile.Reader(shp=io.BytesIO(z.read(shp)),shx=io.BytesIO(z.read(base+'.shx')),
                                   dbf=io.BytesIO(z.read(base+'.dbf')),encoding='cp949')
            fields=[f[0] for f in reader.fields[1:]]
            # Reuse G1's exact control selection. No source vertices/records are published.
            selected=[r for r in reader.iterRecords() if 'DGM_NM' in fields and r['DGM_NM']=='고척4' and str(r['SIGNGU_SE'])=='11530']
            result.update(geometry_available=reader.numRecords>0,feature_count=reader.numRecords,
                          shape_type=reader.shapeTypeName,schema_fields=fields,crs=crs.to_string() if crs else None,
                          required_sidecars=['.shp','.shx','.dbf','.prj'],
                          control_matches=len(selected),control_notice_ids=[r['NTFC_SN'] or None for r in selected],
                          control_drawing_ids=[r['DRAWING_NO'] or None for r in selected],
                          meaning='official_publisher_reference_SHP_with_unverified_notice_link_and_restricted_rights')
    elif kind=='PDF':
        import pdfplumber
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(data))
        selected=metadata.get('inspect_pages_1based') or list(range(1,len(reader.pages)+1))
        rows=[]
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for number in selected:
                page=pdf.pages[number-1];objects=reader.pages[number-1]
                images=page.images
                largest=max(((im['x1']-im['x0'])*(im['y1']-im['y0'])/(page.width*page.height) for im in images),default=0)
                geo=any(key in objects for key in ('/VP','/LGIDict','/Measure'))
                rows.append({'page':number,'text_characters':len(page.chars),'lines':len(page.lines),
                             'curves':len(page.curves),'rectangles':len(page.rects),'images':len(images),
                             'largest_image_page_fraction':largest,'geospatial_page_tags_present':geo})
        primitives=sum(p['lines']+p['curves']+p['rectangles'] for p in rows)
        result.update(format='PDF_vector_or_mixed' if primitives or any(p['text_characters'] for p in rows) else 'PDF_raster' if any(p['images'] for p in rows) else 'PDF_empty',
                      total_pages=len(reader.pages),inspected_pages=rows,vector_primitives=primitives,
                      embedded_geospatial_tags=any(p['geospatial_page_tags_present'] for p in rows),
                      geometry_available=False,pdf_vector_paths_available=primitives>0,
                      meaning='PDF_page_paths_include_glyph_outlines_tables_and_frames; they_are_not_GIS_boundary_geometry',
                      vector_extraction_decision='No boundary extraction: semantic boundary selection, CRS, independent version/control/checkpoints absent.')
    elif kind in ('JPG','PNG'):
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            geo_tags=[k for k in image.getexif() if k in (34853,34735,33922,33550)]
            result.update(pixel_dimensions=list(image.size),mode=image.mode,dpi=image.info.get('dpi'),
                          geospatial_tags_present=bool(geo_tags),
                          sidecar_georeferencing_present=any(path.with_suffix(s).exists() for s in ('.jgw','.pgw','.wld','.prj')),
                          meaning='rendered_raster_map; pixels_and_DPI_are_not_map_CRS_or_legal_geometry',
                          georeferencing_decision='Blocked: need same-version independent GCPs plus withheld check points; parcel-based alignment unvalidated.')
    elif kind=='HTML':
        result.update(meaning='administrative_metadata_or_error_HTML_not_geometry')
    return result


def inspect(private,g1_raw,r7_dir,r8a_private):
    records=[]
    def add(path,meta):records.append(inspect_file(path,meta))
    for e in load(private/'manifest.json'):
        if not e.get('saved_path'):continue
        add(private/e['saved_path'],{**e,'jurisdiction':{1443:'인천광역시',691:'부산광역시',1317:'서울특별시'}.get(e.get('source_row'),e.get('jurisdiction','national'))})
    # Existing official R7 raster boundary: no new call, byte/hash preserved.
    attachment=next(x for x in load(r7_dir/'attachment_manifest.json') if x.get('acquired_expected_format'))
    add(r7_dir/'local'/attachment['local_file'],{**attachment,'id':'r7-yeongtong-raster','source_row':26,
        'jurisdiction':'경기도','source_family':'eum_official_notice','endpoint':attachment['url'],
        'http_status':attachment['status'],'reference_notice':'2026-24','provenance':'R7 source manifest reused; no source/code copy'})
    g1=load(ROOT/'experiments/g1-official-boundary/reports/source_access_manifest.json')
    for name in ('plan-4.zip','plan-5.zip','2023-3.pdf','seoul3480.pdf'):
        entry=next((x for x in g1 if x['name']==name),None)
        if entry is None:
            # Original G1 inherited R3 source index for the Seoul gazette.
            continue
        add(g1_raw/name,{**entry,'id':'g1-'+name,'jurisdiction':'서울특별시','source_family':'seoul_official_SHP' if name.endswith('.zip') else 'municipal_gazette',
                        'source_row':806 if name.endswith('.zip') else None,'endpoint':entry['url'],'http_status':entry['status'],
                        'catalog_link_scope':'G1 historical 고척4/구로구 reference alias to catalog 고척제4 row806 only; no current boundary claim' if name.endswith('.zip') else 'source document only',
                        **({'inspect_pages_1based':[90]} if name=='seoul3480.pdf' else {})})
    mapping=load(ROOT/'experiments/r8-api-transfer/reports/service_mapping.json')
    entry=next(x for x in mapping['initial_discovery_probes'] if x.get('source')=='city')
    add(r8a_private/entry['saved_path'],{**entry,'id':'r8a-default-GML','jurisdiction':'national',
                                      'source_family':'national_NED_GML_default_nontarget','source_row':None})
    for row in load(HERE/'reports/sample_measurements.json')['results']:
        if row['state']!='measured':continue
        source_row=row['source_row'];pnu=row['result']['pnu']
        manifest=load(HERE/'reports/sample_request_manifest.json')
        ids={row['address_request']['saved_path']}
        ids|={e['saved_path'] for history in manifest['requests'].values() for e in history if e.get('params',{}).get('pnu')==pnu}
        for history in manifest['requests'].values():
            for e in history:
                if e.get('saved_path') not in ids:continue
                add(ROOT/'.test-tmp/r8-c/samples'/e['saved_path'],{**e,'id':'sample-'+str(source_row)+'-'+e['source'],
                     'source_row':source_row,'jurisdiction':row['result']['jurisdiction'].split()[0],
                     'source_family':'cadastral_reference' if e['source']=='wfs' else 'planning_attributes'})
    inventory=load(HERE/'reports/thematic_inventory.json')
    manifest=load(HERE/'reports/request_manifest.json')
    key=next(x['request'] for x in inventory['leaves'] if x.get('count',0)>0)
    e=manifest['requests'][key][-1]
    add(ROOT/'.test-tmp/r8-c/national'/e['saved_path'],{**e,'id':'national-NED-GeoJSON-example',
        'jurisdiction':'national','source_family':'national_NED_urban','source_row':None,
        'scope':'Representative leaf response; full counts/source hashes in existing national manifest, not re-acquired.'})
    dump(HERE/'reports/format_inspections.json',{'schema_version':'r8-c-formats-v1','completed_at':now(),
        'records':records,'privacy':'No raw pages, vertices, embedded images or personal text published.',
        'source_absence_policy':'No successful search or unsuccessful retrieval proves a jurisdiction-wide absence of suitable official vectors.'})
    print('Inspected',len(records),'real source objects')


def build():
    assessment=load(HERE/'reports/format_inspections.json');records=assessment['records']
    rows=load(HERE/'reports/coverage_matrix.json');inventory=load(HERE/'reports/thematic_inventory.json')
    regional=Counter(r['raw']['시도'] for r in rows)
    matrix=[]
    for province,code in PROVINCES.items():
        for family,fmt in [('national_NED_urban','GeoJSON'),('national_NED_urban_GML','XML_GML'),
                           ('cadastral_reference','GeoJSON'),('planning_attributes','JSON_metadata'),
                           ('seoul_official_SHP','SHP'),('official_notice','PDF_vector_or_mixed'),
                           ('official_notice','PDF_raster'),('official_notice','JPG'),
                           ('unconfirmed_GPKG','GeoPackage'),('unconfirmed_PNG','PNG'),('map_service','WMS_image')]:
            chosen=[r for r in records if r['jurisdiction']==province and r['format']==fmt and
                    (r['source_family']==family or family=='official_notice' and r['source_family'] in ('eum_official_notice','municipal_gazette'))]
            objects=[o for o in inventory['objects'] if str(o['properties'].get('src_signgu_code','')).startswith(code)] if family=='national_NED_urban' else []
            if chosen:state='retrieved_and_inspected'
            elif objects:state='retrieved_in_existing_national_scan'
            elif family=='national_NED_urban':state='jurisdiction_code_linkage_unresolved'
            elif fmt=='SHP' and province!='서울특별시':state='not_tested_for_this_jurisdiction'
            else:state='not_tested'
            parser={'GeoJSON':'Existing R8-A JSON feature/CRS/geometry validators',
                    'XML_GML':'XML namespace/srsName/schema inspection; no new GML acquisition adapter needed while existing GeoJSON is available',
                    'JSON_metadata':'Existing R8-A landUses envelope; no geometry',
                    'SHP':'Existing G1 pyshp + .shp/.shx/.dbf/.prj, CP949 and explicit CRS',
                    'GeoPackage':'SQLite gpkg_contents/gpkg_geometry_columns/SRS tables and GeoPackage geometry decoder; no actual file to justify an adapter',
                    'PDF_vector_or_mixed':'pdfplumber/pypdf page paths/images/geospatial tags; separate glyph/table/frame paths from boundary',
                    'PDF_raster':'Image extraction or rendering, independent georeferencing and reviewed boundary/parcel alignment',
                    'JPG':'Pillow magic/dimensions/EXIF/sidecars, independent georeferencing',
                    'PNG':'Pillow + sidecar/CRS checks; not observed here',
                    'WMS_image':'GetMap raster is rendered image, never feature geometry; service/layer not actually tested'}[fmt]
            native=fmt in ('GeoJSON','XML_GML','SHP','GeoPackage')
            matrix.append({'jurisdiction':province,'catalog_denominator':regional[province],'source_family':family,
                'format':fmt,'availability':state,'source_ids':[r['id'] for r in chosen],
                'observed_native_objects':len(objects) if family=='national_NED_urban' else None,
                'mime_types':sorted({r.get('content_type','not_recorded') for r in chosen}),
                'crs_observed':[r.get('crs') for r in chosen],
                'parser_requirements':parser,'automation_potential':'native_vector_acquisition_reference_only' if native else 'metadata_only' if fmt=='JSON_metadata' else 'render_inspect_only_until_georeferenced',
                'official_boundary_verified':False,'complete_PNU_verified':False,
                'suitable_authoritative_vector_absence':'not_confirmed',
                'limitation':'Geographic code presence/file publication/format availability does not independently bind a current official redevelopment boundary/version. Missing code match is not source absence.',
                'manual_intervention_estimate_minutes':[15,45] if native else [30,120] if fmt in ('PDF_raster','JPG','PNG','PDF_vector_or_mixed') else None,
                'estimate_basis':'Engineering estimate per case after access, not observed labor or an SLA; missing independent controls/version can make effort unbounded.',
                'independent_checkpoints_n':0,'positional_rmse_m':None})
    dump(HERE/'reports/source_format_jurisdiction_matrix.json',matrix)
    failures=[{**e,'observed_failure':'Requested source-discovery URL returned HTTP error or transport failure.',
        'confirmed_cause':'The specific requested URL failed; provider-wide source absence is not established.',
        'hypothesis':'Directory/map route may have changed or the selected route may be unsupported; unverified.',
        'corrective_experiment':'Official svItemDet SHP metadata page succeeded; existing Incheon official project listing succeeded. No need to trace a map image when native vectors already exist.',
        'next_action':'Use observed official source pages and retain unsupported route as a local discovery failure; do not invent a working endpoint.',
        'user_action_required':False} for e in load(HERE/'reports/format_discovery_requests.json') if e.get('http_status')!=200]
    dump(HERE/'reports/format_discovery_failure_matrix.json',failures)
    with (HERE/'reports/source_format_jurisdiction_matrix.csv').open('w',encoding='utf8',newline='') as f:
        fields=list(matrix[0]);w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in matrix:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()})
    # Catalog coverage by actually linked format AND independent stage. Formats overlap.
    links={fmt:{stage:set() for stage in STAGES} for fmt in FORMAT_NAMES}
    for r in rows:
        ordinal=r['source_row'];links['CSV']['catalogued'].add(ordinal)
        if r['stages']['official_id']['state']=='success':
            links['XLSX' if r['stages']['official_id'].get('evidence',{}).get('source_file')=='seoul.xlsx' else 'HTML']['official_id'].add(ordinal)
        for stage in ('cadastral','urban_object'):
            if r['stages'][stage]['state']=='success':links['GeoJSON'][stage].add(ordinal)
    # File retrieval is a distinct measurement, never promoted to stage 5/6.
    retrieval={fmt:set() for fmt in FORMAT_NAMES}
    for r in records:
        if r.get('source_row') and r['format'] in retrieval and r.get('http_status',r.get('status'))==200:
            retrieval[r['format']].add(r['source_row'])
    summaries=[]
    byrow={r['source_row']:r for r in rows}
    reviewed_HTML={r['source_row'] for r in rows if r['holdout'] or
                   isinstance(r['stages']['official_id'].get('evidence'),dict) and
                   r['stages']['official_id']['evidence'].get('source_file','').endswith('.html')}
    for fmt in FORMAT_NAMES:
        for province in ['ALL',*PROVINCES]:
            population={r['source_row'] for r in rows if province=='ALL' or r['raw']['시도']==province}
            for stage in STAGES:
                verified=len(population & links[fmt][stage]);n=len(population)
                eligible=set(links[fmt][stage])
                if fmt=='GeoJSON' and stage=='urban_object': eligible=set(byrow)
                elif fmt=='CSV' and stage in ('catalogued','official_id'):eligible=set(byrow)
                elif fmt=='XLSX' and stage=='official_id':eligible={r['source_row'] for r in rows if r['raw']['시도']=='서울특별시'}
                elif fmt=='HTML' and stage=='official_id':eligible=reviewed_HTML
                elif stage in ('official_boundary','complete_pnu'):
                    eligible=retrieval[fmt] if fmt in ('PDF_vector_or_mixed','PDF_raster','JPG','SHP','XML_GML') else {r['source_row'] for r in rows if r['holdout']} if fmt=='GeoJSON' else set()
                eligible=set(eligible) & population
                failures=sum(byrow[x]['stages'][stage]['state']=='failure' for x in eligible if x not in links[fmt][stage])
                blocked=len(eligible)-verified-failures
                summaries.append({'format':fmt,'jurisdiction':province,'stage':stage,
                    'catalog_denominator':n,'observed_verified_numerator':verified,
                    'eligible_denominator':len(eligible),'success':verified,'failure':failures,
                    'blocked':blocked,'untested':n-len(eligible),
                    'conditional_stage_pass_rate':verified/len(eligible) if eligible else None,
                    'catalog_evidence_coverage':verified/n if n else None,
                    'retrieved_file_catalog_rows':len(population & retrieval[fmt]),
                    'limitation':'Format-specific verified links only; file access and reference geometry are independent of official boundary/PNU. Formats overlap; do not sum as disjoint populations.'})
    dump(HERE/'reports/format_stage_coverage.json',summaries)
    with (HERE/'reports/format_stage_coverage.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summaries[0]));w.writeheader();w.writerows(summaries)
    decision={'schema_version':'r8-c-format-strategy-v1','assessment_completed_at':assessment['completed_at'],
              'assessment_semantic_sha256':semantic_hash(assessment),
              'visual_review_semantic_sha256':semantic_hash(load(HERE/'reports/format_visual_review.json')),
              'chronology':'The existing national reference-thematic scan predates this additional requirement. This preflight governs future national extraction; it does not retroactively validate the earlier strategy.',
              'selected_strategy':'existing_native_vectors_first_reference_only',
              'priority':['Independently notice/version-linked authoritative vector, where acquired and verified',
                          'Existing NED GeoJSON/GML and G1 SHP as explicitly dated reference data',
                          'Official-original PDF/JPG acquisition via observed alternate path and semantic inspection',
                          'Image-derived geometry only after independent GCP/checkpoint and same-version validation'],
              'national_authoritative_boundary_extraction_enabled':False,
              'image_extraction_enabled':False,'new_format_specific_adapter_required':False,
              'reason':'No inspected format supplies independently verified current nationwide boundary + complete same-version parcel evidence. Glyph/table vectors and WMS/cadastral/planning zones are not boundary proof.',
              'georeferencing_protocol':{'affine_fit_min_noncollinear_control_points':3,'minimum_independent_withheld_checkpoints':4,
                   'control_points_available':0,'checkpoints_available':0,'measured_rmse_m':None,'measured_max_error_m':None,
                   'promotion_threshold_m':None,'threshold_reason':'No approved positional-error acceptance threshold; expert/evidence review is separate.',
                   'parcel_alignment':'Require independently versioned surveyed parcel reference; current one-parcel overlap is not membership or independent positional validation.'}}
    dump(HERE/'reports/format_strategy.json',decision)
    print('Built',len(matrix),'format/jurisdiction rows and',len(summaries),'format/stage cells')


def require_preflight():
    path=HERE/'reports/format_strategy.json'
    if not path.exists():raise ValueError('source-format assessment required before national extraction')
    strategy=load(path);assessment=load(HERE/'reports/format_inspections.json')
    if strategy.get('assessment_semantic_sha256')!=semantic_hash(assessment):raise ValueError('source-format assessment hash mismatch')
    if strategy.get('visual_review_semantic_sha256')!=semantic_hash(load(HERE/'reports/format_visual_review.json')):raise ValueError('source-format visual review hash mismatch')
    if strategy.get('selected_strategy')!='existing_native_vectors_first_reference_only':raise ValueError('unapproved extraction strategy')
    if strategy.get('image_extraction_enabled') or strategy.get('national_authoritative_boundary_extraction_enabled'):
        raise ValueError('unsupported boundary extraction promotion')
    return strategy


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['inspect','build'])
    p.add_argument('--private-dir',type=Path,default=ROOT/'.test-tmp/r8-c/formats')
    p.add_argument('--g1-raw',type=Path,default=ROOT.parents[1]/'tmp/g1-research')
    p.add_argument('--r7-dir',type=Path,default=ROOT.parents[1]/'.r7-work/experiments/r7-data-purity')
    p.add_argument('--r8a-private',type=Path,default=ROOT.parent/'r8-a/.test-tmp/r8')
    a=p.parse_args()
    if a.action=='inspect':inspect(a.private_dir,a.g1_raw,a.r7_dir,a.r8a_private)
    else:build()
