-- Run with psql ON_ERROR_STOP against source_geo, after each acquisition run.
-- Original evidence and acquisition payloads remain unchanged. One transaction
-- and the collector's advisory lock protect reconciliation from concurrent runs.
BEGIN;
SELECT pg_advisory_xact_lock(hashtext(split_part(current_setting('urf.planning_snapshot'),':',1)||':'||split_part(current_setting('urf.planning_snapshot'),':',2)||':'||split_part(current_setting('urf.planning_snapshot'),':',3)));
DO $$ BEGIN
  IF current_database() <> 'source_geo' THEN RAISE EXCEPTION 'wrong database'; END IF;
  IF EXISTS (SELECT 1 FROM geo.planning_validated_editions WHERE snapshot_id=current_setting('urf.planning_snapshot'))
    THEN RAISE EXCEPTION 'validated planning edition is immutable'; END IF;
END $$;

CREATE TEMP TABLE recovery_observations ON COMMIT DROP AS
SELECT r.snapshot_id, r.record_key,
 CASE WHEN r.status='planning_invalid_recovery' THEN split_part(r.record_key,':invalid-recovery:',1)
      ELSE split_part(r.record_key,':invalid:',1) END partition_key,
 r.source_identifier id,
 CASE WHEN r.status='planning_invalid_recovery' THEN r.payload->'feature' ELSE r.payload END feature
FROM evidence.source_records r
WHERE r.snapshot_id = current_setting('urf.planning_snapshot')
 AND r.status IN ('planning_invalid','planning_invalid_recovery');

CREATE TEMP TABLE recovery_variants ON COMMIT DROP AS
SELECT DISTINCT snapshot_id,id,feature->'id' feature_id,feature->'properties' props,feature->'geometry' geo,
 encode(sha256(convert_to(coalesce((feature->'geometry')::text,'null'),'UTF8')),'hex') geometry_hash,
 encode(sha256(convert_to(jsonb_build_array(id,feature->'properties',feature->'geometry')::text,'UTF8')),'hex') variant_hash
FROM recovery_observations;

-- The retained production evidence is parseable MultiPolygon GeoJSON. Abort
-- rather than hide an unexpected future parsing or projection failure.
CREATE TEMP TABLE recovery_shapes ON COMMIT DROP AS
SELECT v.*, public.ST_SetSRID(public.ST_GeomFromGeoJSON(v.geo),4326) g
FROM recovery_variants v;
CREATE TEMP TABLE recovery_methods ON COMMIT DROP AS
SELECT *, public.ST_MakeValid(g,'method=linework') l,
 public.ST_MakeValid(g,'method=structure keepcollapsed=true') s
FROM recovery_shapes;
CREATE TEMP TABLE recovery_base_metrics ON COMMIT DROP AS
SELECT m.*, public.ST_Transform(l,5186) lm, public.ST_Transform(s,5186) sm,
 public.ST_IsValidReason(g) original_reason,
 (SELECT count(*) FROM recovery_variants v WHERE v.snapshot_id=m.snapshot_id AND v.id=m.id) variants_for_id
FROM recovery_methods m;

