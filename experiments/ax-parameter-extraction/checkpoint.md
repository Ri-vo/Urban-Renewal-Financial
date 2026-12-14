# AX Parameter Extraction Optimization Checkpoint

- **Baseline**: `origin/main` (`675d405d`)
- **Model**: `gemini-3.5-flash-lite` (Vertex AI `global`, ADC, `thinkingLevel=MINIMAL`)
- **Dev Set**: 36 cases (32 supported routable + 4 negative boundaries across all 12 executors + clarification)
- **Holdout Set**: 18 independent unseen cases (16 supported routable + 2 negative boundaries; never used for tuning)

## 1. Dev Set Results (36 cases)

| Variant | Overall Pass | Exact Param (Supp) | Explicit Cond | Context/Ref | Val Pass (Supp) | Incorrect Exec | Silent Omission | Avg / P95 Latency | Avg Tokens | Avg Calls | Decision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `baseline_clean` | 19/36 (52.8%) | 17/32 (53.1%) | 7/20 (35.0%) | 7/9 (77.8%) | 22/32 (68.8%) | 5/36 (13.9%) | 1/24 (4.2%) | 2104 / 2380 ms | 2187.6 | 0.97 | Baseline |
| `exp_b_context` (B) | 21/36 (58.3%) | 18/32 (56.2%) | 8/20 (40.0%) | 7/9 (77.8%) | 23/32 (71.9%) | 5/36 (13.9%) | 1/24 (4.2%) | 2198 / 3241 ms | 2012.5 | 0.97 | **RETAIN** (+5.5pp, -175.1 tok) |
| `exp_d_prompt` (D) | 23/36 (63.9%) | 20/32 (62.5%) | 8/20 (40.0%) | 8/9 (88.9%) | 25/32 (78.1%) | 5/36 (13.9%) | 2/24 (8.3%) | 2122 / 3136 ms | 2161.7 | 0.97 | **RETAIN** (+11.1pp, refined) |
| `exp_a_grounding` (A) | 19/36 (52.8%) | 16/32 (50.0%) | 6/20 (30.0%) | 7/9 (77.8%) | 23/32 (71.9%) | 7/36 (19.4%) | 1/24 (4.2%) | 2145 / 3676 ms | 2248.1 | 0.97 | **REVERT** payload dup; keep 4-line validator fix |
| `exp_c_feedback` (C) | 21/36 (58.3%) | 18/32 (56.2%) | 7/20 (35.0%) | 8/9 (88.9%) | 23/32 (71.9%) | 5/36 (13.9%) | 1/24 (4.2%) | 2486 / 5012 ms | 2618.9 | 1.14 | **DEFER → COMBINE** after B+D+E |
| `exp_bde` (B+D+E) | 34/36 (94.4%) | 30/32 (93.8%) | 18/20 (90.0%) | 9/9 (100.0%) | 31/32 (96.9%) | 1/36 (2.8%) | 0/24 (0.0%) | 2153 / 2574 ms | 2004.9 | 0.97 | **RETAIN** (+41.6pp, -182.7 tok) |
| `exp_bdec` (Final) | **36/36 (100.0%)** | **32/32 (100.0%)** | **20/20 (100.0%)** | **9/9 (100.0%)** | **32/32 (100.0%)** | **0/36 (0.0%)** | **0/24 (0.0%)** | 2194 / 2683 ms | **2009.1** | **0.97** | **SELECTED** (+47.2pp, -178.5 tok) |

## 2. Independent Holdout Set Results (18 unseen cases)

