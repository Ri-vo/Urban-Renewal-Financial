# V1 independent Alpha arithmetic and comparison controls

Task: https://app.notion.com/p/2defdcc06fc782e6b665013a620f935e

The implementation under test is X1/B2 candidate7fac6ad540e3e39443228e8d40eee093bdb5d599,
with DEV1 dev1-financial-1.0 / dev1-monthly-1.0 and R2 pinned main engine.
Only this new validation module and its new root discovery shim are added.
No calculator, legal rule, source fixture or shared CI is modified.

## Method and expected values

oracle.py imports only Fraction and defines a restricted three-month control from
the frozen synthetic fixture terms, independently of application code. It does
not call/copy a production allocation, quantity, finance or ratio function. This
is not a general replacement financial model. run.py alone imports the targets.

Input fixture SHA256 is frozen in run.py. Required definitions are read from:
[DEV1_CONTRACT.md](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/848cc961cd858229340f2a2530463b332f655b07/urban-renewal-data/notes/DEV1_CONTRACT.md).
Whole-won cumulative half-up allocation is normative. For construction870 at
50/25/25%, cumulative boundaries435/653/870 yield435/218/217, rather than two
217.5-won payments. Fractions retain exact intermediate arithmetic; comparison
tolerance is absolute0.000001 in each field's documented unit.

| Synthetic case | Revenue | Pre-finance cost | Finance cost | Profit | Closing cash | Maximum month-end deficit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base | 1350 | 780 | 8 | 562 | 192 | 0 |
| Sale price -10% | 1250 | 780 | 8 | 462 | 92 | 0 |
| Sale price +10% | 1450 | 780 | 8 | 662 | 292 | 0 |
| Construction rate +50% | 1350 | 1070 | 8 | 272 | -98 | 118 |
| Annual rate 12% to24% | 1350 | 780 | 13 | 557 | 187 | 0 |
| Base sale/commercial receipts deferred to month3 | 1350 | 780 | 8 | 562 | 192 | 271 |
| Explicit zero interest rate | 1350 | 780 | 3 | 567 | 197 | 0 |

All money in this invented control is KRW at deliberately tiny magnitudes.
The adverse case has positive modeled profit and negative cash: profit and
funding sufficiency must remain separate. Base monthly cash is27/169/192; base
interest0/3/2 and fees3; member economic revenue200 versus collections120 explains
the80 difference. Neither draws/repayments nor equity distributions enter profit.

The current report contains470 arithmetic/contract comparisons across ten cases, quantity definitions, monthly ledger,
missing-cost blocking, synthetic ratio normal/boundary/excess/zero/null, and two
Gocheok inactive-rule safety cases. The excess control is compared by independent
cross multiplication; the real cases only check safe needs_expert/null behavior.
The report preserves legal_ground_truth_count=0 and legal_false_pass_rate=null.
Synthetic false passes0/1 are not a measured real legal false-pass rate.

Additional contracts cover exact300 debt capacity versus rejected299, repayment
above principal, draw before availability, nonconserving weights and unknown rate.
Delayed receipts keep revenue/profit/closing cash unchanged but monthly cash becomes
-83/-271/192. Double interest produces monthly interest0/6/4 instead of0/3/2.
The loan is caller-scheduled: delayed receipts do not silently trigger automatic
draws or invented extra interest. Financial rate/limit terms remain assumptions.

Seven regression tests check hand-calculated controls, actual module replay,
explicit zero sale/construction, a very large sale price and malformed inputs.
The zero-sale case has profit-438 and monthly cash-73/-231/-808 (deficit808),
while zero construction gives profit1142/cash772. Price1e12 gives
profit99999999999562/cash99999999999192 without float arithmetic.
Negative/Boolean prices, negative construction and reversed periods are rejected.
Injected incorrect closing cash (+1) is detected in all ten cases plus exact-limit.

comparison_audit.py derives all baseline/alternative/delta expected values from
the independent Fraction ledger, not from the production comparison. It checks
seven summary fields and nine monthly fields across ten cases, source/input
immutability and stale/error/cross-Site/partial-profit suppression:1083/1083.
Injecting +1 in reported profit delta is detected in all ten financial comparisons.
Whole-KRW comparisons require actual integers, not numeric aliases. These remain
restricted controls, not a general risk model or a financial forecast.
The [archived results.json](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/services/v1_validation/results.json) includes hashes of the DEV1/comparison/R2 sources tested at that time;
candidate_origin is lineage only, not an assertion that the old head was tested.

```
python -m services.v1_validation.run --output tmp/v1-validation-results.json
python -m services.v1_validation.comparison_audit --output services/v1_validation/comparison_results.json
python -m unittest services.v1_validation.test_validation -v
python -m unittest services.v1_validation.test_comparison_audit -v
python -m unittest discover -s tests -q
```

## Legal evidence and ownership boundary

Current RG1: https://app.notion.com/p/40ffdcc06fc781ae89a2fb2b7553e780
Source of truth R03: https://app.notion.com/p/14efdcc06fc78347a04f013cbab08a79
R2 is administratively closed and merged, not a legal approval. RG1 says the
final Rule approval authority is unassigned until user/designated reviewer action.
This verification does not appoint anyone or activate any actual rule.

Existing R03 observations identify the missing current change record:
2026-08-28, Guro urban development department, document8442. Official locator:
https://www.open.go.kr/othicInfo/infoList/infoListDetl.do?nstSeCd=B&prdnDt=20260828174107&prdnNstRgstNo=DCT9EC644C4B98B238922055DEFB2741E4C
On2026-11-05 the web retrieval tool could not access that page; focused official
search did not retrieve a usable body. This is an access attempt, not independent
confirmation of its current disclosure status or an exhaustive absence search.
No information request, institution message, paid advice or account submission
was sent. No law interpretation is inferred from a third-party listing.

The exact missing inputs remain: current change body/comparison table/approved
areas; legal site and FAR inclusion/exclusion schedule; mixed-zone application
scope and exceptions/transitional conditions; explicit Rule approval responsibility;
independent real-case expected values. Historical30/270 limits or statistical
district areas cannot fill these gaps. The existing inactive Rule/HOLD is retained.

## Completion boundary

Current P5/P6 Alpha scope is independently reproducible arithmetic, A/B deltas,
invalid/missing inputs and inactive-legal-rule safety. Acceptance of this bounded
scope is separate from real-project external financial benchmarks, separate human
review, current legal ground truth or bank/permit approval. These limitations
remain explicit; actual legal false-pass rate is null, not0. Real-source financial
semantics belong to R5 and legal applicability/approval to RG1. This report does
not close X1/B2/DEV2 or I1/I2, activate rules, merge or deploy anything.