-- Only previously unsupported output forms are eligible for these fallbacks.
-- Never discard off-boundary line/point remnants or choose between unequal areas.
CREATE TEMP TABLE recovery_fallbacks ON COMMIT DROP AS
WITH paths AS MATERIALIZED (
 SELECT m.*,'dual-method-collection-v1'::text repair_policy,4326 repair_crs,
 public.ST_CollectionExtract(l,3) cl,public.ST_CollectionExtract(s,3) cs
 FROM recovery_base_metrics m
 WHERE public.GeometryType(l)='GEOMETRYCOLLECTION' OR public.GeometryType(s)='GEOMETRYCOLLECTION'
 UNION ALL
 SELECT m.*,'dual-method-projected-v1',5186,
 public.ST_MakeValid(public.ST_Transform(g,5186),'method=linework'),
 public.ST_MakeValid(public.ST_Transform(g,5186),'method=structure keepcollapsed=true')
 FROM recovery_base_metrics m
 WHERE public.GeometryType(l) IN ('POLYGON','MULTIPOLYGON') AND public.GeometryType(s) IN ('POLYGON','MULTIPOLYGON')
 AND NOT public.ST_IsEmpty(l) AND NOT public.ST_IsEmpty(s) AND public.ST_Equals(l,s)
 AND (NOT public.ST_IsValid(lm) OR NOT public.ST_IsValid(sm))
), projected AS MATERIALIZED (
 SELECT *,public.ST_Transform(cl,5186) clm,public.ST_Transform(cs,5186) csm FROM paths
)
SELECT snapshot_id,variant_hash,repair_policy,repair_crs,cl,cs,clm,csm
FROM projected
WHERE CASE WHEN public.GeometryType(g) IN ('POLYGON','MULTIPOLYGON') AND NOT public.ST_IsEmpty(g)
 AND NOT public.ST_IsValid(g)
 AND public.GeometryType(cl) IN ('POLYGON','MULTIPOLYGON') AND public.GeometryType(cs) IN ('POLYGON','MULTIPOLYGON')
 AND NOT public.ST_IsEmpty(cl) AND NOT public.ST_IsEmpty(cs)
 AND public.ST_IsValid(cl) AND public.ST_IsValid(cs) AND public.ST_IsValid(clm) AND public.ST_IsValid(csm)
 AND NOT public.ST_IsEmpty(clm) AND NOT public.ST_IsEmpty(csm)
 THEN public.ST_Equals(cl,cs) AND public.ST_Equals(clm,csm)
 AND public.ST_NumGeometries(cl)>=public.ST_NumGeometries(g)
 AND public.ST_NumGeometries(cs)>=public.ST_NumGeometries(g)
 AND public.ST_HausdorffDistance(public.ST_Transform(public.ST_Boundary(g),5186),public.ST_Boundary(clm))<=0.01
 AND (repair_policy<>'dual-method-collection-v1' OR (
  (public.ST_IsEmpty(public.ST_CollectionExtract(lm,2)) OR public.ST_CoveredBy(public.ST_CollectionExtract(lm,2),public.ST_Buffer(public.ST_Boundary(clm),0.01)))
  AND (public.ST_IsEmpty(public.ST_CollectionExtract(lm,1)) OR public.ST_CoveredBy(public.ST_CollectionExtract(lm,1),public.ST_Buffer(public.ST_Boundary(clm),0.01)))
  AND (public.ST_IsEmpty(public.ST_CollectionExtract(sm,2)) OR public.ST_CoveredBy(public.ST_CollectionExtract(sm,2),public.ST_Buffer(public.ST_Boundary(csm),0.01)))
  AND (public.ST_IsEmpty(public.ST_CollectionExtract(sm,1)) OR public.ST_CoveredBy(public.ST_CollectionExtract(sm,1),public.ST_Buffer(public.ST_Boundary(csm),0.01)))
 )) ELSE false END;

CREATE TEMP TABLE recovery_selected ON COMMIT DROP AS
SELECT m.snapshot_id,m.id,m.feature_id,m.props,m.geo,m.geometry_hash,m.variant_hash,m.g,
 coalesce(f.cl,m.l) l,coalesce(f.cs,m.s) s,coalesce(f.clm,m.lm) lm,coalesce(f.csm,m.sm) sm,
 m.original_reason,m.variants_for_id,coalesce(f.repair_policy,'dual-method-v1') repair_policy,
 coalesce(f.repair_crs,4326) repair_crs,
 public.GeometryType(m.l) source_linework_type,public.GeometryType(m.s) source_structure_type,
 CASE WHEN f.repair_policy IS NULL THEN m.l ELSE public.ST_Transform(f.clm,4326) END coverage_geometry
