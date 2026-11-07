# R8-B real-site applicability and backend investigation

**PARTIALLY VERIFIED; Rule OFF; Done=false.** Reused project evidence supports
document comparisons and an actual inactive backend evaluation. No candidate has
an independently established actual legal BCR/FAR answer, so none was activated.
This supersedes any implication that finishing the earlier API pass could complete
R8-B. Task: https://app.notion.com/p/410fdcc06fc7813d96e4c3e1a8c0c862

## 1. Existing evidence readiness matrix

`reports/readiness_matrix.json` ranks10 candidates by the requested evidence
dimensions: identity, notices, jurisdiction/dates, zoning/quantitative evidence,
area definitions, existing backend fit and independent expectations. This is a
qualitative readiness ordering, not a statistically measured score or legal verdict.

| Rank / candidate | Reused evidence | Specific legal-rule readiness / selection |
| --- | --- | --- |
| 1 MM7 Lot1 | RG2/R03 original Jungnang2026-94; official project260900001189v94; existing R8-B statutory/Seoul bodies | Same-edition lot/zoning area and explicit BCR/FAR tiers; primary source rehashed/text re-extracted and table p7/omission p20 visually rechecked. Primary candidate, with B1–B7 gaps retained |
| 2 Gocheok4 | R1/R3 observed project1081; R2/B2 source fixtures; G1 2026 change metadata; X1/V1 | Existing backend fit and published areas, but mixed zoning and subsequent nonpublic amendment. Selected negative transfer; no current legal result |
| 3 Imgwang3 | R8 official followup project650900001379Z39, Seoul2025-385 original | Identity/type/address confirmed; printed385 vs drawing filename395 conflict, omitted plan and no actual BCR/FAR legal oracle. Prior register reused; original not re-audited here |
| 4 Goejeong7 | R8 official followup BARA_0000000030069;2021-457→2025-48 originals | Area95890→96036.4 and amendment known;2025-333 temporal effect unreviewed. No same-legal-site numerator/denominator oracle in inspected packet |
| 5 Songdo Yeongnam | BARA_0000000000083;2021-89→2021-109,2025-26 management amendment | Plan area26979.1→26984.1 observed; drawings/conditions/approval chronology and legal ratio oracle unresolved |
| 6 Guwol3-dong row1481 | BARA_0000000000524; Incheon2025-309;37 residential lots | Partial lot list7155.9 vs district13998.5 is not legal site area. No quantitative legal input oracle; not rejected merely for missing full PNU |
| 7–9 Gaepo5 / Yeongtong2 / Sajik1 | R6 identity reviews and R7 official dated notices/register | Useful identities/cited laws; R7 did not establish stronger same-version legal density/area expectations. No completed research reopened |
| 10 Wondae2 | R8 historical council record; false redevelopment identity join rejected | Current official ID unresolved; no safe quantitative rule scope |

R8 records are pinned to f2eb52cc635698993d54b70b3022f15682f2fa3f, with the
source JSON hash in the matrix. R8-A26/C27/official28 remain unmerged; no spatial
code or prerequisite files were copied into PR29. R6/R7/G1 remain their own scopes.
MM7's source-scoped identity is stronger than a guessed catalog join; no fabricated
B1 record was created. Gocheok's existing recorded B1 path was actually executed.

**Rule-specific spatial requirement:** whole-district official geometry and full
PNU are not universal prerequisites for every legal comparison. Reliable official
documents can establish a scoped legal site and its counted areas. Current BCR/FAR
candidates fail because the same-legal-site denominator/numerator and conditions
are unverified, independently of the unresolved complete-boundary claim. R2 also
currently requires nonempty parcel scope for active density evaluation; there is no
evidence-backed alternative scope adapter here, and that guard was not weakened.

## 2. Real-site applicability report

Source packet: `fixtures/real_site_packet.json`; original PDF SHA256
21d75fb25edf3376b35c2c5b989ead1fd5fa2819584dd408fb6e08a0eb62fac4,25 pages.
Reused original is in root tmp/rg2-bcr/aug-week2, acquired by preceding RG2 work;
this followup did not download it again. PDF text pp1/2/7/16/20 is retained with an
excerpt hash; table alignment was independently visually checked using the retained
p7/p20 images. Pypdf emitted malformed-object-pointer warnings; PDF hash and the
visual table checks, rather than text extraction alone, support selected values.

