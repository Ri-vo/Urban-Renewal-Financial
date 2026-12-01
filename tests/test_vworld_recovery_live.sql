-- Read-only assertions against the pinned 2026-12-01 retained evidence.
-- Not a synthetic provider response or a legal-boundary validation.
BEGIN READ ONLY;
DO $$ DECLARE n integer; BEGIN
 SELECT count(*) INTO n FROM evidence.source_records WHERE snapshot_id LIKE 'vworld:planning:20261201:%'
  AND status='planning_repair_assessment' AND payload->>'decision'='accepted';
 IF n<>83 THEN RAISE EXCEPTION 'expected 83 actual accepted variants, got %',n; END IF;
 SELECT count(*) INTO n FROM evidence.source_records WHERE snapshot_id LIKE 'vworld:planning:20261201:%'
  AND status='planning_repair_assessment' AND payload->>'decision'<>'accepted';
 IF n<>43 THEN RAISE EXCEPTION 'expected 43 actual quarantined variants, got %',n; END IF;
 SELECT count(*) INTO n FROM geo.planning_zones WHERE status='vworld_spatial_repaired_reference'
  AND (NOT public.ST_IsValid(geom) OR public.ST_SRID(geom)<>5186 OR public.ST_IsEmpty(geom));
 IF n<>0 THEN RAISE EXCEPTION 'invalid recovered geometry: %',n; END IF;
 SELECT count(*) INTO n FROM evidence.source_records WHERE status='planning_partition_resolution'
  AND payload->>'resolution'='partial_unresolved_geometry' AND snapshot_id LIKE 'vworld:planning:20261201:%';
 IF n<>92 THEN RAISE EXCEPTION 'expected 92 unresolved partitions, got %',n; END IF;
 -- Actual source cases cover an accepted self-touch and rejected nested shell.
 SELECT count(*) INTO n FROM evidence.source_records WHERE status='planning_repair_assessment'
  AND snapshot_id LIKE 'vworld:planning:20261201:%' AND payload->>'original_reason' LIKE 'Ring Self-intersection%'
  AND payload->>'decision'='accepted';
 IF n<>82 THEN RAISE EXCEPTION 'actual ring self-intersection count changed: %',n; END IF;
 SELECT count(*) INTO n FROM evidence.source_records WHERE status='planning_repair_assessment'
  AND snapshot_id LIKE 'vworld:planning:20261201:%' AND payload->>'original_reason' LIKE 'Nested shells%'
  AND payload->>'decision'='repair_methods_disagree';
 IF n<>11 THEN RAISE EXCEPTION 'actual nested shell count changed: %',n; END IF;
END $$;
ROLLBACK;