FROM recovery_base_metrics m LEFT JOIN recovery_fallbacks f USING(snapshot_id,variant_hash);
CREATE TEMP TABLE recovery_metrics ON COMMIT DROP AS
SELECT m.*,
 (SELECT count(*) FROM geo.planning_zones z WHERE z.snapshot_id=m.snapshot_id AND z.source_key=m.id
   AND NOT (z.status='vworld_spatial_repaired_reference' AND z.attributes->'repair'->>'variant_hash'=m.variant_hash
     AND z.attributes->'repair'->>'policy'=m.repair_policy AND public.ST_Equals(z.geom,m.lm))) existing_count,
 (SELECT count(*) FROM recovery_observations o LEFT JOIN evidence.source_records p
   ON p.snapshot_id=o.snapshot_id AND p.record_key=o.partition_key AND p.status='planning_partition'
   WHERE o.snapshot_id=m.snapshot_id AND o.id=m.id AND o.feature->'properties'=m.props AND o.feature->'geometry'=m.geo
   AND (p.record_key IS NULL OR o.feature->>'id' IS DISTINCT FROM o.id OR NOT o.id LIKE (p.payload->>'layer')||'.%'
    OR NOT public.ST_Intersects(m.coverage_geometry,public.ST_MakeEnvelope((p.payload->'bounds'->>0)::float8,(p.payload->'bounds'->>1)::float8,
         (p.payload->'bounds'->>2)::float8,(p.payload->'bounds'->>3)::float8,4326)))) inconsistent_observations
FROM recovery_selected m;

CREATE TEMP TABLE recovery_assessment ON COMMIT DROP AS
SELECT *, CASE
 WHEN jsonb_typeof(props) IS DISTINCT FROM 'object' OR feature_id IS DISTINCT FROM to_jsonb(id) OR id IS NULL THEN 'invalid_identity_or_attributes'
 WHEN variants_for_id<>1 OR existing_count<>0 THEN 'conflicting_observation_or_existing_feature'
 WHEN inconsistent_observations<>0 THEN 'geographic_or_identity_inconsistency'
 WHEN g IS NULL OR public.ST_IsEmpty(g) OR public.GeometryType(g) NOT IN ('POLYGON','MULTIPOLYGON') THEN 'empty_or_nonpolygonal_source'
 WHEN public.ST_IsValid(g) THEN 'not_topology_defect'
 WHEN public.GeometryType(l) NOT IN ('POLYGON','MULTIPOLYGON') OR public.GeometryType(s) NOT IN ('POLYGON','MULTIPOLYGON') THEN 'collapsed_or_nonpolygonal_output'
 WHEN public.ST_IsEmpty(l) OR public.ST_IsEmpty(s) OR NOT public.ST_IsValid(lm) OR NOT public.ST_IsValid(sm) THEN 'invalid_or_empty_transformed_output'
 WHEN NOT public.ST_Equals(l,s) THEN 'repair_methods_disagree'
 WHEN public.ST_NumGeometries(l)<public.ST_NumGeometries(g) THEN 'component_count_decreased'
 WHEN public.ST_HausdorffDistance(public.ST_Transform(public.ST_Boundary(g),5186),public.ST_Boundary(lm))>0.01 THEN 'boundary_displacement_over_1cm'
 ELSE 'accepted' END decision,
 public.ST_HausdorffDistance(public.ST_Transform(public.ST_Boundary(g),5186),public.ST_Boundary(lm)) boundary_displacement_m,
 abs(public.ST_Area(lm)-public.ST_Area(sm)) / nullif(greatest(public.ST_Area(lm),public.ST_Area(sm)),0) methods_area_difference,
 public.ST_HausdorffDistance(public.ST_Boundary(lm),public.ST_Boundary(sm)) methods_boundary_difference_m
FROM recovery_metrics;

-- A newly discovered conflict must withdraw an earlier derived feature from
-- the reference-ready status; retain the row and its evidence for review.
UPDATE geo.planning_zones z SET status='vworld_spatial_repair_quarantined'
WHERE z.status='vworld_spatial_repaired_reference'
 AND EXISTS (SELECT 1 FROM recovery_assessment a WHERE a.snapshot_id=z.snapshot_id AND a.id=z.source_key AND a.decision<>'accepted');