MM7 Lot1 plan observations (not current legal inputs): district58400.9m²;
lot50565.4m² (prior50580.4); Type3 residential area50565.4m²; BCR≤50%, design19.62%.
FAR has separate tiers: general Seoul Type3 municipal250%, plan ceiling266.09%,
notice legal-upper300.00%, design299.97%. Notice p7 cites Urban Renewal Act54 and
Seoul Urban Renewal Ordinance30 for the FAR-related housing provision. This alone
does not prove all incentive/application conditions. Plan FAR above250 is not
automatically a violation and must not be reduced to the general ordinance value.

Height120m/35 floors/elevation149m and1515 planned housing units are observed only.
No active height/unit condition was evaluated; architectural review/approval-stage
adjustments are expressly possible in the notice. No ratio is reverse-engineered
into an observed building footprint or counted GFA.

The document comparison date is2026-08-13; **legally controlling application/approval
reference date remains null**. The initial R8-B planning decree edition effective
2026-09-18 postdates the notice, so it was rejected for that dated comparison.
Reused statutes/ordinance plus6 new authenticated historical calls selected these
date candidates (not a complete applicability determination):

| Source | Version request / effective date | Scope |
| --- | --- | --- |
| National planning decree | MST287269 /2026-07-01 | §§84/85 document-date comparison |
| Building decree | MST288339 /2026-07-28 | §119 area definitions; actual exclusions unresolved |
| Building Act | MST273437 /2026-02-27 | §55 BCR definition |
| Urban Renewal Act | existing R8-B MST284065 /2026-07-01 | §§16/17/54 notice/legal framework |
| National Planning Act | existing MST284013 /2026-07-01 | §§77/78 |
| Seoul planning ordinance | existing MST2149501 /2026-07-13 | §§44–48; general limits/exception pathways |

`fixtures/real_site_legal_sources.json` preserves selected provision XML, immutable
requests, original hashes and supplement counts. Full supplements remain in retained
captures; their applicability is not certified. `reports/site_historical_calls.json`
records the6 successful calls separately from the original51-call API pass.
No administrative-rule permission retry or nationwide data acquisition was made.

**Disposition:** BCR/FAR document observations LIMITED; source/independent document
arithmetic VERIFIED; actual project applicability BLOCKED. No default priority
between national, municipal and project tiers is inferred. Relevant notice history
2024-27→2025-52→2026-32→2026-94 is preserved as cited history; not all originals
were re-inspected. Later absence, application-event transitions and special conditions
are unproved. No unchanged general50% standard substitutes for these missing facts.

## 3. Independent validation report

Reused RG2 T1/T2/T3/T5 expectations, independent rational calculations versus
the existing R2 decimal-comparison helper:

| Hypothetical footprint / document area | Expected residual100B−50A | Actual exact residual | Comparison |
| --- | --- | --- | --- |
| 25281.7 /50565.4 | −100 | −100 | within documented limit |
| 25282.7 /50565.4 | 0 | 0 | equality within |
| 25282.7001 /50565.4 | 0.01 | 1/100 | over despite display50.00% |
| old boundary25290.2 /new50565.4 | 750 | 750 | over; area amendment cannot reuse old result |

All4 matched. These footprints are **hypothetical boundary fixtures**, not measured
project legal building areas. Actual project legal expected value=null, legal
accuracy/false-pass rate=null. The expected backend result is independently a
blocked/null result because the known prerequisite gaps remain; there is no positive
real-site legal oracle. This is not successful full legal end-to-end verification.

## 4. Backend integration report

Actual executed path, no mocked service: existing X1 Handler HTTP POST
`/api/b2/evaluate` → existing B2 strict transport → ScreeningService → pinned
unchanged R2.evaluate. `reports/real_site_execution.json` saves6 actual responses:
MM7 BCR, MM7 FAR, conflicting source, before-notice historical request, Gocheok
negative and attempted client activation override. Five returned HTTP200 with safe
needs_expert/null legal values; the override returned HTTP400. The real primary
project ID, candidate version and7 evidence references survive the execution path.

Small B2 change: optional **server-only** `inactive_rules` constructor parameter
adds candidates to its existing `_rules` collection. It requires unverified state,
null threshold and no reviewer/approval metadata, refuses duplicate scopes and
synthetic-site masquerading, and copies caller data. Client request schema remains
unchanged and cannot register/activate rules. Existing defaults and active-real-rule
count0 remain. No new legal registry, activation system, ledger or financial engine.

