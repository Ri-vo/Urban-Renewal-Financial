## R7 Data Purity: bounded documentary validation across three jurisdictions

Task: https://app.notion.com/p/410fdcc06fc781d2b9dcdff6c0d1b70d

Validate the safe use and failure boundaries of Gaepo Jugong 5 (Gangnam),
Yeongtong 2 (Suwon), and Sajik 1 (Cheongju) against official EUM notices.
Preserve the public source snapshots, exact hashes/row locators, notice/legal
basis/version and boundary/rights matrices, actual download failures, and a
reproducible research packet. Identity is verified only for the dated document:
3/3; operational GIS/full PNU validation 0/3; quantitative legal applicability 0/3.
One raster map acquired; five of six attachment probes returned HTTP500 HTML.

Owned files: experiments/r7-data-purity/**; .github/workflows/r7-evidence.yml.
Upstream: main 7204589; public MOLIT CSV research input from R6 commit
87561cf7dbebc865b361fb82c56c8fdc9ea639ae, no R6 implementation/PR copied.
Packet r7-purity-v1 is research-only, no shared product schema change.

Direct validation: 17 offline unittest cases; compileall; byte-for-byte report
replay. Independent expected documentary IDs/dates/names plus synthetic
counterexamples for ambiguous identity, dates/notices, wrong geometry/PNU,
cross-jurisdiction rules, unknown rights, and source drift. CI does not acquire
live data or certify legal/PF truth. See README and reports/test_results.txt.

Research completion: conditional closure under the task's stopping rule,
with evidenced unavailability and safe fallback; not nationwide legal validity.
All product geometry/PNU/limits remain null, legal verdict needs_expert, rule and
product activation false. Effective dates/latestness/whole parcel population,
CRS/area and operational GIS rights remain unverified. Full source PDF retained
locally only; public URL/hash/reacquisition and visual inspection record included.

Downstream: B1 source adapter; X1 ID/snapshot; B2/RG1/RG3 quantitative law/activation;
DEV2 display restrictions; I1 browser E2E; I2 operational rights/release.
Handoff is documented, recipient adoption has not been performed.

Merge criteria: applicable CI success, owned isolated diff, no secrets/unsafe
activation/conflicts. CI result recorded separately after actual execution.
No downstream adoption or unavailable legal activation evidence is invented as
a technical merge hold. **Do not merge or enable auto-merge: explicit user request.**
November 13 R7 deadline and November 17 Alpha Must scope unchanged.