INSERT INTO geo.planning_zones(snapshot_id,source_key,zone_code,zone_name,status,attributes,geom)
SELECT a.snapshot_id,a.id,a.props->>'atrb_se',COALESCE(a.props->>'dgm_nm',a.props->>'uname'),
 'vworld_spatial_repaired_reference',jsonb_build_object('layer',split_part(a.id,'.',1),'provider_id',a.id,
 'properties',a.props,'source_crs','EPSG:4326','repair',jsonb_build_object('policy',a.repair_policy,
 'method',CASE WHEN a.repair_policy='dual-method-collection-v1' THEN 'ST_CollectionExtract(ST_MakeValid linework,3)' ELSE 'ST_MakeValid linework' END,
 'comparison_method',CASE WHEN a.repair_policy='dual-method-collection-v1' THEN 'ST_CollectionExtract(structure keepcollapsed=true,3)' ELSE 'structure keepcollapsed=true' END,
 'original_geometry_hash_sha256',a.geometry_hash,'variant_hash',a.variant_hash,'original_validity_reason',a.original_reason,
 'boundary_displacement_m',a.boundary_displacement_m,'methods_area_difference',a.methods_area_difference,
 'methods_boundary_difference_m',a.methods_boundary_difference_m,
 'source_evidence_keys',(SELECT jsonb_agg(o.record_key ORDER BY o.record_key) FROM recovery_observations o
   WHERE o.snapshot_id=a.snapshot_id AND o.id=a.id AND o.feature->'properties'=a.props AND o.feature->'geometry'=a.geo))
 || CASE WHEN a.repair_policy='dual-method-v1' THEN '{}'::jsonb ELSE jsonb_build_object(
 'repair_crs','EPSG:'||a.repair_crs,'source_linework_type',a.source_linework_type,
 'source_structure_type',a.source_structure_type,'fallback_method',a.repair_policy) END),a.lm
FROM recovery_assessment a WHERE a.decision='accepted' ON CONFLICT DO NOTHING;

DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM recovery_assessment a WHERE a.decision='accepted' AND NOT EXISTS
   (SELECT 1 FROM geo.planning_zones z WHERE z.snapshot_id=a.snapshot_id AND z.source_key=a.id
    AND z.status='vworld_spatial_repaired_reference' AND z.attributes->'repair'->>'variant_hash'=a.variant_hash
    AND z.attributes->'repair'->>'policy'=a.repair_policy AND public.ST_Equals(z.geom,a.lm))) THEN RAISE EXCEPTION 'accepted feature persistence conflict'; END IF;
END $$;

-- Evidence uses separate records so historical acquisition statistics never change.
INSERT INTO evidence.source_records(snapshot_id,record_key,source_identifier,status,payload)
SELECT a.snapshot_id,'repair-assessment:'||a.variant_hash,a.id,'planning_repair_assessment',
 jsonb_build_object('policy',a.repair_policy,'variant_hash',a.variant_hash,'geometry_hash',a.geometry_hash,
 'decision',a.decision,'original_reason',a.original_reason,'boundary_displacement_m',a.boundary_displacement_m,
 'methods_area_difference',a.methods_area_difference,'methods_boundary_difference_m',a.methods_boundary_difference_m,
 'original_components',public.ST_NumGeometries(a.g),'linework_components',public.ST_NumGeometries(a.l),
 'linework_type',public.GeometryType(a.l),'structure_type',public.GeometryType(a.s),
 'neighbors_intersecting',(SELECT count(*) FROM geo.planning_zones z WHERE z.snapshot_id=a.snapshot_id
   AND z.source_key<>a.id AND z.geom && a.lm AND public.ST_Intersects(z.geom,a.lm)))
 || CASE WHEN a.repair_policy='dual-method-v1' THEN '{}'::jsonb ELSE jsonb_build_object(
 'repair_crs','EPSG:'||a.repair_crs,'source_linework_type',a.source_linework_type,
 'source_structure_type',a.source_structure_type) END