This is opt-in backend configuration with the reviewed local packet, not a deployed
production endpoint or new B1 catalog import. Existing Gocheok B1 recorded source
actually executed and retained null legal area. MM7 authoritative project identity
joins through the explicit source packet; it does not pretend to be a B1 raw record.
X1 finance/scenario flow was not run by this experiment; existing root regression
covers its compatibility. No PF scope expansion.

Source hash/plan/version changes are tested through B2.accept and return stale/null;
cross-lot input is unsupported. Input area/state/unit conflicts cannot yield a legal
pass. The output schema is the unchanged B2 schema and was validated. The historical
request before the notice flags evidence-date mismatch rather than applying a later
edition. Candidate RuleDefinition has unknown effective_from (empty required string),
reviewer null, threshold null; notice publication is not silently made legal effect.

## 5. Rule activation report

**No RuleVersion activated.** `r8b-mm7-source-candidate-v1` is an unverified source
candidate only. No ActivationRecord was created. RG1/RG3 require authoritative
same-site applicability, independent real-case expectations, safe backend scope and
approved limited use. B1/B2 alone already fail: no legal area and counted numerator.

The current repository has no production real-rule activation operation; B2's
existing real candidates are always inactive and RG3 ActivationRecord remains a
documented operational contract. This implementation enables inactive consumption,
not that missing approval mechanism. Because evidence prerequisites fail, it did not
build an otherwise unused activation subsystem or bypass the existing guard.
The user's conditional activation instruction cannot establish absent legal facts.
This is a precise remaining integration step after evidence, not a permanent legal
professional-signature requirement. Actual expert appointment is not a blanket gate.

Rollback remains OFF. Any future source/version/area/exception change invalidates
the affected scope and requires fresh source review, independent validation and a
new authorized RG3 scoped approval; no old approval auto-reactivation.

## 6. Remaining evidence gaps and completion

Exact MM7 Lot1 requests, not a nationwide acquisition program:

- **B1/B2:** same-edition legal-site schedule with statutory exclusions, per-building
  counted footprint and FAR-counted GFA totals, and correspondence to Lot1. Equal
  lot/zoning area and published19.62% are insufficient. An authoritative document
  route can resolve scope; complete national GIS is unnecessary.
- **B3:** only BCR/FAR-relevant omitted decision/approval conditions and drawings.
  PDFp20 expressly omits the decision book and gives Jungnang's inspection route;
  availability/confidentiality of those records was not independently decided.
- **B4/B5:** bounded amendment/approval-file chronology and the relevant application,
  review, approval/change dates through the chosen assessment date; do not demand
  unrelated project records or infer that later changes do not exist.
- **B6/B7:** determine relevant exceptions/incentives/transitions from those facts
  and specific implicated editions. Do not request every historic law indiscriminately.
- **Integration/approval:** after legal oracle evidence exists, use an RG3-compatible
  server approval/withdrawal operation with exact version/site/jurisdiction/time/channel
  and audit evidence; confirm consumer behavior for that approved scope. This operation
  is absent today. No new task page or unsolicited agency message was created.

Tests:42 R8-B (original29+real-site13),38 R2,138 root+8 subtests passed locally;
compile passed. The6 new source calls all succeeded. These checks do not pass legal
activation. Dedicated CI runs focused HTTP integration and existing regression;
GitHub check status is recorded on PR29 after push.

Reproduce from committed fixtures without credentials:

```powershell
$env:PYTHONPATH=(Get-Location).Path
python experiments/r8-legal-api/run_real_site.py
python -m unittest discover -s experiments/r8-legal-api/tests -v
python -m pytest tests -q -p no:cacheprovider
```

`prepare_real_site.py` regenerates source packet/excerpts from the specified retained
originals/captures (pypdf required for that optional reinspection, not routine CI).
The public fixture allows deterministic regression without original restricted/raw
files. No repeated attempt to acquire unresolved municipal records was made.
**Stopping decision:** strongest supported partial integration demonstrated; Rule OFF,
Done=false. Resume only when the exact missing project evidence or backend approval
capability is supplied/authorized, not by relabeling successful API/CI as completion.
