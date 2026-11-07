# R8-B — Live legal API and bounded quantitative validation

**Administrative followup.** [ADMINISTRATIVE_CROSSWALK.md](ADMINISTRATIVE_CROSSWALK.md)
records the three-site plot and version investigation, claim-specific results and HTTP evidence.

**BuildingHUB followup:** [BUILDINGHUB.md](BUILDINGHUB.md) documents three
authenticated sources and a deterministic non-legal claim path. Legal applicability,
activation and the existing completion gate remain unchanged.

**Real-site followup:** [REAL_SITE.md](REAL_SITE.md) supersedes the original API-only
stopping/completion assessment below. Done remains false until a real-site applicable
rule is independently validated, executed through the backend and scoped-activated.
Current result: actual X1/B2 HTTP integration verified with legal outputs blocked,
no real-rule activation. Existing API metrics below describe the original51-call
pass; the followup made6 separate bounded historical gap calls, all successful.

**PARTIALLY VERIFIED.** Both approved authentication paths worked. Six national
documents and Seoul/Sejong ordinances were retrieved with distinct older versions.
Six BCR/FAR document values and their arithmetic were independently checked.
Project legal applicability remains **BLOCKED**, all current legal thresholds null,
activation false. No production rule, product specification, GIS/PNU or finance code changed.
Task: https://app.notion.com/p/410fdcc06fc7813d96e4c3e1a8c0c862
Reference date: 2026-11-07 (Asia/Seoul); exact UTC request/retrieval times are in the ledger.

## 1. API capability matrix

| Path | Endpoint under HTTPS | Auth | Demonstrated operations | Limits |
| --- | --- | --- | --- | --- |
| A, MOLEG DRF | www.law.go.kr/DRF/lawSearch.do | OC | eflaw current/history; ordin current/history | admin list denied for this OC |
| A, MOLEG DRF | www.law.go.kr/DRF/lawService.do | OC | eflaw MST+efYd; ordin MST, current and older | admin body denied; attached files not downloaded |
| B, data.go MOLEG gateway | apis.data.go.kr/1170000/law/lawSearchList.do | serviceKey | current national-law lists | no body/history operation documented in this service |
| B | …/ordinSearchList.do | serviceKey | current municipal lists | title search is broad and paginated |
| B | …/admrulSearchList.do | serviceKey | administrative-rule list | cannot substitute for missing provision text |

XML was tested. A documents HTML/JSON; those formats were not tested. The public
portal advertises development traffic 10,000; account-specific remaining quota and
A numeric quota are unverified. No load/quota exhaustion testing. Source attribution:
법제처 국가법령정보센터, accessed through DRF or the data.go sharing gateway.
The B page states source attribution/third-party rights; account terms, commercial
redistribution and attachment rights need I2 confirmation before production reuse.