FROM recovery_assessment a ON CONFLICT (snapshot_id,record_key) DO UPDATE SET payload=EXCLUDED.payload
WHERE evidence.source_records.payload IS DISTINCT FROM EXCLUDED.payload;

INSERT INTO evidence.source_records(snapshot_id,record_key,source_identifier,status,payload)
SELECT p.snapshot_id,'resolution:'||p.record_key,p.source_identifier,'planning_partition_resolution',
 jsonb_build_object('policy','dual-method-v1','partition_key',p.record_key,'acquisition_state',p.payload->>'state',
 'resolution',CASE WHEN p.payload->>'state'='empty' THEN 'complete_original_empty'
  WHEN p.payload->>'state'='success' THEN 'complete_original'
  WHEN p.payload->>'state'<>'partial' THEN 'uncollected_or_failed'
  WHEN jsonb_array_length(coalesce(p.payload->'conflict_ids','[]'))>0 OR jsonb_array_length(coalesce(p.payload->'duplicate_response_ids','[]'))>0 THEN 'partial_other_inconsistency'
  WHEN jsonb_array_length(coalesce(p.payload->'invalid_ids','[]'))=0 THEN 'partial_other_inconsistency'
  WHEN (SELECT count(*) FROM recovery_observations o WHERE o.snapshot_id=p.snapshot_id AND o.partition_key=p.record_key)
       <> jsonb_array_length(coalesce(p.payload->'invalid_ids','[]')) THEN 'partial_other_inconsistency'
  WHEN EXISTS (SELECT 1 FROM jsonb_array_elements_text(coalesce(p.payload->'invalid_ids','[]')) x(id)
       WHERE NOT EXISTS (SELECT 1 FROM recovery_observations o WHERE o.snapshot_id=p.snapshot_id AND o.partition_key=p.record_key AND o.id=x.id)) THEN 'partial_other_inconsistency'
  WHEN EXISTS (SELECT 1 FROM recovery_observations o WHERE o.snapshot_id=p.snapshot_id AND o.partition_key=p.record_key
       AND NOT EXISTS (SELECT 1 FROM recovery_assessment a WHERE a.snapshot_id=o.snapshot_id AND a.id IS NOT DISTINCT FROM o.id
       AND a.props IS NOT DISTINCT FROM o.feature->'properties' AND a.geo IS NOT DISTINCT FROM o.feature->'geometry'
       AND a.decision='accepted')) THEN 'partial_unresolved_geometry'
  ELSE 'complete_with_derived_geometry' END)
 || coalesce((SELECT jsonb_build_object('repair_policies',jsonb_agg(DISTINCT a.repair_policy ORDER BY a.repair_policy))
 FROM recovery_observations o JOIN recovery_assessment a ON a.snapshot_id=o.snapshot_id AND a.id=o.id
 AND a.props=o.feature->'properties' AND a.geo=o.feature->'geometry'
 WHERE o.snapshot_id=p.snapshot_id AND o.partition_key=p.record_key AND a.decision='accepted'
 AND a.repair_policy<>'dual-method-v1' HAVING count(*)>0), '{}'::jsonb)
FROM evidence.source_records p WHERE p.snapshot_id = current_setting('urf.planning_snapshot') AND p.status='planning_partition' AND p.payload->>'state'<>'split'
ON CONFLICT (snapshot_id,record_key) DO UPDATE SET payload=EXCLUDED.payload
WHERE evidence.source_records.payload IS DISTINCT FROM EXCLUDED.payload;

SELECT split_part(original_reason,'[',1) AS reason,decision,count(*) FROM recovery_assessment GROUP BY 1,2 ORDER BY 1,2;
SELECT payload->>'resolution',count(*) FROM evidence.source_records WHERE status='planning_partition_resolution' AND snapshot_id = current_setting('urf.planning_snapshot') GROUP BY 1 ORDER BY 1;
COMMIT;
