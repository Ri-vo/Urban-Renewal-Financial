# Offline R2 and R3 checks

The suites under `tools/r2_validation` and `tools/r3_validation` originate from
`experiments/r2-screening-rules` and `experiments/r3-public-data-validation`
respectively. They retain the offline cases and recorded evidence; the original
research and replay commands remain in those experiment directories.

R2 uses `domain/screening/r2_engine.py` and the service-owned Gocheok fixture.
The independent rounding check and golden cases retain their original behavior.
R3's captured sample bytes are protected by `.gitattributes` and checked against
the original manifests. Its optional raw replay reads `data/raw` here, which is
ignored by Git; without those locally supplied files the original test skips.
Do not commit raw or credential-bearing data.

The RV3 test inputs under `tests/fixtures/rv3_r5` are copied from the historical
R5 reports. Baseline input and binding use the identical LF-normalized copies in
`services/review_ui/data/r5`. The original source-lock identifiers and hashes are
retained. R3 source-lock entries are checked as LF-normalized Git blobs at
`a5cc4342dd945d9ad48c101812723eb90790516f`, and historical C1 entries use
`0442c66851233c1e8ffe16c9a95d77825525616d`. These checks require Git history.
Recorded evidence and synthetic checks do not establish legal or financial truth.
