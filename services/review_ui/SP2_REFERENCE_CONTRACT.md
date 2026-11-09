# SP2 synthetic reference contract (offline, inactive)

Owner: [SP2 Notion](https://app.notion.com/p/413605450adc81a29f24da661ef6a5f7).
Policy authority: [SP1](https://app.notion.com/p/413605450adc8185a8a7ec98e6b64541).

## Scope and activation

- The pure contract remains **synthetic only**. An isolated, loopback-flag-gated SP2 research lab now provides a **fictional-only HTTP response and MapLibre page**, without data acquisition or real-site activation. The synthetic Site namespace is mock:sp2:*.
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

I1: use synthetic Chrome replay evidence separately from real-project/live-source E2E. Keep the existing Record/list/Finance scenario-only and legal Rule OFF checks. Mock rendering never proves source rights.

## Approved policy B — separate gate decisions (2026-11-09)

| Gate | Status and evidence |
| --- | --- |
| TECH | G1 verified real Gocheok4 source transform and validity. PR #76 pure synthetic bundle tests passed. Isolated SP2 MapLibre/browser path added for independent CI validation; the real Gocheok4 browser path remains untested. |
| RESEARCH_USE | Public download/inspection recorded. File format conversion, CRS conversion, derived Point, local browser transfer and copies each need a separate legal basis or applicable exception analysis; academic purpose is not a blanket grant. |
| PUBLIC_DEPLOY | NOT APPROVED for real OA-22712 geometry, derived features, cache, or commercial product. |
| LEGAL_EFFECT | UNVERIFIED, B1 geometry=null, Rule OFF. |

## Synthetic lab

The ordinary local server exposes /sp2.html and /api/atlas/sp2-synthetic-reference?scenario=valid only when SP2_ENABLE_SYNTHETIC_REFERENCE=1. Both are disabled by default (404). Build the React frontend first. The ordinary product / entrypoint is unchanged.

Known scenario values: valid, concave, hole, multipolygon, rights_revoked, rights_unknown, stale, mixed_site, invalid_crs, invalid_polygon. The fixed valid scenarios return source_namespace=sp2_synthetic_fixture, a fabricated mock:sp2:alpha identity, matching snapshot and a two-feature Polygon/Point collection with legal_claim_eligible=false and usage_rights.real_data_delivery=false. Negative cases return 422 with only a stable error (no coordinates). Invalid query or unknown scenario returns 400. No arbitrary geometry, user-supplied Site, external API calls, source files or real-project coordinates are accepted.

MapLibre namespaced source/layers: sp2-project-reference, sp2-reference-fill, sp2-reference-line, sp2-derived-point; independent of BM4 administrative preview. Tested browser acceptance: visible fill/line/point, Point selection, blocked rights/stale/mismatched Site/CRS/invalid geometry, WebGL fallback, no external requests. These are TECH-only criteria and do not confer real-source permissions.

Offline: python -m pytest tests/test_sp2_reference.py tests/test_sp2_http.py -q -p no:cacheprovider
After React build: python -m tests.sp2_browser tmp/sp2-browser
The main CI runner includes these checks. CI passing is not a substitute for actual OA-22712 research use authorization or real-site browser evidence.
