# G1: Gocheok 4 boundary and parcel evidence

Task: https://app.notion.com/p/40ffdcc06fc781bc9654f4030c94f6fa

Owned diff: this directory and `.github/workflows/g1-evidence.yml` only.
Upstream: main `ea8aca03b7fd44e6dd6539391f3a097fcf708f9f`; reuse R3 capture/parser
and B1 `services/data_adapter/schema.json#/$defs/field`. No adapter, shared schema,
legal rule, UI, credential or source geometry is changed.

Direct gate: offline evidence consistency, B1 field compatibility, fixed independent
PNU examples (including mountain flag), missing-value and safety assertions.
Optional local GIS replay uses separately acquired source files; routine CI never
downloads data or uses credentials. Research closure does not activate a feature.
X1/B1/DEV2 own contract adoption, serving permissions and UI/release evidence.

See [report](reports/gis_validation_report.md), [version matrix](reports/notice_version_matrix.csv),
[parcel crosswalk](reports/parcel_crosswalk.csv), [DataEvidence](reports/g1_dataevidence.json).

## Reproduce

Install `requirements-gis.txt` separately for GIS replay. Download the exact public
documents using the URLs/method/parameters in `reports/source_access_manifest.json`.
Keep restricted OA-22712 ZIPs and all raw HTTP responses outside version control.
Their download is for inspection only; do not publish geometry or transformed copies.
Use the manifest's local `name` values. Verify SHA-256 before interpreting a replay.

```
python experiments/g1-official-boundary/validate_gis.py --raw-dir tmp/g1-research --output tmp/g1-replay.json
python -m unittest discover -s experiments/g1-official-boundary/tests -v
```

The WFS requests reuse R3 `config.env.load_credentials` and `acquisition.http.capture`:
endpoint `https://api.vworld.kr/req/wfs`, WFS 1.1.0 GetFeature,
`lp_pa_cbnd_bubun`, JSON, `EPSG:4326`, maxFeatures=10, domain=http://localhost,
OGC PropertyIsEqualTo pnu with each crosswalk key. Supply the local key privately;
never save a URL containing it. The sanitized request manifest preserves the exact
filter, redacted key, HTTP outcome and response/saved hash. This is three new
official-parcel checks, not a repeat of general API authentication/coverage work.

Historical source files may change or disappear. Hash mismatch is a new observation,
not permission to overwrite this dated evidence. Geometry validity is computational,
not a legal surveying or commercial-use certification.