| Variant | Overall Pass | Exact Param (Supp) | Explicit Cond | Context/Ref | Val Pass (Supp) | Incorrect Exec | Silent Omission | Avg / P95 Latency | Avg Tokens | Avg Calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` (`origin/main`) | 10/18 (55.6%) | 8/16 (50.0%) | 2/10 (20.0%) | 5/6 (83.3%) | 10/16 (62.5%) | 2/18 (11.1%) [b=0] | 1/12 (8.3%) | 2296 / 2984 ms | 2374.1 | 1.00 |
| `exp_bdec` (Final) | **14/18 (77.8%)** | **12/16 (75.0%)** | **7/10 (70.0%)** | 4/6 (66.7%) | **15/16 (93.8%)** | 3/18 (16.7%) [b=0] | **0/12 (0.0%)** | 2369 / 3585 ms | **2028.8** | **1.00** |
| **Delta** | **+22.2pp** | **+25.0pp** | **+50.0pp** | -16.6pp | **+31.3pp** | +5.6pp | **-8.3pp** | +73 ms | **-345.3 (-14.5%)** | 0.00 |

## 3. Confirmed Root Causes & Selected Changes
1. **Selective Context Binding (B)**: `_extraction_context()` filters `route_context()` per executor/scope (`diagnose(None)` gets no unrelated context, `diagnose(alternative)` gets only `economic_alternatives`/`alternative_failure` with lightweight `diagnose_alternative` schema, `review_previous_report` gets `sections`+`retained_evidence`, `comparables_cohort` gets `retained_benchmark_samples`). Eliminated `fixed: ['sale_price']` hallucination and reduced tokens by 8–14.5%.
2. **Default-Policy Preservation Bug Fix (`_strip_empty`)**: Preserved `{}` inside `economic_search.variables` so default-policy search variables (`construction_rate_krw_m2: {}`) are no longer silently deleted.
3. **Nullable-Required Extraction Schemas + Enum Constraints (E)**: Added nullable `required` slots in `_EXECUTOR_SCHEMAS` (`preliminary`, `exception_alternative`, `comparables_cohort`, `adjust`, `review_previous_report`, `diagnose`, `diagnose_alternative`) and enum constraints on `cohort_filters.project_type` / `contract_regime`. Prevented Flash-Lite `MINIMAL` thinking from prematurely closing JSON objects and omitting explicit fields.
4. **Prompt Optimization (D)**: Clarified `row_number` mutual exclusion with `section_ids`, `fixed_values` vs `fixed` non-duplication, `search_bounds` vs point prices, `economic_search.constraints` vs top-level `goal`, `exception_basis`, and `ALT_CLARIFICATION_PROMPT` 평당↔㎡당 unit equivalence.
5. **Two-Sided Schedule Range Validator Fix**: `_verify_conditions()` now verifies two-sided advance+delay `sale_shift_months` ranges (e.g. "3개월 앞당기거나 최대 3개월 지연하는 범위").
6. **Bounded Corrective Validation Feedback (C)**: `route_task()` allows at most 1 corrective extraction call on recoverable `_ExtractionValidationError` or `ax_invalid_model_response`, never retrying `unsupported`, `blocked`, `ambiguous`, or `out_of_scope` dispositions.

## 4. Remaining Limitations (Observed on Unseen Holdout)
- `ho_diag_total_cost_fixed_price`: Model occasionally populates both `construction_total_krw` and `construction_rate_krw_m2` (safely blocked by `ax_conflicting_construction_cost_variables`, not executed).
- `ho_diag_sale_price_floor`: Model emitted `'8층'` instead of `'8'` for `floor`.
- `ho_e1_cohort_amended_bottom`: Model inferred `project_type: 'redevelopment'` from excluded sample name `'성남산성구역 재개발'`.
- `ho_review_sections_risk_fin`: Model added adjacent section `'economics'` alongside requested `['financing', 'risk']`.

## 5. C1–C4 post-experiment review corrections

The tables above are historical measurements of the original experiment at `712fc010`, not a rerun of the corrected code. The evaluator fixes classification and assesses routing/validation; it does not execute the downstream Executors.

- “Explicit Cond” is whole-case pass rate among supported cases with explicit conditions, not independently measured field-level condition preservation.
- “Context/Ref” is whole-case pass rate among reference-bearing cases, not independently measured reference-field accuracy.
- “Incorrect Exec” is incorrect routing acceptance (wrong parameters or non-routable cases accepted as routable), not observed Executor execution. Existing JSON metric keys remain for baseline comparisons; the printed labels are corrected.
- C1: bind each asymmetric schedule bound to its own advance/delay direction, rejecting ambiguous direction assignment.
- C2: exclude named sample text from project-type filter evidence, requiring independent explicit support for a natural-language project-type filter.
- C3: normalize an unambiguous numeric Korean floor suffix at natural-language route validation.
- Regression cases added; Gemini evaluation and pytest not rerun for these corrections. The previously inspected holdout remains historical and is no longer an untouched final evaluation set.
