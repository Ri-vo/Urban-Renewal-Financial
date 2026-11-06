# R9 · Financial Generalization Research · bounded closure

Target: https://app.notion.com/p/410fdcc06fc7816cb711e8ed0adcca7d

User requested **R8 financial research** at that URL; the current canonical page
is **R9**. The separate R8 GIS/PNU task is untouched. R9 due **November14** and
**November17 Alpha Must scope** are unchanged. No product-owner decision is
required to close this bounded research. Product adoption/expanded functionality
would be a subsequent decision.

**Conclusion: the existing model reproduces both new synthetic account cases
exactly within its declared ledger contract; generalization to participant rights,
loan approval or actual project accuracy remains unsupported/unmeasured.**
Three semantic safety gaps were observed, not patched or concealed. The code PR
contains research evidence/tests only and must remain open/unmerged per request.

## Frozen scope and inspected contracts

[CONTRACT.md](CONTRACT.md) was written before case execution: two different
invented Site IDs, project labels and four/six-month financing structures.
Baseline main `9ee53654d43d1c04e8edf98b5080d810b0023ca0`;
DEV1 `dev1-financial-1.0 / dev1-monthly-1.0`, C1 `c1-proposal-1`.
[target_lock.json](target_lock.json) pins inspected code/schema/contract and
existing R5/V1 dependencies using canonical-LF SHA256. No engine/schema changes.

- DEV1: `urban-renewal-data/scripts/dev1_model.py`, `notes/DEV1_CONTRACT.md`,
  `contracts/dev1-v1.schema.json`: strict shapes/evidence, single facility,
  caller-scheduled flows, opening-balance interest or explicit interest schedule.
- R5: `experiments/r5-input-validation/README.md` and source lock: price vs
  collection, scope/unit/date/VAT/provenance, assumed versus unknown, partial
  result, scenario-only use. No new Gocheok/R5 measurement claimed.
- V1: `services/v1_validation/oracle.py`, `run.py`, `comparison_audit.py` and
  tests reused unchanged. Their existing synthetic cases are not counted as our
  two new projects; no second general engine or copy of V1 was created.

## Original academic evidence

[evidence_matrix.json](evidence_matrix.json) is the structured extraction:
sample/date/equations/units/assumptions/limitations/underlying-data availability,
review depth and exact PDF/printed page locators. [source_manifest.json](source_manifest.json)
contains URLs, UTC retrieval times, raw-byte hashes, format and HTTP outcomes.
All four public original PDFs were obtained on November6; full originals and
rendered pages remain in ignored `local/`, not redistributed with this PR.

