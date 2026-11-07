"""Extend the existing R8-A feedback register; no second error engine."""
from collections import Counter
import sys
from measure import HERE, R8, load, dump, now
sys.path.insert(0,str(R8))
from feedback import validate, render


def main():
    register=load(R8/'reports/error_feedback.json')
    register['entries']=[x for x in register['entries'] if not x['id'].startswith(('R8C-','R8E-'))]
    inv=load(HERE/'reports/thematic_inventory.json')
    requests=load(HERE/'reports/request_manifest.json')
    attachments=load(HERE/'reports/attachment_attempts.json')
    sources=load(HERE/'reports/official_source_manifest.json')
    sample_manifest=load(HERE/'reports/sample_request_manifest.json')
    events=[e for es in requests['requests'].values() for e in es]
    sample_events=[e for es in sample_manifest['requests'].values() for e in es]
    timestamp=max(x['retrieved_at'] for x in sources)
    evidence_prefix='../r8-c-coverage/reports/'
    def add(suffix,title,status,category,cause,hypotheses,retests,fallback,next_action,
            occurrences=None,endpoint=None,operation='Evidence audit',stamp=timestamp,user=None):
        occurrences=occurrences or []
        first=occurrences[0] if occurrences else {}
        entry={'id':'R8C-'+suffix,'title':title,'status':status,'category':category,
          'service':first.get('source','R8-C measurement'),'endpoint':endpoint or first.get('endpoint'),
          'operation':operation,'timestamp':stamp,'env_variable':first.get('env_variable'),
          'request_parameters':first.get('params'), 'http_status':first.get('http_status'),
          'provider_error_code':first.get('service_code'),'response_excerpt':None,
          'actually_tested':bool(occurrences),'reproducibility':{'observed_occurrences':len(occurrences),'details':retests},
          'confirmed_cause':cause,'hypotheses':hypotheses,'fixes_and_retests':retests,
          'next_action':next_action,'fallback':fallback,
          'user_intervention':{'required_now':False,'exact_request':user or 'None required to close this bounded research. Do not approve production from research results.'},
          'evidence':[evidence_prefix+'failure_matrix.json',evidence_prefix+'request_manifest.json',evidence_prefix+'official_source_manifest.json'],
          'occurrences':occurrences}
        if stamp is None: entry['timestamp_limitation']='Local exception time was not separately instrumented. Exact API request times are preserved in the linked manifest; no invented exception timestamp.'
        register['entries'].append(entry)
    local=[e for e in events if e.get('outcome')=='transport_error']
    add('01','Local network denial recovered; not provider outage','RESOLVED','local_execution_environment',
        'Initial restricted execution could not connect; the identical request succeeded under permitted execution.',
        ['Provider-wide outage is not supported.'],
        'One actual corrective retry; first event transport_error, second HTTP200 with 1000/2680 objects. Both retained.',
        'Resume hash-pinned checkpoint, never repeat successful requests.', 'No action.',local+events[1:2],stamp=events[0]['requested_at'])
    add('02','Documented 1000-object cap resolved by spatial subdivision','RESOLVED','pagination_or_limit',
        'Root response returned 1000 while total_count=2680; truncation is observed, not empty coverage.',[],
        f"Longest-axis bisection finished {len(inv['leaves'])} leaves; {inv['unique_objects']} unique objects; source root total={inv['root_reported_total']}; no source-ID content conflicts.",
        'Partition bbox; no undocumented pagination, concurrency=1, request ceiling=80.',
        'Retain scope: bbox/source snapshot only, not national catalog completeness.',
        [e for e in events if e.get('record_count')==1000],stamp=events[1]['requested_at'])
    add('03','Empty GeoJSON CRS null handled without geometry inference','RESOLVED','empty_response',
        'A normal empty sea tile has crs=null. R8-A response_crs assumes a CRS object for nonempty geometry.',[],
        'Initial local AttributeError interrupted orchestration; fixed empty branch and resumed cached responses without duplicate calls. Nonempty null/conflicting CRS remains rejected.',
        'No parcel/geometry inference from empty features.','No action.',
        [e for e in events if e.get('outcome')=='empty'],stamp=None)
    add('04','Request-specific FIDs are not stable source identities','RESOLVED','source_identity',
        'Boundary tiles repeat objects with different GeoServer FIDs. src_objectid alone also collides across jurisdictions.',[],
        'Replayed existing bytes: 2711 leaf occurrences -> 2680 unique layer+manage_no+src_objectid objects, matching root total. Canonical properties+geometry hashes exclude transient FID.',
        'Missing source identifiers fall back to content hash, retained conflicts block claims.',
        'Do not persist FID as a product project ID.',stamp=inv['finished_at'])
    bad=[{'object_id':o['id'],'reason':o['geometry_check']['reason'],'source_request':o['source_request'],'requested_at':o['requested_at']} for o in inv['objects'] if not o['geometry_check']['valid']]
    add('05','Six source polygons are invalid; no auto-repair','FAILED','geometry_crs_spatial_mismatch',
        'Six acquired geometries fail Shapely validity with self-intersection/ring self-intersection.',
        ['Authoritative survey correctness and geometry vintage cannot be inferred from source validity.'],
        'Offline replay reproduced six invalid objects; no buffer(0), tracing, replacements or geometry repairs.',
        'Keep invalid objects out of usable reference claims; obtain corrected source or dated official geometry.',
        'B1 source-quality remediation; I1/I2 validate any adopted layer.',bad,
        endpoint='https://api.vworld.kr/ned/wfs/getCtySpceWFS',stamp=bad[0]['requested_at'])
    add('06','Catalog lacks official IDs/addresses/PNUs','BLOCKED','missing_official_id',
        'Pinned CSV has seven fields, none an official project ID/address/PNU. Five reviewed dated source IDs supported; five row-level identity conflicts retained.',
        ['Unreviewed matching names may refer to the same project, but are not confirmed.'],
        'All 1566 rows audited. Existing R6 exact crosswalk reused; 3 inherited reviewed IDs plus 2 frozen-holdout official IDs, no fuzzy auto-link.',
        'Candidate-only catalog with stable snapshot/row identity.',
        'B1/X1: add independently reviewed source-scoped identity crosswalk and explicit versions before parcel onboarding.')
    add('07','Exact-name/province matching is a low-recall candidate diagnostic','BLOCKED','empty_or_unsupported_coverage',
        '28 catalog rows have exact whitespace-normalized names and province-code matches. With two reviewed aliases, 30 rows have candidates; only three district/name/geometry object claims are independently reviewed.',
        ['Name differences, blank labels, stale codes, source coverage and vintage can each explain unmatched rows; proportions are not separately identified.'],
        f"Exhaustive 1566-row matching against {inv['unique_objects']} objects; {sum(not o['properties'].get('object_cn') for o in inv['objects'])} objects lack object_cn. No candidate is promoted by fuzzy match.",
        'Official regional project registers and source IDs; unlinked remains candidate-only.',
        'Do not label matcher no-hit as API outage, national nonexistence or measured false-negative ground truth.')
    add('08','Official attachment HTTP500 reproduced on five files','FAILED','http_server_failure',
        'Eum FileDownload POST returned HTTP500 HTML for each of five selected PDF/JPG files, twice each.',
        ['Provider storage/session/path/back-end fault is unverified. Shared response bytes alone do not establish root cause.'],
        '10 actual POST attempts: identical form path each retry, all preserved with status/hash/time. Official notice HTML succeeds for all five sampled cases.',
        'R8-C source-format follow-up retrieved all five originals via R7-observed DownloadBig GET. See R8C-14. Original POST failures remain path-specific observations; urban vectors and acquired map images remain reference-only.',
        'B1/R8: use the observed successful alternate path; independently resolve CRS/current version/complete schedule; I2 confirms redistribution rights.',
        attachments,endpoint='https://www.eum.go.kr/web/FileDownload.do',operation='POST original attachment + one retry',stamp=attachments[0]['requested_at'],
        user='No immediate user action. Five files are now acquired through the alternate route; same-version independently verified geometry and nonpersonal complete schedules remain missing. No external contact was sent.')
    add('09','Holdout identity and publication conflicts remain unresolved','BLOCKED','temporal_or_version_inconsistency',
        '원대2 housing-environment record cannot be identified with 원대2가 redevelopment notice. 임광3차 HTML/PDF says 2025-385, JPG names say 2025-395. 괴정7 reference is 2021-457 while an official 2025-48 amendment was located.',
        ['Filename typo versus unrelated drawing version is unverified; no automatic fix. Historical parcel transition is not diagnosed.'],
        'Official HTML inspected and attachment retrieval attempted; no current version or full parcel equality established.',
        'Preserve raw names/types/stages, source versions and null effective dates.',
        'Resolve through original same-version publication package and municipality archive before any official-boundary claim.')
    add('10','Complete boundary/same-version PNU evidence absent','BLOCKED','missing_boundary_or_complete_incorporation_schedule',
        'No frozen holdout has an independently verified current boundary and same-version complete incorporation schedule.',[],
        '0/5 official-boundary and 0/5 full-PNU evidence established; 1561 rows outside expensive sample remain untested. Three exact vicinity parcels have successful geometry/attributes, not complete project membership.',
        'Reference-spatial evidence only where reviewed; needs_expert, product geometry/parcel_ids/legal area null, rules OFF.',
        'B1/X1 preserve nulls and reasons; DEV2 display reference dates/limits; I1/I2 require adoption, rights and E2E.')
    failures=[x for x in sources if x.get('outcome')=='transport_error']
    add('11','Busan alternate official archive transport failed','FAILED','transport_failure',
        'Direct public Busan archive GET failed in this execution; exception type is retained.',
        ['Certificate/proxy/server cause is unverified. Not evidence of absence of the 2025-48 amendment.'],
        'Official search located the amendment; Eum 2021-457 HTML succeeded as a historical alternative. No amendment bytes were obtained.',
        'Official Busan alternate archive or Eum same amendment lookup; retain currentness unresolved.',
        'Acquire the actual 2025-48 original before asserting current boundary.',failures,stamp=failures[0]['requested_at'])
    add('12','Authentication/quota/commercial rights are separate unmeasured gates','NOT_TESTED','authentication_permission_quota_and_rights',
        'Mapped spatial calls succeeded; no live credential rejection, permission rejection or quota exhaustion was observed. Portal documentation traffic is not measured account entitlement; urban commercial rights remain unverified.',[],
        'Existing service keys reused by name. Serial 11 successful/empty national calls and 9 sample calls plus bounded official documents. Synthetic negative tests distinguish auth/quota/HTTP/empty; these are not live failures.',
        'Retain conservative budget and stop on 401/403/429/provider quota. No paid quota purchase or commercial activation.',
        'I2 obtains written/display/caching/redistribution terms and actual approved account quota before product operation.',
        user='None needed for research. Product activation requires the account owner to provide approved per-service quota/domain and caching/display/commercial terms to I2; do not paste keys into Notion or PR.')
    add('13','Unknown jurisdiction-code lineage and parcel transitions','NOT_TESTED','historical_parcel_or_administrative_transition',
        'Some source src_signgu_code values start with 12 rather than current catalog province prefixes; full official code-vintage crosswalk is absent. Only current-feed sample PNUs were queried.',
        ['Legacy jurisdiction coding may explain apparent missing provinces, but must not be assumed. Parcel split/merge linkage remains unmeasured.'],
        'Raw source codes retained; no remapping or inferred nationwide province coverage. Existing R8-A movement register/closed-register warnings reused.',
        'Obtain dated official code and parcel-lineage crosswalks before temporal joins.',
        'B1/X1 preserve source code and date; do not change 8/9 closed-register flags or construct current PNU membership.')
    if (HERE/'reports/format_discovery_requests.json').exists():
        discoveries=load(HERE/'reports/format_discovery_requests.json')
        originals=[e for e in discoveries if e['id'].startswith('alternate-')]
        add('14','Format discovery recovered five official originals via alternate route','RESOLVED','source_format_and_alternative_retrieval',
            'The five exact official PDF/JPG attachments are available via the R7-observed EUC-KR DownloadBig GET route, although the FileDownload POST route returned HTTP500.',
            ['Underlying POST-handler/storage/session cause remains unverified; download success does not settle legal effect or a conflicting filename version.'],
            'Five actual alternative GETs all HTTP200, magic verified: 3 PDFs and 2 JPGs. MIME is generic application/download; actual bytes/structure determine the format. Hashes and original failed POSTs are retained.',
            'Prefer independently notice-bound authoritative native vectors; inspect original image/PDF only as reference where CRS and independent controls are absent.',
            'No new production format adapter. Native GeoJSON remains the reusable reference path; complete official versions/schedules still missing.',originals,
            endpoint='https://www.eum.go.kr/web/ac/DownloadBig.jsp',stamp=originals[0]['requested_at'])
        add('15','PDF path availability does not supply georeferenced boundary geometry','BLOCKED','image_georeferencing_and_positional_validation',
            'Inspected PDF vector paths include glyph outlines/table frames; raster maps/JPGs have no independently verified georeferencing. G1 SHP control lacks notice/drawing IDs. Default GML is non-target planning geometry in EPSG900913, not capabilities or redevelopment proof; an explicit target GML probe is separately recorded.',
            ['Georeferencing and parcel alignment may be feasible with independent same-version control and check points, which are unavailable.'],
            '22 real sources inspected; actual PDF pages and JPG/raster originals reviewed. Independent control/checkpoint count=0/0; positional RMSE/max error and parcel-alignment accuracy remain null, not zero. No geometry traced or repaired.',
            'Source-format/jurisdiction matrix and vector-first strategy; any later derived boundary remains reference until independently verified.',
            'B1/X1: obtain native same-version vectors or independently surveyed GCPs/checkpoints and full parcel schedule; I1/I2 retain rights and activation gates.')
        failed=[e for e in discoveries if e.get('http_status')!=200]
        add('16','Two discovery routes returned 404; not a source-absence finding','FAILED','source_discovery_route_failure',
            'The requested Eum directory and Incheon map URLs returned HTTP404. These routes, not all jurisdiction sources, failed.',
            ['Unsupported or changed URL is possible; not independently diagnosed.'],
            'Official Eum svItemDet SHP metadata and existing Incheon listing succeed; national native vectors already acquired. The SHP directory inspected is land-use zoning, so it is not substituted as a redevelopment boundary.',
            'Use actual observed official links and existing native vector source; leave WMS/GPKG/other regional SHP access untested.',
            'No user action required. Confirm absence only after authoritative scope-specific evidence, never from unsuccessful search or guessed URL.',failed,
            stamp=failed[0]['requested_at'])
    followup=R8/'reports/official_case_resolution.json'
    if followup.exists():
        resolution=load(followup)
        sources=load(R8/'reports/official_resolution_sources.json')['events']
        recovered=resolution['retrieval_blockers']
        if len(recovered)==5 and all(r['retrieval_state']=='retrieval_resolved' for r in recovered):
            old=next(e for e in register['entries'] if e['id']=='R8C-08')
            old.update(status='RESOLVED',title='Five official original-file blockers retrieval-resolved; original POST500s preserved',
                       retrieval_state='retrieval_resolved',active_access_blocker=False,
                       original_POST_handler_state='failed_as_observed_server_cause_unknown')
            old['fixes_and_retests']='Five alternative official GETs succeeded and source bytes/formats were verified. R8 official follow-up reconciles all five per-file access blockers as retrieval-resolved. The ten original POST500 observations and unknown handler cause remain unchanged; document access is not official-boundary verification.'
            old['next_action']='Do not repeat the resolved downloads. Resolve the case-specific official identity/version/full-schedule evidence in official_case_resolution.json.'
            old['evidence'].append('official_case_resolution.json#retrieval_blockers')
        municipal=[e for e in sources if e.get('acquisition_scope')=='new' and
                   'upperNo=107464' in e.get('url','') and e.get('http_status')==200]
        if municipal:
            old=next(e for e in register['entries'] if e['id']=='R8C-11')
            old.update(status='RESOLVED',title='Busan municipal original retrieved; historical transport failure retained',
                       retrieval_state='retrieval_resolved',active_access_blocker=False)
            old['confirmed_cause']='Historical archive GET transport failure retained; current official archive and municipal PDF GETs succeed. The historical server/proxy/certificate cause remains unknown.'
            old['fixes_and_retests']='Official Busan archive and linked municipal PDF now HTTP200. Its2025-48 PDF is byte-identical to the acquired Eum copy; source hashes are in official_resolution_sources.json. Historical transport cause is unknown, not diagnosed as provider-wide absence.'
            old['next_action']='Bind the2025-48 spatial amendment and complete schedule; a2021 GIS reference is not current-version verification.'
            old['evidence'].append('official_resolution_sources.json')
        for i,case in enumerate(resolution['cases'],1):
            evidence=[e for e in sources if e['event_id'] in case['source_events'] and e.get('http_status')==200]
            add('E'+str(i),case['name']+' — official boundary/full PNU evidence gap','BLOCKED',case['primary_blocker'],
                '; '.join(case['executed_checks']),
                ['No confirmed jurisdiction-wide absence; unacquired official full plan/parcel transitions and legal effective date remain unknown.'],
                case['resolved_items'],'Preserve source-scoped identity, dated reference geometry and explicit nulls; no product activation.',
                case['next_technically_feasible_action'],evidence,stamp=evidence[0].get('requested_at',evidence[0].get('retrieved_at')))
            entry=register['entries'][-1];entry['id']='R8E-'+str(i).zfill(2)
            entry['operation']='Current official boundary + complete same-version PNU evidence validation; other resolved claims are independent.'
            entry['evidence']=['official_case_resolution.json#'+str(case['source_row']),'official_notice_lineage.csv','official_resolution_sources.json']
    register['updated_at']=now()
    register['current_user_action']='R8-C bounded research needs no new credential/user action. PR merge/auto-merge requires explicit user approval; product rights/activation remain separate.'
    validate(register)
    dump(R8/'reports/error_feedback.json',register)
    (R8/'ERROR_FEEDBACK.md').write_text(render(register),encoding='utf8')


if __name__=='__main__': main()
