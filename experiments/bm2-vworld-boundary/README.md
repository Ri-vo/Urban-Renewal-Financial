# BM2 · Guro-gu administrative reference boundary

**Decision: Blocked for Atlas.** Keyed WFS retrieval and geometry checks passed on 2026-11-09 KST. The returned feature has no verified source edition, and commercial display through an Atlas backend that passes WFS geometry to browsers lacks confirmed authorization.

Baseline: `f1e8893477c4fa08d5fe89e5afa8d688bf30b12f` on `main`. The probe reused the R3 [credential loader](../r3-public-data-validation/config/env.py), [response classifier](../r3-public-data-validation/acquisition/http.py), and registered localhost domain. It followed the G1 [Shapely and pyproj validation pattern](../g1-official-boundary/validate_gis.py). G1's parcel and redevelopment geometries were outside the probe.

## Live evidence

VWorld's [WMS/WFS API 2.0 reference](https://www.vworld.kr/dev/v4dv_wmsguide2_s001.do) identifies `lt_c_adsigg_info` for WFS and `lt_c_adsigg` for WMS. The linked [WFS field workbook](https://www.vworld.kr/contents/%EB%B8%8C%EC%9D%B4%EC%9B%94%EB%93%9C_WFS_%EC%BB%AC%EB%9F%BC%EC%A0%95%EB%B3%B4.xlsx) confirms `sig_cd` on rows 90–97. The keyed WFS 1.1.0 `GetFeature` query filtered on `sig_cd=11530`.

| Probe at 00:40:03 KST | Result | Response SHA-256 |
| --- | --- | --- |
| WFS 1.1.0 GetCapabilities | 200 XML. Advertised the district name `lt_c_adsigg`. The documented query name `lt_c_adsigg_info` worked in both direct feature calls. | `d0582aa27e3ab576e51f3023c176e10b7335b1c326e1beeabf302bf885b3a8b9` |
| WFS GetFeature, EPSG:4326 | 200 GeoJSON, 66,664 bytes, one exact feature | `677ff60114ac2b65ac63b893f78d95c58b9f85536ab4e460b5576b551b99ff1b` |
| WFS GetFeature, EPSG:3857 | 200 GeoJSON, 96,284 bytes, same feature | `a6d1938e04d1b76b1d0afed262cbfe7caaccd7f099035bf3570b4b7a29c0e92b` |
| WMS 1.3.0 GetCapabilities | 200 XML. Advertised `lt_c_adsigg`. Probe scope ended at capabilities. | `a7505a1416aeaa338adc3306f8454e54b808325374b3ddb9c0ded95f16ae8822` |

Both responses returned `lt_c_adsigg_info.175`, code `11530`, and `서울특별시 구로구`. Both declared their requested CRS in `crs.properties.name` as an EPSG URN. The EPSG:4326 GeoJSON used longitude, latitude. The EPSG:3857 GeoJSON used easting, northing and was inverse-projected to WGS84 using `Transformer.from_crs(3857, 4326, always_xy=True)`. Both were finite, valid, nonempty 2D MultiPolygons with one part, zero holes, and 2,466 coordinate positions including the closing position. Shapely 2.1.2 and pyproj 3.7.2 / PROJ 9.5.1 were used.

Both had WGS84 bounds `[126.813012, 37.473188, 126.903198, 37.517775]` at six decimals. WGS84 geodesic area was 20.0897 km², close to the district's published 20.12 km² and consistent with its southwest Seoul location. After projection of both results to EPSG:5179, their Hausdorff distance was 0.69 mm and their symmetric difference was 6.47 m². The comparison checks axis order and reprojection consistency between two responses from the same provider. The district area is a plausibility check. [Guro-gu district overview](https://www.guro.go.kr/e-book/access/ecatalogt.jsp?Dir=168&callmode=normal&catimage=&eclang=ko&start=18&um=s)