| Original / direct review depth | Sample, method and units | Applicability boundary |
| --- | --- | --- |
| [Choi/Jin2025](https://www.ejrea.org/archive/view_article?pid=jrea-11-1-153), 26-page PDF and HTML; methods/Table2/Table10/option parameters and selected results | One Gwangju Imdong2 redevelopment site, management disposition2017/occupancy2020; A historical private plan and hypothetical B/C. Proportional ratio `(TR-TC)/TB*100`, Table10 **million KRW**; perpetual investment-timing option uses per-unit asset/cost and annual yield/rate/volatility | Three policy plans are not three sites. Appraisals and supply/public-contribution assumptions differ from receipts, debt service and participant cash. Complete original sourcebooks/monthly signed PF not obtained; availability unknown. |
| [KDI report19189](https://www.kdi.re.kr/research/reportView?pub_no=19189), 291-page original; selected Chapter2 sample/statistics/definitions/equation/regression table | Rating-agency assessments2013–2025.01, **raw799**. Text says trimmed/complete573, Table2-16 cells574 and note709: unresolved internal denominator discrepancy. **Table2-17 regression n384/384/383/383**, not799. Equity share and Exit sale rate are percent; project size **100m KRW**, log size in regression; controls for year/region/use, builder, prepayment, ROI, land share | Pre-loan/preconstruction planned budgets, not final outcomes. Individual agency data nonpublic; not acquired. Author lacks detailed monthly cost funding and senior debt terms for independently reconstructing Exit sale rates. Chapters3/4 not reproduced. |
| [KDI FOCUS18876](https://www.kdi.re.kr/research/reportView?pub_no=18876), 12-page original; pp2–6 and figure notes | Approximately800 PF projects; controlled equity/risk/cost association and policy interpretation; percent versus percentage-point changes distinguished | Figure cites Hwang et al2025: overlapping evidence family with report, not independent replication. No individual monthly cash/loan dataset. Policy capital ratio and reported coefficients are not production defaults. |
| [Kim2017](https://www.reacademy.org/rboard/data/krea2_new/69_14.pdf), 14-page original; sample/method/income-cost definitions/Table3 | 35 management-disposition-approved projects2010–12: reconstruction17/redevelopment18; association meeting books. Development gain = after-project appraised asset value minus expenditure; association/public benefits separately defined. **Table3 thousand KRW**, not won or million KRW | Public project-level aggregate table is available; full sourcebooks/monthly final PF records not obtained. Historical appraisals/group comparisons are not DEV1 realized-cash ground truth or2026 cost defaults. Ordinary request obtained200 despite web-reader403; no access-control bypass. |

Visual review: `pdftoppm` rendered Choi PDF p9/printed161 (ratio formula), KDI
report p167/printed152 (Table2-17 sample/model), FOCUS p3 (figure/controls), Kim
p9/printed198 (Table3 units/beneficiary definitions). Text extraction also inspected
the other locators recorded in the matrix; this does not claim all291 pages were
read or that any unpublished regression/data were independently replicated.

Choi's option equations were directly extracted: `V*=eta/(eta-1)*I` and
`L(V)=(V*-I)*(V/V*)^eta` below the threshold, otherwise `V-I`;
eta depends on `rf,y,sigma`. Paper inputs6%/4.32%/8.7% are historical proxies,
not our scenario rates or a new DEV1 module. The ratio's TC includes finance:
feeding it into DEV1 costs and separately adding interest would double-count.
KDI's `y_i=alpha+beta*x_i+Z_i+epsilon_i` is a cross-sectional regression,
not DEV1's deterministic monthly calculation. Equity/cost alone cannot identify
senior debt because sale prepayments may fund costs. No coefficient transferred.

**Evidence Matrix refinements:** original-PDF access and Kim visual-review gaps
in the preliminary Notion record are resolved. KDI799/573/table-specific support
and internal discrepancies are now explicit. Dataset inaccessibility remains;
paper-level access success does not mean original-data or empirical model validation.

## Coverage and gaps against actual code/schema

[coverage_gap.csv](coverage_gap.csv) maps **18 axes** to literal schema paths,
implementation behavior, literature IDs, status and verification/handoff.
`conditional` = supported arithmetic under explicit assumptions; `partial` =
some account representation but incomplete semantics; `unsupported` = no typed
calculation/guard; `not_tested` = no new support in these cases.

- Revenues: general-sale quantity×price and explicit commercial basis are C1
  inputs; member/rental/other have separate economic and cash totals. Member
  rights/proportional ratio, refundable deposits and statutory supply allocation
  are not modeled. Both new commercial streams are explicitly0; existing V1
  commercial controls are reused, not relabeled new coverage.
- Costs: explicit construction basis×rate plus named extra costs. Tax, VAT,
  compensation, public-contribution valuation and disjointness require caller
  definitions. Published total-cost figures must not duplicate finance charges.
- Equity/debt: aggregate equity cash and one borrowing account, no land-in-kind,
  preferred/common equity ownership or senior/junior/bridge/tranche structures.
  Model checks limit/window/non-revolving capacity/over-repayment; it does not
  forecast lender approval, enforce covenants or automatically refinance.
- Interest/repayment: monthly opening-principal simple interest or supplied
  interest. In explicit mode, changing rate metadata alone does not change the
  supplied interest. Month-end debt/maturity/deficits are warnings/results,
  not debt-service approval or intramonth-liquidity certification.

## Two new independent synthetic cases

All money inputs are invented integer **KRW**; below tables use **million KRW**.
Project type labels define the case narratives; DEV1 has no type-aware legal or
rights rules. No published financing ratio is used as a recommended/observed value.

| Assumption | S1 private redevelopment | S2 reconstruction with contribution assumption |
| --- | --- | --- |
| New Site/horizon | R9-S1 /2026-11–2027-02,4months | R9-S2 /2027-02–07,6months |
| General sale / construction | 8units×100m=800m; explicit totalGFA1000m²×500,000won=500m | 6units×150m=900m; totalGFA1200m²×600,000won=720m |
| Other revenue | Member economic120m/cash80m; nonrefundable rent20m | Member economic/cash50m; rental0 |
| Disjoint costs beyond construction | Land100, relocation20, indirect30, tax10, contingency10 | Relocation30, indirect60, tax20, contingency30, contribution80 in other; existing-land/history excluded |
| Cash/financing | Openingcash5/debt0; equity100; draw200; repayment50/150; distribution50; fee2 | Openingcash0/debt100; equity350; draws100/50; repayments100/90; distribution0; fee3 |
| Interest / tenor |600bps annual, month-opening principal, four-month facility | Explicit interest1/1.7/2.2/2.3/1.2/0.9;900bps metadata; maturity month4, remaining loan not auto refinanced |
| Coverage | Caller-declared complete **modeled account**, not actual lifetime project | `partial`; no entire-project profit |

`build_cases.py` builds requests only. Inputs [S1.json](fixtures/S1.json),
[S2.json](fixtures/S2.json) are immutable fixtures pinned by tests and report hash.
Every period, receipt/payment share and zero is explicit; zeros are scenario
exclusions, never real unknown values. S2 indirect cash uses6/12/6/12/6/18m,
not rounded repeating1/6 weights. All units, timing, VAT scope, evidence status
and economic/cash differences are in the actual requests.

`oracle.py` imports only Fraction and has two fixed independent literal cash
schedules; it reads neither DEV1 input/output nor production functions. It is
not a generic allocation or finance engine. Expected JSON/monthly CSV, actual
full result, bindings and exact field differences are saved in `reports/`.

| Observed vs independently expected, million KRW | S1 | S2 |
| --- | ---: | ---: |
| Economic revenue |940 |950 |
| Costs before finance |670 |940 |
| Interest / fees |2.75 /2 |9.3 /3 |
| Scoped margin after finance |265.25 |-2.3 |
| Project-profit field |265.25 declared scenario |null |
| Month-end cash |85.5 /107 /208.5 /280.25 |291 /78.3 /66.1 /-12.2 /178.6 /307.7 |
| Ending principal / maximum cash deficit |0 /0 |60 /12.2 |
| Maturity warning |none |months4–6 |
| Exact field differences |0 |0 |

10/10 monthly cash conservation and10/10 debt conservation residuals are0.
S1 economic member value differs from receipts by40m; equity/draws/principal
never enter profit. S2 shows that ending cash307.7m does not eliminate an earlier
12.2m gap or60m unpaid principal. Neither scenario establishes causality of
equity on risk: their other terms deliberately differ.

## Verified fail-closed boundaries versus observed semantic gaps

[reports/failure_boundaries.json](reports/failure_boundaries.json) preserves
input mutations and observed rejection categories/errors or unsafe accepted cases.

**12 known validation boundaries:** unknown rate/fee → blocked with null
economics/periods; outdated dispatch → stale/null; wrong units, capacity,
availability, over-repayment and non-revolving reuse → contract error; added
tranche, rights-ratio, covenant and waterfall fields → strict-shape rejection.
Partial coverage hides project_profit; explicit known0 is not missing.

**3 semantic gaps:** (1) describing rental income as a refundable deposit in
free text still calculates, (2) including the same fee in other-cost and
finance-fees calculates a duplicate, (3) an extra1m distribution during S2's
funding gap still calculates, increasing deficit to13.2m. The model's declared
limitations require callers to prevent these cases; typed semantic guards do
not currently enforce them. We have **not implemented a research-only wrapper
and presented it as a product fix**. These outputs are negative evidence, not
approved scenarios, safe underwriting or a reason to silently widen DEV1 scope.

## Reproduction and validation

Python3.12, `jsonschema==4.23.0` and existing root requirements (requests is
imported by reused V1/X1 adapter tests; no live acquisition occurs):

```powershell
python -m pip install -r requirements.txt jsonschema==4.23.0
python -m unittest discover -s experiments/r9-financial-generalization/tests -v
python -m unittest services.v1_validation.test_validation services.v1_validation.test_comparison_audit -v
python experiments/r9-financial-generalization/validate.py
python experiments/r9-financial-generalization/negative_cases.py
python -m compileall -q experiments/r9-financial-generalization
git diff --exit-code -- experiments/r9-financial-generalization/reports
```

10 new research tests and7 unchanged V1 tests pass locally. Schema validates both
requests/results. Deliberately altering actual ending cash or monthly interest
by1won is detected in both cases. Reports reproduce exactly. Full existing CI
remains a separate code-regression gate, never real PF accuracy.

Execution repairs: initial harness guessed a nonexistent serializer helper;
replaced it with DEV1 CLI-equivalent JSON serialization. Schema required string
`base_evidence.source_ref` where runtime allowed assumed null; changed only
synthetic metadata, no monetary assumption/expected value. Windows CRLF checkout
initially violated existing R2/V1 raw-byte locks; restored the **same HEAD blobs**
for the two pinned upstream files and used LF. Git records no upstream edits.
New fixture locks use canonical-LF hashes. These were execution/serialization
repairs, not outcome tuning or fixes to DEV1.
The first dedicated CI run passed the new research tests but failed the reused
V1 comparison imports because its job omitted the existing `requests` dependency.
The workflow now installs root requirements; no test or production code was
changed to bypass that failure.

Explicit live literature reacquisition (excluded from CI):

```powershell
python -m pip install -r experiments/r9-financial-generalization/requirements-live.txt
python experiments/r9-financial-generalization/acquire_sources.py
python experiments/r9-financial-generalization/acquire_sources.py --attachments
python experiments/r9-financial-generalization/inspect_papers.py
```

Download KDI PDFs through published buttons; no private dataset or paywall
bypass. Check SHA and page locators before reusing an extract if source changes.
Raw originals stay local pending reuse/redistribution review; copyright or
open-access status is not a license to republish private project datasets.

## DEV1 / V1 handoff and closure criteria

| Proposal / downstream owner | Concrete change to consider separately | Acceptance evidence |
| --- | --- | --- |
| DEV1+X1: typed receipts/liabilities | Distinguish refundable rental/deposit principal from earned income; repayment liability and scope provenance | Reject misclassified deposit or represent liability explicitly; profit unchanged by deposit principal |
| DEV1+V1: cost scope/dedup | Version account/evidence IDs; identify finance-inclusive totals before separately adding fees/interest | Negative fixture duplicate2m rejected or explicitly reconciled; preserve economic/cash distinction |
| DEV1+V1: funding/distribution restrictions | Explicit warning/guard policy for distributions under negative cash/unpaid maturity; no silent legal covenant inference | S2 extra1m distribution must be rejected or flagged by an approved versioned policy; no automatic refinance |
| DEV1+V1: type/rights/beneficiary scope | Keep prior assets/proportional ratio, in-kind equity, contribution/public benefit separate from project ledger | Separate rights inputs and independent units/accounting controls before any new entitlement output |
| V1: retained controls | Adopt both immutable requests/expected CSVs, 1won perturbations,12 boundary/3 gap records | Existing V1 remains unchanged; this packet is review-ready, recipient adoption not claimed |

**Criterion-by-criterion closure:** four original works inspected at stated
depth with variables/units/formulas/data limitations;18-axis source-to-code gap
matrix; two distinct independent reproducible cases and exact differences;
known fail-closed paths plus three explicit semantic gaps; scenario_only/partial/
unknown/not_measured preserved; concrete DEV1/V1 proposals and evidence handed off.
Bounded research **complete**. These gaps are existing unsupported semantics;
this PR neither activates them nor claims they were fixed.

Actual-project ground truth **n=0**, empirical error/approval accuracy
**not_measured**, missing rights/confirmed financing **unknown**. Published
tables and regressions do not change these denominators. No product integration,
real-world PF accuracy or inaccessible original-data acquisition is imposed as
a new prerequisite. No product spec, default or November17 critical path changed.
If future work adds entitlement/guarantee/covenant rules or changes visible
product claims, the relevant product owner must approve that scope separately;
no such decision is requested for this closure.
