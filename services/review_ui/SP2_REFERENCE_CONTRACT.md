# SP2 synthetic reference contract (offline, inactive)

Owner: [SP2 Notion](https://app.notion.com/p/413605450adc81a29f24da661ef6a5f7).
Policy authority: [SP1](https://app.notion.com/p/413605450adc8185a8a7ec98e6b64541).

## Scope and activation

- Current code is **offline synthetic contract only**. There is **no HTTP route**, frontend layer, data acquisition, or real-site activation. The synthetic Site namespace is mock:sp2:*.
- Do not add OA-22712 coordinates, converted SHP/GeoJSON or derived points to fixtures, responses, or GitHub. G1 confirmed valid reference geometry but provider metadata lists KOGL Type 4 (non-commercial/no derivatives); authorization to transform/derive/serve is not verified.
- Guro-gu administrative reference remains the existing VWorld WFS -> WMS -> list fallback. The new project reference must use another source/layer when separately approved.
- B1 fields.geometry remains null for Gocheok 4. This contract never upgrades legal-effective project polygons, PNU membership, BCR/FAR or screening Rule OFF.

## Contract

The pure function synthetic_reference_bundle takes a synthetic Site, matching selected Site and snapshot, an EPSG:4326 Polygon/MultiPolygon, and the synthetic fixture rights state. It returns a GeoJSON FeatureCollection with **two distinct features**:
1. project_reference_polygon (reference_only=true, legal_effective_at=null);
2. derived_representative_point (point_on_surface of the validated polygon, derived_from=the reference feature).

The source envelope declares source_namespace/source_record_id, edition, CRS, transform_method, positional_uncertainty, site snapshot, usage_rights and legal_claim_eligible=false. It does not assert real data rights or an effective legal edition.

A caller cannot pass a real Site ID, mismatched selected Site, stale snapshot, or unknown/revoked/expired rights. Invalid geometry, non-finite/out-of-Korea WGS84 coordinates, swapped axes, unverified CRS, self-intersection, empties and excessive coordinate counts are rejected with stable error codes. Representative points are verified to lie in the geometry, including concave polygons, holes and MultiPolygons. MultiPolygon's point-on-surface picks **a** valid component, not a legally designated representative component.

Run: python -m pytest tests/test_sp2_reference.py -q -p no:cacheprovider.
The root offline suite in tools.verify includes these tests. No live API/GIS/legal validation is performed.

## Future handoff, not yet implemented

SP2: obtain explicit source-specific evidence for inspection, transformation, derivative Point, storage, server-to-browser delivery, audience, expiry/revocation and attribution; verify source edition/Site crosswalk/CRS and accuracy. If any element is unknown, keep real reference data OFF. The fixed source layer for BM4 is not a substitute.

FM2/D4: when a real source is authorized, use a separate MapLibre GeoJSON source and fill/line + derived marker with opt-in controls, provenance/uncertainty labels and list fallback. Never reuse an administrative boundary as project polygon. Retain selected Site/version/snapshot safeguards.

I1: run actual browser tests for granted display and blocked/expired/mismatched/stale/invalid cases, plus existing Record/list/Finance scenario-only/legal Rule OFF. Offline unit tests cannot be counted as real browser or live-source PASS.
