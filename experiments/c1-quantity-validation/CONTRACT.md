# C1 candidate contract v1

This proposal implements the current Composition direction, without adopting
historical research as approved product schema. DEV1/X1/DEV2 adoption remains open.
Scope is the residential general-sale notice subset and explicit disjoint area
partition supplied by the caller. Other residential area is a manual aggregate,
not an inferred member/rental entitlement calculation.

## Data dictionary

All area quantities are m², input decimal strings (up to 24 significant digits,
8 fractional places; S01's 4 places are retained), output Decimal values. Float,
bool, nonfinite and negative inputs fail. Unit counts/versions/prices/opening
cash are JSON integers, counts/prices/opening cash ≥0, versions ≥1. Site area
must be positive if known. Arithmetic uses a local precision of 80 digits; area
aggregation has no intermediate rounding. Ratios can repeat and are rounded
only by the display consumer. Money uses integer won, half-up rounding once.

| Field | Definition / computation / unknown behavior |
| --- | --- |
| site_id / plan_id / version | Internal identity, positive optimistic revision; not PNU |
| source_version / reference_date | One source/design snapshot and valid ISO calendar date; row overrides must match |
| evidence_ids / evidence_status | Source or assumption references and observed/derived/assumed/unknown; carried to outputs, not confidence grades |
| scope / area_unit | Only general_sale_notice / m2 accepted in this proposal |
| products | null = unknown composition; [] = explicitly no general-sale products |
| type_id / permit_type_id | Distinct original notice and permit names; duplicate notice names rejected |
| units / allocation | Per-type integer count; supported allocation is general_sale; null counts propagate unknown |
| private_m2 / common_m2 | Per-unit private and residential common area; no invented efficiency ratio |
| supply_m2 | Separately supplied notice column; validate private+common=supply when all three known |
| other_common_m2 / contract_m2 | Other common area and notice contract column; supply+other=contract; not GFA additions |
| values[product area] | Sum of units × corresponding per-unit source column; incomplete operands → null |
| total_units / allocations | Optional whole-project total and exclusive general_sale/member_including_reserved/rental categories; when complete enforce total=sum; reserved 6 already inside member 259 |
| legal_site_area_m2 | Supplied building-site denominator; never substituted with zone area |
| building_footprint_m2 | Supplied footprint; must not exceed known site; BCR=footprint/site×100 |
| other_residential_far_m2 | Disjoint remaining residential FAR-counted area, explicitly excluding notice supply subtotal |
| commercial_far_m2 | Disjoint commercial FAR-counted area; synthetic mock also explicitly selects this as commercial sale area |
| above_grade_excluded_m2 | Disjoint above-ground area assumed/documented excluded under the declared partition |
| below_grade_gfa_m2 | Basement GFA, a separate disjoint component; not parking spaces or automatic sale area |
| area_partition | unknown / synthetic_assumed / documented_partition. Last value is a caller's source declaration, not an R2 approval; synthetic_assumed requires assumed status |
| far_counted_gfa_m2 | Only for declared complete partition: notice supply+other residential+commercial. Unknown partition → null; never reverse-engineer from GFA or published FAR |
| total_gfa_m2 | For complete partition: FAR-counted+above excluded+basement. Missing dependencies → null |
| observed_total_gfa_m2 | Separate supplied observation; may retain total GFA when partition unknown; if both derived and observed totals known, enforce exact equality |
| mathematical_far_percent | FAR-counted/site×100; arithmetic ratio only, no legal conclusion |
| construction_basis | null / total_gfa_m2 / explicit. A caller must select a contract/assumption basis; no default |
| construction_basis_area_m2 | Chosen GFA or explicitly supplied construction area, not inferred from contract/supply area |
| QuantityOutputs metadata | site/plan/version, source/date, model version, evidence, deterministic SHA-256 input snapshot hash, issues; legal_status always needs_expert |

Missing primitive keys are treated as null for optional numeric fields. Null is
never silently converted into zero. Known notice supply may still aggregate
when a private-area component is missing; its uncheckable identity is not a
claim of verification. Unknown derived values have an issues[field] reason.
Unsupported field names/units/categories, mixed row dates/versions, invalid
values, duplicate products and conservation failures raise ContractError.
Source metadata is tracked at snapshot level; field-level evidence adoption
and trusted R2 legal review must be supplied by the product integration.

## Mock Finance contract

FinancialScenario binds site_id, plan_id and plan_version, scenario_id/version,
KRW, price_rows (unique row_id, known type_id, integer units and price_krw),
commercial_price_krw_m2, construction_rate_krw_m2, periods,
receipt_weights/payment_weights and opening_cash_krw. Sum price-row units must
match each product count; no duplicate multiplying by area and units. Missing
price inputs leave the related revenue unknown, not zero. The S01 price rows
are potential notice-price supply amounts, not realized or whole-project revenue.

Gross sales = Σ(price-row units×price) + explicitly selected commercial area×rate.
Direct cost = selected construction basis×rate. These are two components only,
not full project income/cost/profit. No taxes, land/rights, member contributions,
debt, interest, fees, repayment, investor CF or waterfall are implemented.

Optional monthly schedule: unique increasing YYYY-MM periods, exact nonnegative
weights summing to 1 for each stream, explicit opening cash. Cumulative rounded
allocations conserve total integer won and avoid negative rounding residue.
Closing=opening+receipt−payment, carried across periods. Negative closing cash
is retained as an unfunded component-only deficit, not automatically financed.
Unknown schedule/opening/basis leaves cash_flow=null+reason. This is a synthetic
consumer contract test, not DEV1 or the real S01 contract/deposit calendar.

## Changes / revision state

| Edit | Must change | Must remain independent |
| --- | --- | --- |
| Unit/type/area mix | Source area subtotals, selected FAR/GFA, relevant revenue and selected cost | Basement, other allocations; no automatic entitlement offset |
| Basement | GFA and cost when selected basis includes it | FAR, units and sale revenue |
| Site/footprint | BCR; site changes FAR denominator | GFA and sales |
| Commercial area | FAR/GFA, explicit commercial revenue and selected cost | Residential product counts |
| Price/receipt weights | Revenue/receipts and closing cash | Physical quantities |
| Cost rate/payment weights | Costs/payments and closing cash | Physical quantities and revenue |

PlanSession copies inputs/outputs. edit(expected_version, changes) validates
before atomic in-memory publication, increments version and invalidates result
and pending response. Identity/version cannot be manually edited. A mismatch
raises VersionConflict. undo(expected_version) restores the previous input
snapshot at a new monotonically increasing revision; old runs cannot be reused.
No history raises ContractError. begin(scenario) marks output stale and returns
a request snapshot/sequence. Only the latest request hash, quantity snapshot,
scenario hash and identity/version bindings can be accepted. Old, duplicate,
cross-plan and mismatched responses are discarded. execute/accept provide
deterministic asynchronous delivery simulation; no actual HTTP/UI/DB tested.

## Unsupported / follow-up

Actual app persistence and concurrent database writes, UI edit/undo/error/stale
presentation, DEV1 shared types and production revenue/cost/monthly PF integration,
field-level source/period compatibility, real permission caps/exemptions, whole
project member/rental/reserved rights, retail definition, parking capacity,
duration inference, multiple plots/land-use rules, actual Gocheok contracts and
latest approval reconciliation remain outside this experiment. No completion
of another task or approval of a product specification is implied.