`source_edition=null`. The response contains no feature edition, effective date, or source snapshot ID. A repeat produced different response timestamps with the same feature identity and scalar diagnostics. The timestamps, hashes, and feature ID identify observations or records. The catalog's January 2025 temporal coverage and July 2025 metadata edit have no verified link to the live feature's edition. Localhost access was observed twice in one session. Production-domain access, quota behavior, and long-term availability remain unverified. [MOLIT catalog metadata](https://www.data.go.kr/catalog/15059008/openapi.json)

## Product-use terms

VWorld's [current terms](https://www.vworld.kr/v4po_prcint_a001.do) were fetched via the official reference footer and took effect on 2026-10-30. The [copyright policy](https://www.vworld.kr/v4po_prcint_a006.do) calls for checking the specific material's KOGL marking and giving concrete attribution.

| Use | Verified terms and BM2 disposition |
| --- | --- |
| Commercial display | Articles 13 and 20 generally permit compliant API integration, application distribution and commercial activity. Permission for Atlas to serve the WFS feature through its own backend remains unresolved under Article 19. |
| Modification | Articles 13 and 19 restrict alteration and reuse of service content without consent. Confirm permitted reprojection, GeoJSON conversion and any later simplification for this layer. |
| Caching | Article 19 restricts unauthorized storage and points to separately licensed download materials. Confirm permitted retention, TTL, and storage locations for WFS data. |
| Redistribution | Article 19 restricts providing retrieved information to others without prior consent. Confirm browser delivery of coordinates, even for an uncached endpoint. |
| Attribution | Article 13 requires the operator's prescribed identification on results. Confirm its exact wording and placement plus any dataset and third-party credits. |

The [MOLIT catalog](https://www.data.go.kr/catalog/15059008/openapi.json) lists KOGL Type 1 and flags third-party rights. [KOGL Type 1](https://www.kogl.or.kr/info/licenseType1.do) permits commercial use, modification, and sharing of covered material with attribution. The catalog does not identify the rights holder or establish that its license covers the exact returned WFS feature and Atlas delivery route. No applications or permission requests were submitted.

## Reproduce the WFS observation

Use Python 3.12 with the pinned [R3 dependencies](../r3-public-data-validation/requirements.txt). Run from the checkout root with the existing registered credential in `VWORLD_API_KEY` or `v_world_api`, or pass the absolute path of the existing untracked credential file to `load_credentials`. Keep credentials and response geometry in memory. Capture only scalar diagnostics and hashes. The response hashes include the response timestamp.

```python
import hashlib
import os
import sys

import requests

sys.path.insert(0, "experiments/r3-public-data-validation")
from acquisition.http import classify, redact
from config.env import load_credentials

load_credentials()  # Or load_credentials(path_to_existing_env_file).
key = os.environ["VWORLD_API_KEY"]
if not key:
    raise SystemExit("VWorld credential missing")
filter_xml = (
    '<ogc:Filter xmlns:ogc="http://www.opengis.net/ogc">'
    '<ogc:PropertyIsEqualTo><ogc:PropertyName>sig_cd</ogc:PropertyName>'
    '<ogc:Literal>11530</ogc:Literal></ogc:PropertyIsEqualTo></ogc:Filter>'
)
for epsg in (4326, 3857):
    try:
        response = requests.get(
            "https://api.vworld.kr/req/wfs",
            params={"key": key, "domain": "http://localhost",
                    "service": "WFS", "version": "1.1.0", "request": "GetFeature",
                    "typename": "lt_c_adsigg_info", "output": "application/json",
                    "srsname": f"EPSG:{epsg}", "filter": filter_xml, "maxfeatures": "2"},
            timeout=(10, 30), allow_redirects=False,
        )
    except requests.RequestException as exc:
        print(epsg, "transport_error", type(exc).__name__)
        continue
    result = classify(response.status_code, response.content, "features")
    print(epsg, response.status_code, result["outcome"],
          redact(result.get("service_code") or "", (key,)),
          result.get("record_count"), hashlib.sha256(response.content).hexdigest())
```

If retrieval fails, use the redacted OGC or VWorld service code alongside HTTP status. `INVALID_KEY`, `INCORRECT_KEY`, and `UNAVAILABLE_KEY` indicate a key or domain problem. A provider response identifying an unknown type name indicates layer availability. Missing or invalid parameters and filter errors indicate request format. Transport errors, throttling, HTTP 5xx, service exceptions without a more specific cause, and malformed payloads are service or transport failures. An empty valid collection is a separate result. Capabilities naming alone is insufficient to classify layer failure.

## FM2 handoff and reopening conditions

Keep the district boundary disabled and retain the existing candidate-list and district-filter fallback. BM2 delivers a research record only. There is no backend GeoJSON response contract for FM2 to wire. The district reference layer must remain independent of site Points and redevelopment Polygons. Real-site Pin OFF, B1 `geometry=null`, Recorded selection, Finance, and legal Rule OFF remain the operating boundaries. FM2/D4 own rendering and UX.

Reopen when provider evidence ties this exact layer and feature to a named edition or effective date and explains the refresh policy. Obtain applicable terms or documented authorization for commercial browser delivery, any conversion or modification, caching policy, redistribution, and exact attribution, including any third-party rights and production-key requirements. Then verify the production request path and add an independent Python response with source, edition, eligibility and WGS84 GeoJSON, plus offline success, empty, invalid CRS, invalid geometry, unknown edition, uncertain permission, and API failure tests. Check the existing candidate and district fallback on all failures.
