# Legal source envelope and existing-contract mapping

This is a research evidence envelope, not a replacement production schema.
R8/RG3 LegalRuleVersion/Evidence Ledger are semantic requirements. Inspected main
has R2 `Evidence` and `RuleDefinition`; it has no class named LegalRuleVersion.

| Retrieved field | Envelope / existing mapping | Boundary |
| --- | --- | --- |
| provider, API, request target/ID/MST/efYd | provider/api/source_reference/version_request | secrets removed; effective date and master serial both pinned |
| 법령ID / 자치법규ID / 행정규칙ID | document_id | document family is distinct from version serial |
| 법령명_한글 / 자치법규명 / 행정규칙명 | title | original provider text preserved |
| 지자체기관명 | jurisdiction, requested_jurisdiction | exact mismatch blocks; no inferred region |
| 공포일자 / 발령일자 | promulgation_date | never substitutes for effective_date |
| 시행일자 / 조문시행일자 | effective_date / per-provision effective_date | unresolved closing date and transitional effect remain blocked |
| 공포번호 / 발령번호 | amendment_id | version request remains separately immutable |
| 조문키/조문번호/가지번호/항/호/목 | source_key/reference/branch/text_xml | full selected subtree preserves hierarchy; headings distinguished from articles |
| 부칙 / 별표 / 별표단위 | supplements_xml/tables_xml, node counts | no claim that linked tables downloaded or exceptions exhausted |
| response bytes and timestamp | raw_sha256/retrieved_at | separate sanitized/excerpt hash prevents false raw-byte replay claims |
| verified source + locator + reference date | unchanged R2 Evidence | observed; site_id=research:unassigned, plan_version=unassigned |
| quantitative span/value/unit | manual check result + candidate extraction | observed text alone never creates a threshold/active rule |

Separate source kinds: general_statutory_limit; municipal_ordinance_limit;
project_official_decision; exception_incentive_transition; user_assumption.
Only first two were independently checked in the six-span sample. A hypothetical
1000m² denominator is explicitly a user assumption; no statutory legal-site-area
claim. Others stay absent/unknown rather than filled with general maxima.

State boundaries: successful response → retrieved source; schema and exact authority
→ source_normalized; manual source+independent arithmetic → document verification.
Each stage retains current_legal_threshold=null and activation_enabled=false.
Jurisdiction/identity/date/hash mismatch → blocked, never reviewed or active.
Unknown supplements, inconsistent same-scope observations and incomplete project
prerequisites remain blocked/needs_expert. No function can issue legal pass or
promote a RuleDefinition. temporal() deliberately cannot conclude applicability
without complete intervals/project/exception review. This does not prohibit later
bounded verified rules; RG1/RG3's separate activation contract remains authoritative.

Fallback is query/target/operation and comparison-hash bound. Matching list fields
do not verify provision equality (B has no provision operation in this service).
No current consolidated text is used to infer a historical version. No automatic
statutory/municipal/project precedence resolution is implemented.