Official documentation inspected:
[A current search](https://open.law.go.kr/LSO/openApi/guideResult.do?htmlName=lsEfYdListGuide),
[A body/version parameters](https://open.law.go.kr/LSO/openApi/guideResult.do?htmlName=lsEfYdInfoGuide),
[ordinance search](https://open.law.go.kr/LSO/openApi/guideResult.do?htmlName=ordinListGuide),
[ordinance body](https://open.law.go.kr/LSO/openApi/guideResult.do?htmlName=ordinInfoGuide),
[administrative rules](https://open.law.go.kr/LSO/openApi/guideResult.do?htmlName=admrulInfoGuide),
[B service/operations](https://www.data.go.kr/data/15000115/openapi.do).
Machine matrix: `reports/api_capabilities.json`.

**Source overlap:** all eight comparable current list pages match on document ID,
version serial, title, promulgation/effective dates and amendment number; municipal
authority also matches. B returns DRF detailed-source links. These observations
support overlapping MOLEG content, **not independent corroboration** or a proven
identical backend implementation. Admin equivalence is untested because A denied
access. Seoul's broad query has 30 records, only the first20 were compared; the exact
city ordinance was present. No coverage claim for unreturned pages or future versions.
`reports/source_equivalence.json` records the fields, counts and comparison hashes.

A is the body/version source. A failed list can be retried through B only after an
explicit same-query/target returned-page equivalence check and only for transport,
HTTP or provider outages. No fallback on permission/authentication/schema errors,
empty results, historical queries or body requests. The guard is implemented and
offline tested; **automatic live failover was NOT TESTED**. Live calls compared both
paths independently rather than silently replacing failures.

## 2. Live call evidence report

`reports/live_calls.json` contains all51 authenticated operations:49 successful,
2 permission failures, all HTTP200. Initial probe5/5; frozen main matrix37/38;
followup7/8. Success is retrieval/schema success, not legal correctness. No retries
or fabricated zero-result records. Initial local network denial and import/newline
setup failures occurred before any authenticated API request and are not in this
provider-operation denominator.

The 38-call main matrix includes9 A searches,9 B searches,8 A current bodies and
6 national history searches+6 older bodies. Followups distinguish pagination and
version selection from absence. A admin list/body both returned the explicit HTML
message “미신청된 목록/본문에 대한 접근입니다.”, despite HTTP200. The classifier records
permission_failure, not authentication_failure, empty law or source absence. B admin
list returned 도시·군관리계획수립지침, serial2100000282348, effective2026-07-08.
No admin provision was verified.

Each capture preserves provider/endpoint/method, sanitized parameters, HTTP status,
provider code, format, schema result, IDs, dates, retrieval timestamps, raw response
SHA256 and saved sanitized SHA256. Provider body responses do not always supply a
result code; these remain null. Credentials and provider-owned OC values in links
are redacted. Full sanitized captures/normalized text stay in ignored `private/`;
the PR includes selected public-law XML excerpts, their exact-byte hashes and parent
response hashes. Excerpts omit supplements/tables and are explicitly labeled partial.
Text is preserved; XML escaping/serialization may differ from original response bytes.
Raw and sanitized hashes therefore have separate meanings.

Reproduce offline:

```powershell
python -m unittest discover -s experiments/r8-legal-api/tests -v
python -m unittest discover -s experiments/r2-screening-rules/tests -v
$env:PYTHONPATH=(Get-Location).Path
python -m pytest tests -q -p no:cacheprovider
python -m compileall -q experiments/r8-legal-api
```

Explicit live replay (maximum60 validated plan operations, no arbitrary endpoints):

```powershell
python experiments/r8-legal-api/replay_live.py --live --env-file <local-env-path> --plan experiments/r8-legal-api/reports/live_calls.json --output experiments/r8-legal-api/private/new-run
```

Use `law_open_api`/`LAW_OC` and `data_go_api`/`DATA_GO_SERVICE_KEY` locally.
Never put values on a command line or in the PR. `run_live.py` also supports a new
bounded discovery pass. `build_evidence.py` rebuilds this published packet from the
retained named private runs; a fresh replay gets its own manifest because provider
current versions may change. Offline CI needs no credentials or external acquisition.

## 3. Legal source normalization contract

See `NORMALIZATION.md`, `reports/source_ledger.json` and the focused implementation.
IMPLEMENTED:18 normalized successful body captures, representing8 current documents,
8 distinct older documents and2 initially selected same-version municipal captures.
Those2 are preserved as failed historical-selection evidence, **not** counted as
distinct older versions. Evidence traces reuse the unchanged R2 Evidence dataclass
through B2's hash-verified loader; R3 redaction is extended for OC. No parallel
production Rule registry, activation record, ledger or service contract was created.

## 4. Temporal validation report

| Document | Older effective date | Current effective date |
| --- | --- | --- |
| 도시 및 주거환경정비법 | 2026-06-02 | 2026-07-01 |
| same, 시행령 | 2026-06-30 | 2026-07-01 |
| same, 시행규칙 | 2025-07-29 | 2026-02-11 |
| 국토의 계획 및 이용에 관한 법률 | 2026-06-03 | 2026-07-01 |
| same, 시행령 | 2026-09-08 | 2026-09-18 |
| same, 시행규칙 | 2026-09-15 | 2026-09-18 |
| 서울특별시 도시계획 조례 | 2026-03-30 | 2026-07-13 |
| 세종특별자치시 도시계획 조례 | 2025-03-07 | 2026-02-27 |

VERIFIED retrieval:8/8 distinct older/current pairs. National queries use eflaw
nw=1+LID, then MST+efYd. Ordinance nw=2 includes current versions; strictly earlier
effective date and distinct serial must be selected. Seoul needed org6110000 and
display100 after broad first5 results did not contain its exact title. No new adapter
code was needed. Do not sort versions solely by promulgation date: e.g. urban law
current promulgation2026-03-05 precedes older-effective edition's promulgation2026-06-02.

`reports/temporal_validation.json` contains immutable requested identifiers, dates,
changed text locators and supplemental-node counts. Six national pairs each have
one changed text locator, Seoul5, Sejong15; this is a structural text comparison,
not an interpretation of legal effect. National metadata-only effective-date tags
are excluded from text diffs. Supplemental material was present in all successful
bodies; attached-table nodes/links were recorded, but links were not followed and
completeness was not certified. Exact supplement/transitional applicability, repeal
intervals, subsequent changes and project-specific priority remain unresolved.
Reference-date applicability is BLOCKED8/8. Successful older retrieval does not
establish which historical rule governs a particular project.

## 5. Quantitative validation report

Manual source checks were frozen in `fixtures/manual_checks.json` after direct
inspection of provider text, independently of extraction and R2 computation.
`reports/quantitative_validation.json` preserves source lines, full selected article
text, locators, raw hashes and R2-compatible Evidence. Six selected value/unit spans
match6/6. Independent Fraction arithmetic verifies maxima for an explicitly
assumed1000m² denominator; exact-boundary and0.0001m² exceedance tests pass.

| Source / provision / Type3 residential | BCR | FAR | Document arithmetic at assumed1000m² |
| --- | --- | --- | --- |
| National planning decree §§84(1)5 /85(1)5 | 50% | 100–300% interval, upper300% | footprint500m²; counted GFA3000m² |
| Seoul ordinance §§44(1)5 /48(1)5 | 50% | 250% | footprint500m²; counted GFA2500m² |
| Sejong ordinance §§50(1)5 /54(1)5 | 50% | 300% | footprint500m²; counted GFA3000m² |

These are general statutory/municipal document observations. They are not project
approved values or measured legal areas. Sejong's Type3 FAR text explicitly defers
released areas to the district plan; other exceptions/incentives also exist.
No general value overrides a project-specific decision. Source-kind/version/scope
conflicts block promotion rather than picking the largest or newest number.

Height/land-use: both ordinances' article16 contains a conditional10m structure
limit and permitted building-type/area conditions for land subject to specified
purchase provisions. This is observed source text, **not a universal redevelopment
height rule**. Its applicable site conditions and broader zoning/attached-table
restrictions are BLOCKED. Project-specific density/housing-unit requirements are
NOT TESTED because no approved project source was selected in this legal-only pass;
values remain null. Korean multiplier quantities (e.g.1천300) and comma notation
are unsupported by the bounded extractor and rejected, not truncated to300.
The6/6 extraction rate applies only to these six decimal percent spans.

## 6. Cross-jurisdiction transfer report

`reports/transfer.json`: Seoul and new legal holdout Sejong used the same adapter,
parser, normalizer, evidence mapper and arithmetic checks. Current bodies2/2,
strictly older bodies2/2, normalized4/4, manually checked municipal values4/4.
Additional adapter code per municipality:0. Configuration: title/exact authority;
Seoul historical search additionally used its official org code. Shared parser
handles Seoul top-level 별표단위 and Sejong 별표-container schema variation.
Manual title/provision review remains necessary; elapsed effort/savings were not measured.
Applicable municipal rules0/4, blockers4/4; legal accuracy/false-pass rate null.
Two purposive jurisdictions do not demonstrate nationwide support.

## 7. Implementation, validation and handoff

IMPLEMENTED: scoped source adapter, safe optional live runners, deterministic
parser/date/jurisdiction/quantity/evidence/fallback/conflict guards, partial public
source fixtures and7 deliverables. Tests:29 focused,38 existing R2,138 root tests
+8 subtests passed; compile passed. Local setup initially failed on default TEMP
permissions, PYTHONPATH, CRLF-pinned fixtures and loopback permissions; corrected
without content changes. Final root regression ran with local loopback access and
no external acquisition. GitHub CI is a separate PR check, not legal validation.

RG1/RG3/B2 receive immutable source/request/hash/date/provision evidence and blockers.
No RuleDefinition is activated, no ActivationRecord created. V1 owns any later
real-site independent expected result; P8 owns promotion claims; I2 owns account
quota/terms. No producer/consumer schema changed, existing R2/B2/X1 regression passed.

Bounded research deliverables evaluated. R8-B DoD remains PARTIALLY VERIFIED rather
than fully Done: admin scope permission and complete supplementary/exception/site
applicability checks remain. No internal legal-professional signature is imposed
as a blanket prerequisite. User action: enable administrative-rule list/body scope
for the existing OC application if that coverage is wanted; existing credentials
were sufficient for national and municipal calls. No new credentials required for
those demonstrated operations. PR stays open; no automatic merge.
