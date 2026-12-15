# Review UI API contract

## Ownership and sources of truth

- **Review UI** owns requests, state, and presentation. Start with the [React entry](../../frontend/src/main.tsx), [API client](../../frontend/src/api.ts), [state selectors and restoration](../../frontend/src/state.ts), and [startup instructions](README.md).
- **Providers** own routes and wire behavior. Read [Review UI server](server.py) and [source selection](selection.py) for inspection and Site binding, then [X1 API](../x1_consumer/api.py) and [session store](../x1_consumer/sessions.py) for session and comparison behavior. X1 delegates screening and calculations to the existing services. The UI displays their results.
- **Schemas** define payloads inside the HTTP responses. [B1](../data_adapter/schema.json) covers the inspected source, [X1](../x1_consumer/schema.json) covers the session view and references B1/B2, [B2](../screening_adapter/schema.json) covers screening, and the [comparison schema](../x1_consumer/comparison.schema.json) covers comparisons. The [DEV1 exchange schema](../../urban-renewal-data/contracts/dev1-v1.schema.json) covers the engine boundary. The X1 schema only partially constrains nested requests, results, Claim, and Finance Safety. Use code and tests for route wrappers and cross-payload bindings.
- **Fixtures and checks** live in [source fixtures](../../tests/fixtures/b1/), [DEV1 fixtures](../../urban-renewal-data/fixtures/dev1/), [HTTP tests](../../tests/test_review_ui.py), [state tests](../../frontend/tests/state.integration.ts) and the [Chrome replay](../../tests/rt6_browser.py). Use these for examples and expected behavior. Approved product policy lives in [Product Specification](https://app.notion.com/p/37b605450adc8264889b818faf50a032).

## Invariants

### DEV1 finance-cost inputs (#398)

The X1 request carries optional `finance.cost_assumption`. Older requests retain the
existing monthly schedule behavior when this field is absent. Its selected mode
is part of the input binding, including the amounts and sources.

| Mode | Calculation |
| --- | --- |
| `unknown` | Finance cost is unconfirmed. Independent metrics remain available. |
| `excluded` | Finance cost is outside this review scope. Independent metrics remain available. |
| `total` | `total` supplies an assumed whole-period KRW amount for interest paid and financing fees. Zero is an explicit amount. |
| `range` | `lower` and `upper` supply whole-period assumptions. Each endpoint carries its own source and produces a conditional result. |
| `monthly` | The existing explicit interest and fees schedule supplies both the total and monthly financing cash outflow. |

Each assumption amount uses the DEV1 evidence shape with `status: assumed`,
`unit: KRW`, integer `value`, source in `note`, and `as_of`. A null amount is
missing. Range results use `finance_cost_scenarios.lower` and `.upper` on the
current result. A complete total uses existing `scoped_metrics` keys and adds
the partial after-finance balance when revenue and construction inputs qualify.
The range has no scalar midpoint. The X1 semantic checks also apply to each endpoint.

Whole-period assumptions leave the financed monthly ledger unavailable. The UI
retains the existing monthly records while another mode is active. Construction
payment patterns cover direct construction cash outflows only. Reuse for financing
would require a separately defined and expressly approved allocation assumption.
Risk/Reverse targets that require the monthly ledger remain gated. All values are
limited to scenario economics and establish neither PF approval nor overall profit.

P34의 공통 요청·Manifest·다운로드와 워크북 열 매핑은 [투자 검토 Excel 계약](INVESTMENT_EXPORT.md)에 기록한다.

P33의 세션 역산 경로와 전송 예시는 [투자조건 역산 제품 인계](../../experiments/p33-integrated/PRODUCT_HANDOFF.md)에 있다. Risk의 기존 단변량 API와 별도로 현재 X1 Run을 바인딩한 선택 기능이다.

P35의 조건 평가·프로필·P33/P34 연결 및 인계는 [기업 심사 기준 계약](CORPORATE_POLICY.md)에 있다.

- **Official evidence and assumptions.** A selected source binds Site identity and provenance. Plan and finance values retain their assumed status. Unverified identity, boundary, and approval edition stay unverified independently of scenario calculation.
- **Null and zero.** Preserve null for unknown or unsupported values. Zero represents an explicit value or a successful empty result. Keep failed or stale retrieval distinct from an empty result.
- **Stale snapshots.** Keep session, event, and result bindings aligned with current inputs and source. Edit, undo, or incompatible replies invalidate old results and comparison deltas. Restore inputs and context, then recalculate.
- **Rule OFF.** Keep unapproved real rules inactive, legal status at `needs_expert`, and unknown thresholds null. A supported assumption-based scenario can still calculate.
- **Finance safety.** Surface unsupported inputs and warnings, and suppress results when the current model cannot calculate. Scenario output carries no actual PF or distribution eligibility. See the [finance safety handoff](../x1_consumer/FINANCE_SAFETY_HANDOFF.md).

## 등록 후보와 카탈로그 후보의 기록 사업지 검토

`GET /api/review/project-source?catalog_id=…`는 카탈로그 스냅샷과 원본 행 번호로 사업지를 조회하고
`review-source-1`의 `response.project_review`에 결과를 반환한다. PostgreSQL 모드에서는 검토된 신원
연결과 공식 사업번호로 해당 판본의 `observations` 및 `notices`를 조회한다. 관측은 금액·단위·문서·판본·
기준일·출처·검증 상태·범위를 포함하고, 도급 공시는 시공사 지분액·컨소시엄 합계·시공사 수주상황의
구분과 VAT 기준을 보존한다. 고시의 원문 확인과 문서 등록 정보 확인은 각각 표시한다.

- 상세 근거가 없는 카탈로그 행은 200 `catalog_only`를 반환한다. 등록된 공식 번호가 없으면
  `official_project_id=null`이며 `unavailable_fields`에는 확인 가능한 관측이 없는 항목을 담는다.
- 잘못된 카탈로그 식별자는 400, 존재하지 않는 행이나 연결되지 않은 등록 후보는 404, 세션 생성 시
  선택 스냅샷이 바뀌면 409, DB 조회·연결된 자료의 무결성 실패는 503이다.
- 같은 경로에서 단일 `site_id`도 조회할 수 있다. 등록 사업지는 DB의 검토된 연결을 사용하고,
  미연결 카탈로그 사업지는 `catalog:<catalog_id>`를 사용한다. 파일 모드는 카탈로그 정보만 제공한다.
- `observations`와 `notices`는 열람용이다. 기존 `spatial` 및 `finance` 출처 목록과 DEV1 시작 입력은
  이전에 지원된 두 사례의 범위를 유지한다. 신규 관측이 Finance 입력을 바꾸지 않는다.
- 지역 행은 `regional_evidence`에 원문 값, 단위, 의미, 결측 상태, 출처 판본과 대표 필지를 반환한다.
  확인된 동일 사업의 지역 ID로 조회하면 전국의 기존 사업 ID와 스냅샷에 해당 지역 행의 열람 근거가 붙는다.

`POST /api/review/sessions`의 기존 명시 확인 요청에 `catalog_id`를 추가하면 동일한
사업지·자료 스냅샷을 다시 확인하고 기존 X1 세션을 생성한다. 이 경로는
`source_case=recorded` 및 `use_fallback=false`를 요구하며 독립 분석 재결속을 받지 않는다.
고척4의 인가 대지·건축·총연면적은 각각 독립된 필드이며, 분양공고 세대·면적·가격은
최초 공고 범위에 한해 초기 DEV1 값이다. 신당10의 총세대·임대는 변경 계획 값이다.
필지 교차, 정비구역 면적, 획지 면적 등은 공사비 기준면적에 대입하지 않는다.
가격은 최초 공고 금액이며 계약 또는 수납 실적을 의미하지 않는다.
`catalog_id`가 없는 기존 명시 확인 요청은 과거 저장 입력의 재구성 및 회귀·호환성
호출에 사용된다. 기존 가정의 출처와 보관 판본은 그대로 비교한다.
월별 일정, 공사비 기준·지출 분해 및 금융 약정의 누락은 차단 상태와 null 결과를 유지한다.
지역 세션의 명시적 `regional_assumptions=["total_units"]` 선택은 서버에서 조회한 호환 공급 총량만
가정으로 적용한다. Spatial 편집은 서버가 확인한 지역 신축 용적률과 사용자 지정 대지면적으로 기존
`assumed_far_percent`를 적용할 수 있다. 두 입력 모두 계획 승인 상태를 부여하지 않는다.

프로젝트별 P32 자료는 검토 대상 이름을 표시하는 읽기 전용 참고 모드로 진입한다.
현재 세션에서 가격을 채택하려면 기존 P32 공식 판본·비교 표본·승인·명시 확인 조건을 만족해야 한다.

## B2 historical ratio diagnostics

`POST /api/b2/evaluate` accepts the existing `b2-screening-1` request unchanged.
An alternative request is `{ "ratio_diagnostic": { "binding": { "site_id": "…",
"site_version": "…", "source_snapshot": "…" }, "evidence": { … } } }`.
`evidence` uses the `RatioEvidence` fields in `services/screening_adapter/ratio_evidence.py`:
the site, metric, scope, definition, dated edition and source are explicit; plan limit,
approved value, gross area and FAR-counted area remain independent decimal strings or null.
Unknown fields, invalid decimal strings and non-boolean attestations are rejected with HTTP 400.

The alternative response is `b2-ratio-diagnostic-1`, with the supplied binding and evidence,
`evidence_status: caller_supplied_unverified`, independent `arithmetic` and `comparison`,
`legal_status: needs_expert`, `legal_threshold: null`, `active_real_rules: 0`, and
`legal_approval: false`. A `non_comparable` comparison has a reason and null delta;
it is not a legal violation. A numeric comparison is historical arithmetic conditional
on caller-supplied attestations; the service does not independently authenticate them,
verify the Site/snapshot, or establish a currently applicable limit. A missing FAR-counted
numerator is never replaced by total GFA. The client must bind the request and response to
its current selected Site, version and source snapshot, and discard stale, mismatched or
restricted contexts. This operation does not attach evidence to a Review session or turn
on a legal rule. The Review client only submits a uniquely matching, Site-bound ratio
from the existing historical notice packet and refuses caller claims of verified source
or resolved FAR category. It cannot request a Wondae diagnostic until an appropriately
bound Wondae evidence packet exists. Callers must preserve source-specific rights and limitations.

## 사용자 확인 사업지 재연결

`POST /api/review/sessions`의 기존 선택 필드와 `rebinding`에 원본
`origin_session_id`, `origin_event_version`, `operation_id` 및 명시적으로 선택한
`fields` 배열을 전달한다. 허용 필드와 적격 조건은 아래 B-1/B-2 초기화 절을
참조한다. 카탈로그 선택에는 기존 `catalog_id`가 필요하다. 같은 요청의 재시도는
같은 operation ID를 사용하며 다른 선택 항목으로 재사용하면 409이다.

응답은 새 세션과 원본 이벤트·operation·선택 필드의 echo를 포함한다. 목적지의
기존 관측은 보존하며 미선택 값과 미입력 계정은 채우지 않는다. 생성 시 결과는
없으며 필요한 입력을 완성한 뒤 별도로 계산한다. 생성 실패 시 원본 세션은
변경되지 않는다. 세션과 재시도 기록은 프로세스 로컬이며 공식 식별, 법적
적용성, 실제 사업 수익성 또는 PF 적격을 검증하지 않는다.

## Pipeline Site references

- A B1 provider may attach `records[].verified_site_identity` only when authoritative records establish the official Site ID, jurisdiction, full business scope, applicable administrative edition and the links to the selected catalog record. References must identify those source documents. The attestation binds the B1 site ID, site version, source version and snapshot ID. Compute the snapshot digest with the attestation content included, omitting its `source_snapshot` backlink, then attach that digest as its backlink. Catalog field provenance keeps its existing statuses.
- X1 publishes the attestation under `claim_boundary.verified_site_identity` only for a single matching selection with current source retrieval and reference dates, and only when neither the source nor the selected record has an explicit `usage_rights` restriction (`restricted`, `denied`, `revoked` or `expired`, the same rule as the reviewed project packet). A restriction leaves `official_identity` `unknown` with `official_crosswalk_unverified`, so market lookup and PF adoption keep their existing `market_site_binding_unverified` and `verified_site_binding_required` responses; unknown or unverified rights are not treated as a restriction, and catalog field provenance rights do not revoke the separate attestation. In that case `official_identity` and `administrative_edition` are both `eligible`. Review source selection preserves the original snapshot when narrowing the records. React checks the claim against the selected B1 record and session binding before grouping.
- Pipeline keys its shared Site reference on the verified official ID, jurisdiction, business scope and exact administrative edition. A matching name, local code or older notice cannot link editions. No approved edition-equivalence evidence is implemented. Deal IDs, evidence, drafts and live sessions stay per deal. Stored drafts restore inputs, judgments and notes after reload. Live Runs remain available when switching between verified deals within the current app instance.
- Recorded Gocheok 4 has an observed OA-22856 catalog row. The retained Seoul project ID and dated Guro notices do not establish the selected row's controlling edition and full applicable scope in the presence of the unresolved 2026 disclosure. The joint Pipeline attestation is absent. The positive HTTP integration injects a fictional catalog at the B1 provider boundary.

## 전국 카탈로그 사업별 Screening 근거

- `GET /api/review/project-source`와 해당 자료로 개설한 세션은 카탈로그 행과 검토 사업 패킷, R8의 출처 범위 식별, 정합된 Atlas 위치 참고, 보존된 인가·공시를 기존 `project_review.assessment`에 각 축별로 제공한다. 판본, 원천, 문서 식별자와 확인된 기준일을 함께 전달한다. `assessment_binding`은 카탈로그 ID와 판본, Site ID와 버전, B1 source 버전과 snapshot, assessment 해시를 포함한다. 기존 B1 snapshot 주소와 이미 개설된 검토는 유지한다.
- `official_identity=eligible`은 검토 연결이나 R8 공식 레지스트리 자료가 해당 목록 행의 사업 식별을 뒷받침하는 경우에만 적용한다. 이 범위에는 사업 전역과 현재 적용 인가를 포함하지 않는다. Pipeline 공유 Site 및 PF 사업별 입력 채택은 기존의 별도 계약을 따른다.
- Atlas의 대표·참고 위치와 R8의 부분 필지 근거는 공식 경계, 전체 필지 및 법정 면적으로 전환하지 않는다. 역사적 고시는 인가판본 축의 기록 범위와 전문가 검토 근거를 제공한다. 현재 적용 판본, 법적 상한 및 자동 적용 판단은 각 근거가 확인될 때까지 미확인이다.
- 공급 예정 총량, 검토 패킷의 수량, 공고 가격은 기존 C1/DEV1/X1 경로로 계산한다. 현재 계산에서 일부 수량이나 분양 항목만 산출하면 `scenario=limited`와 `partial_scenario_available`을 반환한다. 개설 시 계산은 별도로 실행하며 미입력 계정과 실제 현금흐름은 미확인으로 표시한다. PF 관측값은 기존 채택 검증이나 명시적 참고 가정 과정을 거친 경우에만 입력이 된다.
- B2 입력은 해시가 연결된 공간 참고와 보존 고시를 `evidence`로, 같은 문서에서 확인된 역사적 면적을 문서 범위가 표시된 `areas`로 전달한다. 대표 지점과 부분 필지 일정은 `parcel_ids`의 전체 사업 필지로 사용하지 않는다. 법적 판정용 인가 효력이나 상한을 발행하지 않는다.
- `project_review.regulatory_evidence`는 조회한 카탈로그 행, Site, B1 스냅샷에 묶인 근거다. Atlas 행정경계 판본의 행정구역 코드와 법정 시군구 코드를 각각 보존한다. 법정 시군구 코드는 법정 코드 판본 또는 해당 행정구역과 정합된 Atlas 필지의 PNU 근거가 있을 때만 B2에 전달한다.
- Screening은 보충 규제 근거의 사업·카탈로그 판본, Site ID와 버전, B1 버전과 snapshot, 근거 해시를 선택 원본과 대조한다. 근거가 첨부된 응답에서 결속 또는 무결성 검증이 실패하면 해당 Screening 입력의 증거와 면적 채택을 보류한다. 보충 근거가 없는 이전 스냅샷에는 기존 보존 고시 경로를 적용한다.
- 계획 조회는 필지 또는 참고 지점과 용도지역·경관지구·고도지구·지구단위계획 도형 사이의 공간 관계, 판본, 조회 범위와 불완전 사유를 전달한다. 공간 관계는 B2의 사업 전역 `zoning`으로 채택하지 않는다. BuildingHUB 보존 행은 조회한 PNU와 개별 건축물·인허가 범위의 관측이다.
- 대표 위치와 공식 부분 필지 조서는 각각 조회한다. 같은 필지와 도형 판본을 사용하는 결과는 한 번 반환하고 `references`에 각 근거의 범위와 출처를 보존한다. `coverage`는 조회 도형에 대한 계획 자료의 커버리지이며, `project_coverage`는 사업 범위에서 대표 위치나 부분 조서가 제공하는 부분 근거를 표시한다.
- `project_review.regulatory_evaluations`는 사업 원본 조회와 세션의 `source`에 포함된다. `binding`은 R1 근거 결속, 검토 고시 이력 결속 및 검증된 해시를 각각 표시한다. R1 결속 불일치나 사업 식별 충돌에서는 계산과 조회 결과가 비어 있고 `binding_conflict`와 사유가 표시된다. 보충 근거 자체가 없는 경우는 `missing_evidence`다.
- `spatial`은 용도지역(`LT_C_UQ111`), 경관지구(`LT_C_UQ121`), 고도지구(`LT_C_UQ123`), 지구단위계획(`LT_C_UPISUQ161`)을 각각 평가한다. `confirmed_observation`과 `verified_absence`는 완전히 조회된 도형과 자료 판본의 교차 결과다. `partial_coverage`는 부분 자료이거나 일부 조회에서만 결론이 가능한 상태다. 개별 조회의 `status`, `matches`, `references`, 판본 및 사유와 별도의 `project_coverage`를 함께 확인한다. 부분 커버리지 상태에서도 관측된 교차 도형은 `queries[].matches`로 보존한다. 부분 자료의 빈 교차 목록은 부재 확인에 사용하지 않는다. 누락, 원천 조회 실패 및 판본 불일치는 각각 `missing_evidence`, `source_failure`, `binding_conflict`로 구분한다.
- `ratios.BCR`과 `ratios.FAR`은 고시 관측, 같은 판본 산식, 검토된 비교 가능 역사 구간, 적용 상한과의 수치 비교를 개별 반환한다. BuildingHUB 값은 `registry_observations`에서 개별 기록 범위로 유지한다. 수치 상한 비교에는 검토된 고시 원문, 관측과 일치하는 범위·법적 정의·대상 판본, 해당 상한의 판본·기준일과 FAR 분류 확인이 필요하다. `relation`은 수치 비교가 가능한 경우에만 제공한다. `legal_status=needs_expert`와 `legal_approval=false`는 전체 응답에 적용된다.
- 원문이 확보된 보존 고시의 건폐율·용적률과 면적을 문서별로 보존한다. B2의 역사적 면적은 같은 기록 판본의 정의가 일치하는 값만 사용하며, 같은 날짜·판본·문서의 충돌, 개별 필드의 값 충돌, 또는 `administrative_notices.status=conflicting`에서는 `ratios.*`가 `status=evidence_conflict`와 `conflicts`를 반환하고 상충 고시 이력을 `observations`·`historical_changes`에 unqualified 관측으로 내보내지 않는다. 관측된 비율과 총연면적은 각각 법적 상한과 용적률 산정 연면적으로 사용하지 않는다.
- 프런트엔드(`frontend/src/contracts.ts`, `frontend/src/api.ts`, `frontend/src/state.ts`, Screening·`EvidenceReader`)는 `project_review.regulatory_evaluations`의 스키마와 현재 사업지·Site·버전·스냅샷·근거 해시 결속을 검증하고, 불일치·원천 실패·이용 제한·세션 변경 시 이전 또는 무관한 평가 결과를 표시하지 않는다. Screening은 개별 규제 항목의 무조건적 미확인 라벨을 근거 기반 평가 상태로 대체하되, 공간 교차·부재 및 수치 비교를 법적 적합성으로 간주하지 않으며 최종 법적 적용성과 승인은 전문가 검토 필요(`needs_expert`)로 유지한다.
- 발급기관이 같은 검토 식별자의 충돌과 하나의 카탈로그 행에 대한 복수의 검토 사업 연결은 사업 식별을 차단한다. 새로운 검토의 사업별 패킷 입력과 Pipeline·PF의 사업별 연결은 보류한다. 이미 개설된 세션은 당시 자료로 유지하며 PF 채택과 재계산은 현재 연결을 다시 확인한다.
- 집계는 정확한 카탈로그 판본을 기준으로 하고 활성 카탈로그·필지 판본과 원천 상태 변경 시 재조회한다. 세션이 참조하는 원래 B1 스냅샷을 변경하지 않는다. 비교 화면은 선택한 Site와 판본이 일치하는 사업별 근거와 동일 카탈로그의 공급 관측만 사용한다.
- `claim_boundary.analytical_capabilities`는 현재 권한과 결속 검사를 통과한 결과에서 공급 총량, 공급 배분, 수입, 부분 사업수지 지표, 월별 현금흐름을 각각 표시한다. 카탈로그의 원시 문자열 `0`은 보존하되 별도로 근거가 확인된 수량이 없는 경우 초기 계획에 0을 자동 입력하지 않는다.

## DEV10 historical notice evidence

`GET /api/review/source?case=` serves only `recorded` unless the server runs with
`URF_ENABLE_SOURCE_FIXTURES=1` (tests and offline demos). The simulated cases (`mock`, `empty`, `auth_error`,
`timeout`, `source_failure`, `stale`, `version_changed`) answer `404 {"error":"source_fixture_disabled"}` otherwise;
an unknown case stays `400 invalid_source_case`. A saved selection that names a closed case fails to rebind with
that error (`404 source_fixture_disabled`, kept apart from `400 invalid_source_case`) instead of being answered by
synthetic data. The same switch gates the x1 examples that are built on the synthetic site `mock:demo-1`
(`synthetic`, `missing_area`, `gocheok_hold`, `edited`, `undo`) on `GET /api/x1/examples` and
`POST /api/x1/sessions`; `manual` and `illustrative` carry no synthetic site and stay open.

`GET /api/review/source?case=recorded` may supply `response.legal_notice_evidence`.
An explicitly chosen Recorded fallback can carry the same field under `response.fallback`.
The existing selected-session response retains it in `view.source` for the matching Site.
The field is optional. It binds the reviewed historical association to `site_id`,
`site_version`, `source_version`, and `source_snapshot`. The original B1 snapshot
continues to identify catalog data and saved selections. The evidence `version`
digests the notice packet and its bound context so the Reader can invalidate a
comparison independently of catalog changes.

The packet carries the official project ID, official gazette URLs, publication dates,
PDF page and section locators, document SHA-256 values, and two sets of published
observations. Decimal strings retain the displayed source precision. The 2026
change record carries metadata only, with change details, effective date and current
disclosure status set to null. This evidence is separate from B1 catalog fields,
the verified identity attestation, legal rule inputs, and Finance assumptions.
Optional `history` extends the original two-element `notices` array and the
metadata-only `change_record`. The extension contains dated gazette editions,
chronological administrative events, explicit change descriptions with locators,
and calculated edition deltas. `attributed_approval` remains null for a delta
that spans approvals without a verified link. Event dates distinguish publication,
administrative listing and document production. The dated 2026 metadata records
official nonpublic access. Its change contents and effective date remain unknown.

`history.ratios` separates approved values, independent arithmetic, the published
site area, footprint, total gross floor area, and FAR-counted floor area. An optional
plan limit has its own source, edition, date, and binding to the compared edition.
Missing inputs leave the arithmetic or limit comparison unresolved. The B2
evaluation request and result contracts are unchanged.

`history.buildinghub` compares offline normalized captures with matching query scopes
and complete page coverage. Counts and record changes describe query results.
Incomplete collections suppress the whole-query difference. The November 7 capture
preserves normalized dates but lacks raw date fields. The November 22 projection
keeps page query, capture time, response digest, and the normalized IDs, area and
date fields used by the comparison. The comparison preserves null official
amendment links. The cross-source gross floor area difference stays provisional
until scope and approval edition are linked.

The Reader exposes independent historical comparison and current applicability states.
Unresolved applicability holds the legal determination with Rule OFF and a null
threshold. Assumed Finance keeps its existing eligibility rules. A stale or
mismatched binding suppresses the prior projection. Optional restricted usage
rights on the notice packet or on one of its records suppress the packet.

The Brief stores the notice references and evidence version at judgment time.
A changed evidence version requires rechecking even when the B1 snapshot matches.
Legacy Briefs without judgment evidence keep that history unavailable.

Run `python -m tests.dev10_reader_runner` for direct Review route and frontend
state coverage. Add `--http` for a loopback transport check.
Its current Reader uses the evidence bound to the current session.

## FS2 Risk over Review HTTP

The existing Review server exposes these same-origin routes under `/api/x1/sessions/{session_id}/risk`.

| Method and suffix | Request | Response |
| --- | --- | --- |
| `GET /baseline` | No query or body | Complete current RS1 baseline reference |
| `POST /run` | `baseline`, `operation_id`, `variable`, `values`, `goal` (object or null), optional `row_id` (`sale_price` only, #299) | RS1 group in `calculating` or `finished` state, with `row_id` and `target_row` |
| `POST /result` | `baseline`, `operation_id` | Same group, rechecked against the current session event |

The result lookup posts the complete reference in the body. Use the existing JSON, origin and no-store rules. The path session and body session must match. The RS1 store owns request validation, limits, replay and lifecycle errors. An unavailable session or operation returns 404. An invalidated baseline, unsupported current baseline or conflicting operation returns 409 with an explicit reason code. Retry a lost response using the same operation ID and payload. A changed request needs a fresh ID. Results are scoped to one process and current session event.

The client validates the reference against the active Site, Plan, Scenario, Run, accounting scope and horizon, and re-reads the group before display. An edit, Undo, recalculation, source or workspace change drops the current Risk display. Results are assumption-based and stay out of same-tab draft persistence and the Decision Brief. See the [RS1 input and result contract](../x1_consumer/RISK_HANDOFF.md).

`sale_price` varies one price row: the one named by `row_id`, or the first row when it is omitted (earlier clients keep that behavior). Other rows, including other floors of the same type, stay unchanged. An absent or duplicated row, or one without a positive integer unit count, yields `not_calculable` points with `risk_target_row_unavailable` and no numbers. The group echoes `row_id` (null when omitted) and `target_row` (`row_id`, `type_id`, `floor`, `units`, or null). The baseline reference and `comparison_basis` do not carry the row, since they are shared with P33 and Fixed Stress and gate A/B. The client offers a row choice (type, floor, units) when there are two or more rows, rejects a group whose row differs from the request, and drops the shown result when the choice changes.

**Partial baselines.** Since aa2821f, a Run with `status='blocked_missing_inputs'` is accepted as a Risk baseline when its `scoped_metrics` is not empty (`comparison._view_blocker`). Its calculated points carry whichever of `revenue`, `cost_before_finance`, `finance_cost` and `peak_debt_before_repayment` can be computed. `monthly_deficits` is `[]`. `maximum_cash_deficit` and `project_profit` are null and carry a reason. A missing input is never treated as zero. A point for which none of those four values can be computed is `not_calculable` with `missing_financial_inputs`. A Run without `scoped_metrics`, such as one with unsupported inputs or with a semantic error in complete inputs, is still rejected with `risk_baseline_not_calculable`. Whether partial Runs with a semantic error should be blocked across Risk, P33, P35 and Fixed Stress is an open question (#296).

**First shortfall status (#354).** A month of null in `metrics.first_shortfall_month` can mean either "calculated, with no shortfall" or "not calculated". A calculated point therefore also carries `metrics.first_shortfall_status` with `baseline` and `alternative`. Each takes one of three values:

- `shortfall`: the month is set.

## 정보 노출 정책 (URF Information Exposure Policy, P1–P6 & L0–L3)

`/screening`과 `EvidenceReader`를 포함한 검토 화면은 다음 승인 정책을 따른다. 백엔드의 스키마·결속·신선도·사용권 검증과 실패 닫힘(`fail-closed`) 원칙은 그대로 유지하고, 프런트엔드 노출 계층만 단순화한다.

### 제품 정책 (P1–P6)

- **P1 (대상 사용자)**: 건설사 사업개발·수주 담당자가 사업지 이해, 제약 식별, 예비 사업성 검토 진행 여부를 판단할 수 있도록 구성한다.
- **P2 (기본 노출 축소)**: 기본 화면에서는 내부 검증 축, 중복 출처, 기술 식별자를 노출하지 않는다.
- **P3 (맥락적 근거 접근)**: 관련 정보 그룹(토지이용 규제, 건폐율·용적률 등)에서 통합 `EvidenceReader`의 해당 분류로 바로 진입할 수 있다.
- **P4 (워크플로 분리)**: 각 화면은 자신의 주 정보만 소유하고 다른 단계 정보는 진행 판단에 필요한 요약만 노출한다.
- **P5 (예외 우선)**: 결속 충돌, 고시 수치 충돌, 산식 불일치, 원문 미확보 후속 변경 등 의사결정에 실질적 영향을 주는 예외만 강조한다.
- **P6 (결정론적·출처 중심 표현)**: 구조화된 평가 상태에서 결정론적 한국어 문구를 생성하고 동일 출처·범위의 관측을 묶어 표시한다.

### 정보 노출 수준 (L0–L3)

- **L0 (기본 화면)**: 의사결정 핵심 사실, 주요 수치, 실질적 제약, 다음 행동(`/screening` 기본 화면).
- **L1 (맥락 상세)**: 출처명, 기준일, 변경 이력 요약, 산정 정의, 적용 범위 한계.
- **L2 (근거 검증)**: 원문 링크, 문서 내 위치(페이지·조항), 필지번호(PNU), 검산 식, 자료 판본(`EvidenceReader` 상세).
- **L3 (내부 진단)**: 근거 해시(`evidence_digest`, `sha256`), 카탈로그/스냅샷/레코드 내부 식별자, 정상 결속 검증 통과 문구(`검증됨`), 구현 상태 문구(`자동 법적 판정 꺼짐` 등). L3 정보는 일반 사용자 화면과 `EvidenceReader`에 노출하지 않는다.

### 안전 및 데이터 무결성 불변식

- 사용권 제한(`usage_rights`), 신선도 만료(`stale`), 원천 장애(`source_failure`/`timeout`/`auth_error`), 결속 불일치(`binding_conflict`) 시 요약·그룹화·맥락 진입 경로에서도 제한된 값·출처·URL·PNU를 노출하지 않는다.
- 출처 묶음은 동일한 문서/판본/범위/권한 조건이 실제로 일치할 때만 수행하며, 서로 다른 판본이나 필지 범위를 임의로 병합하지 않는다.
- 조회 실패(`source_failure`)나 부분 커버리지(`partial_coverage`)는 규제 부재(`verified_absence`)로 표시하지 않으며, 누락·미확정 값은 0이나 현행 법적 적용 수치로 변환하지 않는다.

- `no_shortfall`: the monthly series was calculated and no month has `cash_deficit > 0`.
- `not_calculated`: that Run is `blocked_missing_inputs`, so no monthly series exists.

`first_shortfall_month` keeps its shape and values, so consumers that read only it are unaffected. The new field is additive, and the bundled client accepts replies with or without it. When present, the client checks it against the month and against whether each series was calculated (`shortfallStatusMatches`), and shows "미산정" (not calculated) for `not_calculated` instead of "부족 없음" (no shortfall). Fixed Stress and sales timing compute only on fully calculated Runs, so a null `first_shortfall_month` there always means no shortfall.

`construction_cost` follows the baseline's own pricing basis. With an explicit `p33_construction_total` the point unit is `KRW` and values are whole-KRW totals; otherwise it remains the `KRW/m2` rate. The two bases are never combined in one request.

### Finance 지표의 독립 보존과 차단 원인 (#295·#296·#298·#302, 추가 필드)

기존 필드의 이름과 의미는 그대로다. 아래 필드만 추가된다.

- X1 비교(`POST /api/x1/compare`)의 comparable 응답에 `independent_values.{baseline,alternative}`가 있다. 각 Run 자신의 요약 값(정수 또는 null)이다. 한쪽만 산출된 지표도 산출된 쪽 값을 유지한다. 부분 범위(`coverage=partial`)면 `project_profit`은 양쪽 모두 null이다. `metrics.*`는 지금처럼 reason이 있으면 baseline·alternative·delta가 모두 null이다. 스키마는 `GET /api/x1/comparison-schema`를 따른다.
- X1 결과의 의미 오류는 `semantic_reason`으로 표시한다. 누락 입력(`missing_inputs`), 금융 제약 위반(`financing_constraints.state='violated'`)과 구분된다. `status`는 계속 `blocked_missing_inputs`다. 부분 산출에서는 실패한 쪽 합계만 제외한다. 수입 쪽 선언 오류는 `revenue`와 마진을, 비용 쪽 선언 오류는 `cost_before_finance`와 마진을 뺀다. 선언 자체가 없거나 검증되지 않으면 비용 쪽 합계(`cost_before_finance`와 마진 계열)를 뺀다. 일반분양 수입 `revenue`는 공사비 의미와 독립이라 남는다(`finance_input.unsupported_totals`). 차입한도·인출기간 위반은 수입·금융 전 비용을 지우지 않는다. 완전 입력의 의미 오류는 기존처럼 결정용 수치 없이 차단한다. 따라서 비교·Risk 기준·등록 관문도 열리지 않는다. 다만 그 의미 오류에 의존하지 않는 합계는 `display_only_metrics`로 표시만 한다(#296, 정책 (가)). 수입 쪽 선언 오류면 `cost_before_finance`와 `duration`, 비용 쪽 오류면 `revenue`와 `duration`, 선언 누락·미검증이면 `duration`만 남는다. `scoped_margin_before_finance`는 두 선언에 모두 의존하므로 의미 오류가 있으면 늘 빠진다. DEV1은 `semantic_scope`를 읽지 않으므로 남는 값은 선언을 고친 요청의 값과 같다. 이 키는 `scoped_metrics`·`lines`·`priced_sale_rows`가 아니어서 비교·Risk·P33·P35·Management 등록 참조·claims 안전 라벨 어느 관문도 열지 않는다. 화면은 Finance에서만 사유와 '표시 전용' 안내와 함께 보이고 Decision Brief·계산 이력에는 쓰지 않는다(`reviewState.semanticDisplayResult`). 기준안 자격(Risk·P33·P35·Fixed Stress)은 변경 전과 같다. 부분 산출 의미 오류 Run에서도 오류 쪽 합계와 마진·이익은 null이다. 오류가 없는 쪽 독립 값(예: 비용 쪽 오류일 때 `revenue`)과 금융비용·차입 경로 값만 나온다. 잔여: 이런 Run을 네 기능에서 일괄 차단할지는 열린 질문이다.
- 대출 조건 자체를 쓸 수 없는 Run(`invalid_loan_window_or_revolving`: 인출 가능 시작 월이 만기보다 늦거나 `revolving`이 bool이 아님, `unsupported_interest_mode`)도 `status`는 `blocked_missing_inputs`, `reason`은 그 코드 그대로다. `financing_constraints`는 `{state:'violated', violations:[그 코드]}`다. `scoped_metrics`에는 대출·상환 일정 없이 정해지는 `revenue`·`cost_before_finance`·`scoped_margin_before_finance`·`duration`만 남고 `priced_sale_rows`도 함께 나온다. 정의는 한도 위반 Run과 같다. 금융비용·차입 경로·현금·이익 값과 `lines`는 나오지 않는다. 의미 오류가 함께 있으면 이전처럼 `scoped_metrics`·`priced_sale_rows`를 내지 않는다(대출 조건 오류만 있던 이전 동작과 같이 어떤 관문도 새로 열리지 않게 한다). 이 Run은 한도 위반 Run과 같은 관문(비교, Risk·P33 기준, Management 등록 참조)을 지나고, Risk·P33·P35에서는 금융 제약 위반으로 처리된다. Management 계산 기록도 같은 결과를 저장한다(의미 오류 422 사전 거부는 그대로). DEV1을 직접 부르는 호출자는 전과 같은 예외를 받는다.
- Management 금융 투영에 `peak_debt_before_repayment`(각 월 `opening_debt + debt_draw`의 최댓값)가 추가된다. 기존 `peak_borrowing_balance`는 월말 `closing_debt`의 최댓값 그대로다. 두 값은 정의가 달라 같은 이름으로 표시하거나 비교하지 않는다. 부분 산출(`not_calculated`)이라도 `scoped_metrics.peak_debt_before_repayment`가 정수면 이 셀은 `confirmed`로 같은 값을 갖는다. 세부는 [MB1 계약](../management/MB1_CONTRACT.md)을 따른다.
- 화면 소비(#295): 비교 응답이 comparable이면 계산 완료 Run뿐 아니라 현재 부분 산출 Run(`scoped_metrics`)도 비교 요약 표를 보인다. `metrics.*`에 reason이 있으면 각 Run 값은 `independent_values`에서 읽고 차이는 미산정으로 둔다. `independent_values`가 없으면 지금처럼 미산정이다. 월별 차이와 자금수지 그림은 두 Run이 모두 계산 완료일 때만 나온다. stale·오류 Run은 지금처럼 비교 표를 열지 않는다. 계산 이력 레코드는 `semantic_reason`이 있으면 `semanticReason`으로 함께 저장한다(선택 필드).

### Fixed Gocheok 4 R5 example

Create an offline session with `POST /api/x1/sessions` and `{"case":"r5_gocheok_hybrid"}`, then calculate with the normal session command before requesting a Risk baseline. This opt-in example uses the pinned R5 input and a production semantic declaration for the partial scenario. Standard Recorded selection no longer fills in synthetic assumptions (see Analysis initialization B-1). It starts from unconfirmed values: `scenario.price_rows` is null, and `budget.base_evidence.general_sale` has status `unknown`, `source_ref` `catalog-only` and the note `No model input supplied.`. The user must enter inputs before a Risk baseline exists, and no R5 values are imported (#354).

The fixed example returns HTTP 400 with `r5_fixed_source_or_scope_changed` if the input or archived binding differs from the pinned case, or `r5_fixed_source_unavailable` if the required fixture cannot be read. The fixed example retains partial coverage, null project profit and unverified Site identity.

## 사용자 사업기간과 일반분양 납부 조건

Review의 기존 X1 `edit` 요청은 선택적으로 최상위 `project_schedule`을 포함합니다. `construction_start`, `construction_end`, `sale_start`에는 계산기간 안의 `YYYY-MM` 또는 `null`을 입력합니다. 계산기간은 기존 `scenario.periods`이며, 공사 시작과 완료 월은 명시적 월별 공사비 배분을 대체하지 않습니다.

`payments: null`은 기존 일반분양·상가 공통 월별 배분을 사용합니다. 분리 방식은 `payments`에 `{kind, month, bps}`를 입력합니다. `kind`는 `deposit`, `installment`, `balance`입니다. 월과 항목을 시간순으로 입력하고, 같은 월·같은 항목은 한 줄로 합칩니다. 양의 정수 bps가 10,000을 넘거나, 월이 시작 월 또는 계산기간과 충돌하면 저장이 거부됩니다. 시작 월, 납부 월, 비율 또는 비율 합계가 미완성이면 초안 저장은 가능하며, 수지 계산은 `general_sale_payment_schedule_incomplete`를 반환합니다. 주택 물량·가격에서 산출한 매출과 나머지 입력은 유지됩니다.

DEV1의 누적 반올림으로 월별 일반분양 원금을 배분합니다. DEV1 2.0(`dev1-financial-2.0`)에서 수입은 일반분양뿐이고 `REVENUES`·`COSTS`는 비어 있어 상가·조합원·임대·기타 수입과 토지권리·이주·간접·세금·예비비 계정은 계약에서 제거됐다(#373, #371). 부분 범위 수지는 전체 사업손익이 아니다. 이 일정은 전체 일반분양 매출에 적용하는 월 단위 사용자 가정입니다. 개별 계약 코호트, 취소, 영업일 이동, 환불부 부채는 일반 일정으로 계산하지 않습니다. 차입·상환은 기존 단일 시설의 명시적 스케줄을 사용합니다.

X1은 입력 전체를 계산에 결속합니다. 기간·납부조건 변경과 Undo는 이전 결과를 무효화합니다. 기존 A/B 수치 비교는 같은 계산기간 및 회계 기준을 요구합니다. 고정 스트레스는 합의한 분양 수납을 기존 3개월 규칙으로 이동합니다.

## R1–R3 공사비·공사기간 벤치마크 연동

- `DevelopmentPlan` 선택 확장 필드: `project_scope_type`, `max_above_ground_floors`, `max_underground_floors`. 미지정 시 기존 계획과 동일한 스냅샷 해시를 유지합니다.
- `POST /api/x1/sessions/{session_id}/construction-benchmarks/recommend`: 현재 세션의 `DevelopmentPlan`·지역·연면적(`total_gfa_m2` 전용, `far_counted_gfa_m2` 대체 금지)·직접 도급계약 근거를 바탕으로 R1–R3 공사비 단가 및 공사기간 권고를 반환합니다(`direct_contract_evidence` > `supported_benchmark` > `reference_only` > `insufficient_data`).
- `POST /api/x1/sessions/{session_id}/construction-benchmarks/apply-cost`: 사용자 확인(`confirmed: true`) 후 선택한 분위(`p50` 또는 `p75`) 단가를 `scenario.construction_rate_krw_m2`에 반영하고 `plan.construction_basis = "total_gfa_m2"`, `budget.base_evidence.construction.vat_basis = "excluded"`로 설정하며 `p33_construction_total`을 제거해 이중 계상을 방지합니다. `direct_contract_evidence` 및 `insufficient_data`는 422로 차단합니다.
- `POST /api/x1/sessions/{session_id}/construction-benchmarks/apply-duration`: 사용자 확인(`confirmed: true`) 후 `construction_start`(`YYYY-MM`)과 선택한 분위 공사기간을 `project_schedule` 및 `scenario.periods`에 반영합니다. 기존 지급 비중·자금 가정과 새로 추가된 월의 `unknown` 상태는 그대로 유지됩니다.
- 채택된 벤치마크 판본(`urf-r3-consolidated-lookup-rules-v1`), 출처, 기준시점, 표본수(`n`), 분위수 범위(`P25–P75`), 경고 및 추정 제한은 `request.construction_benchmark`, 계산 결과 `limitations`, 투자검토 내보내기(`investment_projection.py` / XLSX)에 보존됩니다.

## FS6 / FS9 D11 in Deal Studio

The production Review entry passes the selected X1 session to the D11 mode. D11 uses the current-result selector, B1 snapshot binding and DEV1 `general_sale` / `construction` cost-and-revenue lines, C1 assumed GFA, and DEV1 monthly cash flow. The project values retain model scope. D11 has no cross-perspective delta. Unapplied inputs, a stale binding or an unavailable source suppress dependent amounts. F13, F14, F15 (including the static 2D stage strip), and F17 have been removed across design, frontend, and backend, leaving 14 review items across the 4 perspectives.

F10 (`추정 권리가액·분담금 시뮬레이션`) is served independently by `GET` and `POST /api/x1/sessions/{session_id}/redevelopment/contribution-simulation` (`contract_version: "redevelopment-contribution-simulation-1"`). It consumes valid bound C1 (`plan.allocations`, `plan.products`, `scenario.price_rows`), DEV1 Finance (`economics.revenue`, `economics.cost_before_finance`, `economics.finance_cost` without altering `dev1-financial-2.0` / `dev1-monthly-2.0`), Redevelopment official evidence (`pre_development_valuation` prioritized for aggregate prior asset valuation; `association_revenue` / `association_expenditure` flagged as aggregate scope to prevent double-counting), and Market reference transaction prices (editable non-appraisal reference assumptions) through one-way dependencies. Missing required inputs or non-positive aggregate prior asset valuation return `status: "uncalculable"`, and stale session/source/Finance bindings invalidate simulation results. Negative proportional rates are labeled as assumed project financial shortfalls, and negative member contributions are labeled as estimated differences in the refund direction rather than confirmed refunds.

F05 is the DEV1 `lines[id=construction,side=cost]` model amount. `provenance.c1_binding` identifies the model input and `vat_basis` describes the accounting line. Neither provides a verified construction contract reference. B1 Site fields and the X1 Claim axes also provide no authorized F12 projection. A supported F05-to-F12 link requires a provider-confirmed relation from that exact cost scope to an F12 record bound to the selected Site/version and source snapshot, with the effective document edition, contract identifier/scope, parties, reference date, VAT basis, and separate value and document access decisions. There is no such endpoint or response field today. The F05 action therefore opens the existing unavailable state at the originating item and emits no contract amount or document URL. F07–F09 and F11 likewise lack an authorized rights-value projection. F02 has no verified stage-to-effective-edition and permitted-document binding, while Rule OFF remains available.

The D11 contract test uses the same Review HTTP runner above. I1 owns the rendered 1440 CSS px experience, including the Close, browser Back and Escape interactions, focus restoration and preservation of inputs and notes.

## FS4 Spatial Studio Plan A/B

The production Plan editor shares the Composition building-footprint draft and submits through the existing X1 edit command. Cancel resets the local footprint, Undo uses the current session revision, and the baseline inputs are read-only. The edited footprint is a different field from the C1 construction-cost basis.

The draft footprint difference requires a common Site and Site version, source snapshot and Plan source version, supported scope and compatible area definition. The applied table consumes each session's current DEV1 result quantity only when the C1 Site, Plan ID/revision, source edition, model version and quantity input hash match that run. An independent baseline run comes from the existing A/B flow. Only compatible per-row values produce a delta, including an explicit zero. A blocked DEV1 result, unavailable C1 binding or missing affected quantity yields no affected delta. There is no standalone production endpoint for an unsaved draft's quantity or for reconstructing a rebound baseline after its originating context is unavailable.

## Administrative boundary context

`GET /api/atlas/administrative-boundaries?bbox=west,south,east,north&zoom=...` is same-origin and subject to Alpha access. It reads a single explicitly configured `ATLAS_ADMIN_BOUNDARY_EDITION` through the Source & Geo pool. Real and explicitly synthetic editions are supported and labelled. Missing edition or non-Postgres mode returns `unavailable`; database or response processing failure returns `query_failed`. Below zoom 11, intersecting the supported reference area selects a nationwide sido display collection reused by edition. Incomplete province collections report partial coverage. At higher zoom the endpoint selects sigungu below 13 and eup/myeon/dong thereafter, with indexed viewport filtering and unknown geographic coverage. Atlas hides administrative boundaries at zoom 16 and above. Results include classification, edition, provenance and reference date. Large viewport display geometries may be clipped to the padded viewport. Output is capped at 100 features and 250,000 bytes; truncation returns `partial`. Empty and outside are distinct. This context is not a redevelopment boundary, legal membership, or a complete basemap.

## Atlas parcel map

`GET /api/atlas/display-parcels?bbox=west,south,east,north&zoom=...` is the map-only delivery path. Its default minimum zoom is 15, default cap is 5,000 (configurable with `ATLAS_PARCEL_MIN_ZOOM` and `ATLAS_PARCEL_CAP`, with the latter bounded to 1–5,000), and width/height are bounded to 0.1 degrees. A capped response is `state: partial`, `coverage: partial`, `reason: feature_limit`; returned features are spatially ordered, not evidence of complete coverage. Duplicate PNUs are omitted and reported as `identity_conflict`. Features retain PNU, edition, address and original source geometry area, but omit membership and raw analytical attributes. `geometry_role: display_only` prohibits using the output geometry for area, overlap, official membership, legal or Finance/Decision analysis. At zoom 15–16 the PostGIS display path removes only exactly repeated vertices; no boundary-displacing simplification is asserted. Detailed lookup, candidate outlines and reference intersections continue to use source geometry and their existing evidence contracts. Database errors do not establish coverage.

`GET /api/atlas/parcels?bbox=west,south,east,north&zoom=...` returns active-edition parcel geometry, source editions and coverage; missing inventory and excessive results remain unavailable or zoom-required. For `state: zoom_in_required`, `reason` is `insufficient_zoom` when below `min_zoom` and `feature_limit` when the result exceeds the configured cap; older clients may continue using the unchanged state. `GET /api/atlas/candidate-outlines` returns reference candidate polygons, not an approved project boundary. `GET /api/atlas/address-search?q=...` returns lot matches or road-address candidates; the explicit `pnu` query resolves a selected candidate against the active inventory. Road-address searches accept optional `page` (default `1`), with one official request and up to 20 candidates per page. Successful road searches include `pagination` with `page`, `page_size`, `total_count` and `has_next`. An empty first page is `unmatched`, an exhausted subsequent page is `address_page_exhausted`, and the official search-range limit is `address_search_limit`. Upstream failures keep the existing failure states. `GET /api/atlas/parcel-details?pnu=...&edition=...` rejects a stale edition and returns map-derived area and fail-closed designation groups. No legal applicability or official area is asserted. Data are restricted to configured editions and the active inventory. The frontend validates response identity and discards superseded requests.

### Atlas project map locations

`GET /api/atlas/projects` returns display-only navigation points for the pinned national catalog, with the parcel edition, PNU, derivation basis and source edition recorded in `location`. The point is computed on the active parcel surface and rendered in EPSG:4326. A unique Seoul workbook name and district match or an explicit lot expression in a catalog name can supply a representative parcel address. A linked recorded parcel supplies a reference point. The catalog record's own coordinates, geometry and legal site area remain null. Missing or ambiguous address matches do not remove records from catalog search or project review. Location resolution uses the existing PostGIS address index without network geocoding. The response is partial if optional R8 records cannot be read.

The separate `boundaries` array identifies retained R8 reference observations by catalog record, source edition and reference key. It can include projects without navigation points. The response does not deliver archived source polygons or claim a verified redevelopment boundary. Reference evidence does not establish official parcel membership or a legal development area.

### Atlas Site–parcel evidence

- Parcel viewport and address-resolution features, candidate outlines, and active-edition parcel details carry additive `membership` data. The existing `site_id` is the dated registered-candidate reference crosswalk. The redevelopment overlay's `linked_site_id` remains a separate reference link and is null when its source has no independently established link.
- `GET /api/atlas/membership` accepts one or more of `site_id`, nationwide `pnu`, and `source_version` as exact filters. It reads evidence without using the parcel inventory. An evidence-only request cannot establish the active parcel edition. An unknown record is `state: missing` with an empty array. Malformed requests return 400.
- `GET /api/atlas/candidate-outlines` without parameters retains the legacy registered-candidate footprint. Its optional `site_id` selects evidence-linked PNUs, returns geometry only where the active inventory has that PNU, and echoes `queried_site_id` plus the geometry-independent lookup. The geometry response still returns 503 when the configured parcel inventory is unavailable. Successful viewport and outline responses carry `inventory_mode` (`postgis`, `file`, or explicit test-only `synthetic`).
- Each lookup returns `state` (`available`, `incomplete`, `missing`, `invalid`, `unavailable`), `mode` (`recorded`, `synthetic`, or null), and `relationships`. Each relationship identifies its Site, PNU and source version, with source kind, digest, version and URL when available. PNU identity, positive-area reference overlap, explicit schedule listing, independent official boundary evidence, derived official membership, and complete same-version parcel set each have a `status` and `reason`. An untaken or blocked check and an unavailable source are distinct from a failed check.
- Recorded summaries validate pinned report bytes and lineage. Archived source digests identify recorded inputs whose private bytes are outside this service. The R8-C archive SHA and report digest identify the Guwol source row and blocked checks. Guwol's residential table is partial. Daeheung's disjoint reference result carries no official exclusion decision. A historical PNU match never substitutes for matching the active cadastral edition. Synthetic positives are fixture-mode contract evidence only.


VWorld WMS, WFS and parcel designation requests read `v_world_api`. `VWORLD_DOMAIN` defaults to `http://localhost`. Missing credentials and provider failures do not imply a negative designation. Consumers: Atlas map and reference preview; integration owner: Review UI / I1.

Atlas reference imagery is optional. `GET /api/atlas/reference-tile-status` exposes only whether the server flag and a credential are present. `GET /api/atlas/reference-tiles/{base|zoning}/{z}/{x}/{y}.png` serves bounded VWorld WMTS Base (7–18) or VWorld WMS `lt_c_uq111` (12–18). Tiles require the regular Origin and Alpha checks, use a fixed source and CRS, and are sent with `Cache-Control: no-store`. Upstream failures return a sanitized 503. The internal WFS and WMS preview routes retain their existing access boundary.

The planning panel reads the active PostGIS planning edition. The map displays nationwide city/province boundaries below zoom 11, with zoning enabled from zoom 7. At zoom 11–12 it displays zoning and municipality/district boundaries, and at zoom 13–15 it displays enabled planning layers and neighborhood boundaries. Administrative boundaries are hidden at zoom 16 and above. Parcels appear at 14 (ordinary parcel selection at 15), and buildings at 15 when enabled; the non-map building endpoint retains its zoom 16 minimum. Ordinary project names appear from zoom 14, while selected project names can appear from zoom 7.

`GET /api/atlas/planning?view=map&bbox=west,south,east,north&layer=...&zoom=...` accepts a zoom from 7 through 24. The server clips viewport geometry and simplifies in EPSG:5186. For zoning (`LT_C_UQ111`), the 7, 11, 13, and 15 scale bands use 500 m, 100 m, 8 m, and 1 m respectively; other planning layers retain 200 m, 65 m, 8 m, and 1 m for the same bands. Zoom 17+ uses clipped source detail. Zoning below 15 groups polygon members into GeoJSON GeometryCollections by classification and source geometry status. Scale-specific results carry `visualization_only: true`. Original source geometries remain available to parcel intersection and analytical queries. Each map layer is bounded by 2,000 features and 3 MB of geometry JSON. Source edition, repaired geometry status, partial coverage and truncation remain explicit.

The display-parcels, administrative-boundaries, redevelopment-boundaries, and project marker responses and the map projections of buildings and planning negotiate gzip with the requesting browser. Feature identities, source editions, partial flags and geometry semantics are identical to the uncompressed responses.

### 로컬 AL_D002 공간 인덱스

`ATLAS_PARCEL_INDEX`는 `parcels-11.sqlite`와 `parcels-41.sqlite`가 있는 디렉터리입니다. 지적 뷰포트, 주소·PNU, 필지 상세, 후보 참고 윤곽은 기존 API를 사용합니다. 뷰포트는 읽기 전용 RTree 후보를 EPSG:4326으로 변환해 실제 교차를 검사합니다. `map_area_m2`는 EPSG:5186 원천 도형 면적입니다. 공식 지적면적은 별도 필드이며 기준일 미제공 시 `reference_date: null`을 유지합니다. 주소 응답의 내부 DBF 행은 서버 인벤토리에만 보관합니다. 기존 zoom gate와 응답 상한을 유지합니다.

### AL_D010 buildings

`GET /api/atlas/buildings?bbox=west,south,east,north&zoom=...` returns a GeoJSON FeatureCollection. Each building feature has its own `building_id` (source stem and record number), nullable source A1 `source_id`, nullable A2 `pnu`, nullable source `a8` and `a9`, product-defined `category`, and `source_edition`. A1's official identity semantics and A2's relationship to independent cadastral geometry are unverified. Geometry and attributes come from the same AL_D010 record. Categories `detached`, `multifamily`, `neighborhood`, `education`, `office`, and `industrial` are display groups rather than an official codebook; missing code, missing name, and unmapped codes remain `unknown`.

`POST /api/atlas/spatial-summary` accepts `{"pnus":[...]}` with 1–1000 valid 19-digit PNUs and requires the PostgreSQL source. The equivalent GET accepts repeated `pnu` parameters. Duplicate PNU inputs are deduplicated. It returns requested and found parcel counts, missing PNUs, and the sum of observed parcel geometry areas only when every requested area is available and the selection contains no duplicate normalized geometry. Conflicting PNUs are reported in `duplicate_geometry_pnus`. It also returns mapped building geometry counts, full geometry footprint area and display-category counts. `building_state` distinguishes partial observation, an unavailable building source, and selections with no matching parcels. Building counts and area are null when there is no selected parcel with a building edition or the building source is unavailable. `parcel_coverage`, `missing_building_regions`, `parcel_sources`, and `building_sources` report selected coverage and the editions used. Spatial Studio retains edition and parcel identifiers when a user explicitly copies a complete selected area to a scenario assumption. Each building source row is counted once if its interior overlaps any selected parcel with positive area; a boundary touch alone is excluded. This aggregation is independent of viewport limits. It is not a registered-entity count or official building area; source coverage and excluded invalid geometries remain limitations. Invalid selection returns 400; unavailable source returns 503.

Spatial Studio uses the existing X1 `edit` command to atomically publish the development plan and corresponding sale quantity rows. `areas.assumed_bcr_percent` and `building_footprint_m2` are mutually exclusive, as are `assumed_far_percent` and `assumed_far_gfa_m2`. Ratios require an explicit site area. Users can copy the selected parcel area sum into the site-area draft as an assumption. This action does not apply the draft or establish official project area or membership. An explicit FAR area can leave a separately reported unallocated balance and cannot be smaller than known components. `assumed_total_gfa_m2` must agree with a complete area partition. Edited product rows can request C1 derivation of supply and contract areas from their explicit components using `derive_areas: true`. Product rows represent general-sale products. Member (including reserved) and rental allocations are explicit plan totals. Edited split price distributions and changed product area assumptions require re-entry of a sale price. An existing compatible single unit price can be reused as an assumption on quantity changes. An explicit construction total retains priority under the existing mutually exclusive Finance pricing contract. Quantity edits invalidate the current result and use the existing history and Undo contract.

`POST /api/atlas/buildinghub` accepts `{"pnus":[...],"operation":"register_title","refresh":false}` for one to five exact PNUs. The default operation is `register_title`; callers may explicitly select `register_recap`, `register_floor`, `housing_approval`, `housing_building`, `building_permit` or `permit_building`. The backend uses `DATA_GO_KR_SERVICE_KEY` / `_FILE`, never returns the key, and fetches at most two 20-row pages per PNU and operation. Results contain page outcomes, pagination/completeness, conflicting identifiers, retrieval timestamps, source hashes and individual normalized records. Matching is exact PNU; off-parcel records are excluded and make coverage partial. Floors are source records, not a physical floor count; explicit title floor-count fields are retained. Register building age is derived only from a valid nonfuture use-approval date and labeled with the calculation date. Permit/approval records are separate from existing-building observations; different record grains are not summed. Existing DB registry observations, if available, are returned separately with their snapshot and their reduced historical field coverage; `recorded_evidence_state` identifies availability or truncation. The process-memory cache holds up to 256 queries, with 24-hour complete and 60-second partial/failure entries; refresh is explicit and repeated refreshes within 30 seconds reuse the entry. Cache entries are not durable across restarts. An external error does not prevent the independent spatial-summary request.

The response has `state` (`ok`, `partial`, `unavailable`, `query_failed`, or `zoom_in_required`), `coverage` (`unknown` or `partial`), `source_editions`, and `partial_reasons` (`index_incomplete`, `feature_limit`, `invalid_geometries_skipped`, or `index_unavailable`). Zoom below 16, or a viewport wider or taller than 0.1 degrees, requests further zoom; at most 3,000 exact-intersection features are returned. `ok` does not establish complete geographic coverage. The configured index is optional and read-only; missing data is `unavailable`, not an empty verified result. Invalid features are skipped with a partial warning. No local path is returned. Consumers validate the response and ignore superseded viewport requests.

The source PRJ WKT is used directly with `always_xy` to transform to WGS84; automatic pyproj EPSG identification has not matched the embedded 5186 declaration exactly. Source geometry alignment and edition applicability require independent validation. These polygons and use labels do not establish legal applicability or development capacity.

Atlas building and planning layer clients may request `view=map` to receive display attributes only. Building identity and planning provider identity, label, code, edition and geometry quality are included where present. Layer-level source metadata and response states remain available. Requests without `view` retain the full properties; other values return 400.

### GET /api/atlas/catalog

PostgreSQL discovery clients may pass `location_priority=1` to rank located records before all other records across the selected editions, before pagination. Ties use source row and edition ID, not national-source priority. The existing location evidence set (including confirmed regional aliases) is calculated once per request and shared by filtering, ranking and the returned `location_state`. Incomplete evidence leaves nonlocated records `unknown`, not `unlocated`. Coordinates and map navigation remain in the separate projects contract. Other callers retain their existing order. Discovery searches narrow national location work using the existing catalog search predicates; a location-filtered result needs only the stable tie-break order. Viewport-only lists reuse the existing projects result.

조회는 PostgreSQL 전용이다. `URF_SOURCE_GEO_MODE`가 `postgres`가 아니거나 DB에 접근할 수 없으면 CSV 등 파일로 대신 답하지 않고 `503 catalog_unavailable`을 반환한다(#247). 아래의 R6 원본 설명은 DB에 적재된 판본의 의미를 말한다.

PostgreSQL에서 `edition`을 생략하면 활성 전국 판본과 활성 지역 판본을 하나의 논리적 질의 범위로 통합 조회하며, 확인된 동일 사업(`confirmed_identity_only`이면서 현재 활성 전국 판본에 대상 행이 존재하는 별칭)만 중복 제거하고 전국 정규 ID를 유지한 채 `regional_catalog_id`(및 다대일 별칭이 있을 때 전체 목록 `regional_catalog_ids`)를 연결한다. 통합 질의에서 `q` 검색은 연결된 모든 지역 별칭의 시도·시군구·사업명도 함께 검색한다. 반면 기존 명시적 단일 지역 판본 질의(`edition=regional` 또는 단일 `urf:regional-catalog:<sha>`)는 하위 호환성을 위해 전국 판본을 함께 조회하지 않고 해당 판본 메타데이터의 모든 `aliases`를 지역 목록에서 제외한다(확인된 별칭은 `/api/review/project-source?catalog_id=...`로 직접 열람 가능). 쉼표로 구분된 `<national>,<regional>`은 통합 페이지네이션·지도 연동을 위한 고정 판본 조합을 조회하며, 통합 응답은 `sources`와 `editions`로 허용 판본 집합을 선언한다.
같은 `edition`(또는 통합 `editions` 조합)을 `GET /api/atlas/projects`에 전달하면 동일한 판본 조합의 지도 위치(전국 위치 우선, 전국 위치 부재 시 확인된 지역 대표점 보완)를 반환한다.
대표점의 PNU는 Spatial 조회의 선택 대상으로 사용할 수 있으며 별도의 활성 필지 판본에서 집계한다.
확인된 동일 사업은 지역 목록에서 중복을 제거하고 지역 대표점에는 기존 전국 ID를 유지한다.

Read-only R6 MOLIT 15160169 historical snapshot search. Optional single parameters `q` (substring in name/province/city), `province`, `city`, `type`, `stage` (exact source values), `stage_groups` (comma-separated construction-opportunity lifecycle category IDs such as `before_designation`, `zone_designated`, `committee`, `association`, `trustee_or_public`, `project_approval`, `management_disposal`, `under_construction`, `completed`, `other`), `location` (`located`, `unlocated`, `unknown`; when supplied, each returned record also includes `location_state`), `review` (`eligible`, `catalog`, `unavailable`, `unknown`), `eligible_ids` (comma-separated catalog IDs, max 100 / 10,000 chars — client-supplied workspace UI filtering hint only, never an authoritative authorization or review-eligibility decision; all session/evidence/finance endpoints enforce server-side authorization independently), `check_ids` (comma-separated catalog IDs, max 100 / 10,000 chars for authoritative membership evaluation, returning `matched_check_ids`), `page` (1-based) and `page_size` (1–100, default 20). The response `atlas-r6-catalog-v1` includes `state` (`ready`, `empty`, or `stale`), source URL, SHA-256, reference and retrieval dates, total snapshot and filtered counts, pagination, and source-row keyed records. `stale` means more than 365 days after the reference date; it does not establish currency before then. Invalid queries return 400; unavailable or integrity-invalid snapshots return 503. Raw fields preserve recorded zeros and missing tokens; normalized `households` is null for missing and 0 for recorded zero. `confirmed_identity_only` is a dated, bounded identity review, not verified geometry or legal status. PNU, coordinates, geometry and legal area remain null, and legal verdict remains `needs_expert`. Records cannot create or select a finance Site.

With `include_filters=1`, the same response includes `filter_options` with sorted string arrays `provinces`, `types`, and `stages`, normalized `stage_groups` (`{id, label}` ordered by project lifecycle for contracting relevance while keeping raw source values in records), and `cities` entries containing `province` and `name`. These choices use the full response snapshot, irrespective of search results and page. Leading and trailing whitespace and recognized missing values are removed. An empty `province` on a city entry denotes missing parent provenance. Omit the parameter or pass `0` to retain the existing response fields. Other values return 400.

Source & Geo PostgreSQL reads share up to four connections per process. Checkout waits at most two seconds when all slots are in use. New connections retain the five-second connection timeout and use read-only transactions, a 15-second statement timeout, a three-second lock timeout, and a 20-second idle transaction timeout. Reads are rolled back between borrowers. A failed connection is discarded and a later request can establish a replacement. Existing endpoint-specific unavailable responses apply during saturation or an outage.

### GET /api/atlas/redevelopment-boundaries

Accepts `bbox` in west,south,east,north order and `zoom`. In PostgreSQL mode reads only observed `vworld-ned:targeted` reference polygons from `geo.spatial_references` using the spatial index, capped at 100 features and a bounded response size; no external request. An optional `point=lon,lat` inside the viewport returns a single candidate boundary ID and version only when exactly one stored geometry intersects and the result is not truncated. Multiple versions or hits remain ambiguous. Empty results are not proof of absence; coverage remains unknown. The stored response supplies `dataset_edition` (digest of observed targeted snapshot IDs) and `window_exhaustive` (no truncation of the stored window only) for the existing short-lived spatial cache. In file mode, queries VWorld NED `dt_d027,dt_d028,dt_d029` with latitude-first BBOX and validates longitude-first GeoJSON polygon coordinates. Returns `ok`, `partial`, `zoom_in_required`, `unavailable`, or `query_failed`; `coverage` and `reference_date` remain unknown. Invalid geometry is omitted and feature-cap truncation is marked partial. Credentials remain server-side. All live `linked_site_id` values remain null: linking requires an independently verified source-ID crosswalk, never name, parcel, or proximity. These are reference boundaries; edition, legal applicability and display/redistribution terms are unverified.


### GET /api/atlas/project-spatial-evidence

Accepts one exact edition-qualified `catalog_id`. The read-only producer resolves the catalog location server-side and queries stored NED observations near that point. No viewport or live provider request is used. Returns the catalog identity and edition, location and parcel edition where available, and independent reference boundary, parcel, zoning and catalog jurisdiction observations. A single observed boundary version provides its ID, version, provenance and projected reference area. Ambiguous, empty, unavailable and invalid boundary outcomes remain distinct; zoning falls back to the representative parcel or point. An empty intersection applies only to stored observations. Parcel counts include only observed positive-area intersections, and the area sum is neither a union area nor legal site area. Source editions, coverage, partial states and limitations apply to each result. An unavailable parcel or zoning query leaves other observations intact. Invalid input returns 400; unavailable evidence is represented in the response state.
`planning` returns zoning, landscape district, height district and district-unit-plan observations from one scoped query. It includes layer classifications, matches with relationship and geometry quality, plan edition, source and coverage. Polygon classifications exclude touch-only results. `zoning` remains the compact projection of the zoning layer. Regulatory review reuses the planning output without requiring parcel quantity aggregation. Separately bound official schedule parcels keep their own scope; identical representative parcel and schedule queries reuse the same planning observations.

### Atlas reference-boundary parcel intersections

`GET /api/atlas/reference-intersections` accepts either `site_id` alone or the displayed `boundary_id`, `source_version`, `bbox`, and `zoom`. The viewport form re-reads the exact NED object using the boundary adapter for the configured mode (stored targeted observations in PostgreSQL mode, live NED in file mode). PostgreSQL filters by boundary ID and requested version before the viewport result cap. If only a different stored version exists, the API reports `version_conflict`. An explicit intersection lookup for an object absent from otherwise available targeted storage may use the legacy live adapter; ordinary map requests never do. The reviewed Site path retains its provider date checks. Names, proximity and overlap do not assign a Site ID. The Site form has one explicit R8-supported provisional crosswalk for Guwol 3-dong, checked against the stable layer/object/management keys and archived provider version fields. Other Site IDs return `unbound`.

- NED responses include the endpoint, HTTP status, capture time, SHA-256, CRS and valid/invalid feature counts when available. The object version digest identifies the supplied polygon and provider edition fields. The local harness labels replayed responses `recorded`; the provider adapter labels a new response `live`. A response only covers the queried viewport.
- The existing cadastral inventory is queried for the **full reference polygon envelope** with a bounded result count. Only validated positive-area intersections are drawable features. `intersections` independently reports positive area, boundary touching, disjoint, and invalid parcel results with EPSG:5179 area and parcel ratio. Repeated data with identical inputs produce a sorted `candidate_pnus` set and digest.
- Cadastral edition conflicts, incomplete coverage, invalid rows, and provider partial responses prevent an `ok` coverage state. A capped parcel result returns `parcel_limit` without publishing an arbitrary subset. Provider failure, inventory failure, version conflict, and unbound selection are separate states. A recorded residential-only extract keeps coverage `unknown`.
- Returned features retain independent `membership` evidence for their cadastral edition. Geometry observation always has `official_membership_verified: false`. A provisional Guwol comparison reports matching, missing, extra and partially intersecting PNUs against the 37 residential rows, with both published areas. Its comparison cannot verify nonresidential parcels or whole-site membership.

## D11 disclosure evidence (read only)

Expected request: `GET /api/review/contract-disclosures?corp_code=00164478&start=20250101&end=20251231`.
The query identifies one company and date range, not a Site or contract match. The
response binds the same query and contains independent disclosure records. For a
successfully parsed public disclosure, `disclosed_amount_krw` is the disclosed
numeric table value as a decimal string, `amount_access` is `public`, and
`public_disclosure_url` is the official DART receipt viewer for the validated
14-digit receipt number. `document_access` is `public_disclosure`; neither raw
ZIP/XML nor a signed contract or signed-contract URL is served. The original
signed contract remains `missing_evidence`; publication of the disclosure is not
proof that a signed contract is attached or available. Unsupported documents keep
an explicit state without a manufactured value or URL.

In `d11-disclosure-3`, `attributable_amount_krw` is the same decimal string as
`disclosed_amount_krw` when the current contract notes explicitly identify that
value as the reporting contractor's share. `contractor_share_evidence` contains
the supporting excerpt from that receipt, with whitespace normalized.
`participation_ratio` is a decimal fraction string in `(0, 1]` (`0.51` means
51%) or null. Multiple work packages with different ratios and statements of
attribution without a single stated percentage keep the ratio null.
`total_amount_krw` and `contract_scope` remain null. The parser does not
calculate a total from an amount and a ratio or convert foreign currency.

Explicit `VAT`, `부가가치세`, or `부가세` with `제외`/`별도` means excluded and
`포함` means included. The parser uses the current amount table and leaves
absent, uncertain, negated, or conflicting evidence unclassified. Contract
date accepts `계약(수주)일` and `계약(수주)일자` in that table.

Corrections and initial disclosures are independent records.
`amendment_original_date` retains the related submission date printed in the
correction. `amendment_receipt_no` is the verified preceding related receipt
and may point to an intermediate correction. The lookup requires a unique
eligible dated entry in the official DART disclosure-family selector on a page
that identifies the current receipt as selected. A lookup failure, ambiguous
match, or unsupported relationship leaves the link null and keeps the amount
available. Each eligible correction adds at most one bounded keyless request,
with a three-second timeout and the existing byte cap. Evidence includes source,
receipt, retrieval time, parser version, and original disclosure SHA-256.
`unavailable_reasons` reports field-level gaps and drops the related reason
when attributable amount, percentage, or predecessor verification succeeds.

The company search additionally exposes `site_review`. Optionally supply both
`session_id` and `event_version` on the same GET to associate the search with a
Review session. An event change during the read returns 409. The search without
a session exposes Recorded catalog candidates and their snapshot.

Each assessment identifies its source receipt, project and contracting party.
Bindings carry the Site ID, Site version, catalog snapshot, reason, source
references and reference date when available. A bounded project-name signal
produces a candidate. Reviewed identity or rejection requires evidence pinned
to the Site version, catalog snapshot, receipt and document SHA-256. Multiple
plausible matches are ambiguous unless one has a unique verified relationship.

`site_review.f05` projects the current session's existing DEV1 construction
economic total, accounting basis and input fingerprint. An assumed value is
labeled as such. `site_review.assessments[].comparison` applies to one receipt.
It requires verified identity, version, scope, whole amount, VAT, period, cost
responsibility, coverage without duplicate costs and current Site snapshot.
Reviewed financial scope evidence is pinned to the DEV1 input fingerprint as
well as the reviewed binding. Comparisons use decimal text and percentage
rounding to six decimal places. A zero or missing F05 blocks the calculation.
Each check reports verified, unresolved or conflicting evidence and each
assessment exposes its own blocking reasons. The company-level `comparison`
field stays null because the search can return multiple contracts.
The server reads `DART_API_KEY` from its environment; `tools/team_review.py`
forwards the optional key. Searches are bounded to three pages and ten documents.
The API returns sanitized failures, no credentials, and `truncated` on partial
results. The official [OpenDART terms](https://opendart.fss.or.kr/intro/terms.do)
prohibit sharing authentication keys and set request limits; they do not establish
that every signed contract is public or grant blanket rights to all third-party
material. The [OpenDART introduction](https://opendart.fss.or.kr/intro/main.do)
describes use of public disclosure originals through the API.

## P32 시장 근거

Review UI는 검토된 Site의 로컬 시장 근거 스냅샷을 읽는 `GET /api/p32/market-evidence?site=<site_key>`도 제공한다. 계약과 운영 설정은 [P32 시장 근거 백엔드](../market_intelligence/README.md)를 참조한다.

### Geographic market evidence

`GET /api/p32/geographic-market` reads pinned DB-L4 market editions independently of the reviewed-site P32 snapshot. Pass `point=longitude,latitude`, a comma-separated `pnus` selection of up to 50 parcels, or a Korean `region` name. The optional region identifies administrative supply and occupancy scope; it adds no project coordinate. Distance is EPSG:5186 metres from each transaction's reported lot surface point to the input point or nearest selected parcel geometry. Nearby cadastral parcels identify districts to check against captured MOLIT district-month page coverage. An incomplete parcel selection does not produce a distance summary. Administrative reads can include records without a parcel match.

The endpoint reuses P32 period, radius, exclusive-area and age filters and price distributions. It reads apartment sales by transaction category (`deal=brokered|direct`), excludes cancellations and indistinguishable public rows from calculated prices, and retains edition-scoped page and row identifiers. Price distributions use KRW per exclusive square metre. REB attributes are supplemental to a unique lot, name, road and approval-year match. Sparse samples retain individual observations. Region-scoped supply announcement and occupancy pages have independent date filters (`announced_from/to`, `move_from/to`) and separate semantics. Housing models and published competition rows link by announcement keys. Unique reported-address cadastral matches can carry a reference distance. Each source carries its own edition, and unsupported, partial, empty and unavailable data have distinct response states.

The existing session market-price preview/apply endpoint also accepts a geographic assumption intent. The intent binds `market_query`, `sample_version`, `observation_id`, a target `row_id`, user-entered `price_krw`, scenario ID, session event version and revision. The server re-reads the selected observation at preview and application. The separate confirmation writes a user assumption and its provenance through the existing scenario edit, calculation invalidation and Undo path. The reviewed P32 approval-based path retains its approval and identity conditions.

Adopted market-price provenance is kept per price row. `request.p32_price_adoptions` maps each `row_id` to its adoption record (the full candidate, including `row_id`); adopting a second row adds its record and leaves the first intact. The singular `request.p32_price_adoption` stays as the most recent adoption for compatibility and is present only while that row's provenance is still valid; a stored request that only has the singular key is read as a one-row map. An ordinary edit drops a row's provenance only when that row, the `plan.products` entries of that row's `type_id`, or the `scenario_id` changed; other rows keep theirs. `general_sale.source_ref` returns from `user-market-assumption` to `user-input-general-sale` only when no market-assumption record survives. Provenance keys sent by a client in an edit are ignored; only the server-owned adoption command writes them, and they are excluded from the DEV1 model input and its binding (the session `input_hash` still covers the whole request). Undo restores the previous request, including these keys. Remaining limits, unchanged here: the recorded rebind reads the first or single price row only. Risk varies the row named by `row_id` or, without one, the first row (#299; see FS2 Risk above).

Multi-floor housing types and the two adoption paths are asymmetric. The geographic assumption path adopts the one row named by `row_id` when the housing type has exactly one `general_sale` product, every price row of that `type_id` has a positive integer `units`, and those units sum to the product units; rows of other `type_id`s are not counted. Only the named row's `price_krw` and provenance change; the type's other floor rows keep their prices, units, labels and `p32_price_adoptions` records, and the observation is never propagated to them. Any other split, including an unconfirmed (`null`) floor row, returns `finance_target_row_unverified`. The reviewed approval path (`adoption.py`) still requires exactly one price row for the approved housing type whose units equal the product units, because whether an approval covers a whole housing type or one floor row is a pending policy decision.

### 저장본 복원 명령과 근거 재검증 (#317, 명령·필드 추가)

`POST /api/x1/sessions/{id}/commands`는 `{"operation":"restore","operation_id","revision","request"}`를 받는다. 탭에 보관한 검토를 새 세션에 다시 열 때(Review 복원, A/B 비교의 기준안 세션) 쓰며, `edit`와 같은 규칙(사업지·계획 식별 고정, 판본 증가, Undo 이력, revision +1)을 따른다. 차이는 저장 입력에 든 근거를 서버가 대상별로 다시 확인한다는 점이다. 클라이언트가 보낸 근거를 그대로 믿는 경로는 없다.

- PF(`opening_debt`, `loan_limit`, `interest_rate`, `pf_maturity_adoption`)는 계산 전 재검증과 같은 대상 판정으로 관측을 다시 읽는다. 통과하면 근거째 남긴다. 실패하거나 조회할 수 없으면 값은 두고 `source_ref`를 떼어 `status=assumed`, note `저장본 복원 · 근거 재검증 실패 · 미확인`으로 바꾼다. 만기는 `pf_maturity_adoption`만 빼고 만기 월은 둔다.
- 승인 시장가격(`p32_price_adoptions`와 단수 호환 키)은 행마다 채택 때 만든 근거 항목을 현재 스냅샷·승인·현재 세션으로 다시 만들어 하나씩 대조하고, 모두 같을 때만 남긴다. 대조 항목은 스냅샷 판본, 승인(표본 판본·승인 참조·방식·가격·주택형·전용면적), 저장 필터로 다시 계산한 표본(표본 판본·계약 기간·필터·단지 수·거래 수·목표 중앙값), 세션 ID·이벤트를 뺀 사업지 연결, 대상 행과 그 가격이다. 알 수 없는 키가 있으면 확인하지 않는다. 다시 만들 수 없는 항목은 채택 직전 가격(`previous_price_krw`)과 `operation_id`뿐이다. 지도 기반 시장 관측 가정(`user_assumption_with_market_observation`)은 저장본에 조회 조건이 없어 다시 확인할 수 없으므로 근거를 빼고 미확인으로 보고한다. 남은 시장 가정 채택이 없으면 `general_sale.source_ref`의 `user-market-assumption`은 `edit`와 같이 `user-input-general-sale`로 돌아간다.
- 응답 view의 `restore_verification`은 복원으로 연 세션에만 있다. `{revision, items:[{kind:'pf'|'market_price', target:'opening_debt'|'loan_limit'|'interest_rate'|'maturity'|'price_row', row_id, state:'verified'|'unverified', reason}]}`이며 복원 시점의 판정 기록이다. 이후 입력을 고쳐도 지우지 않는다. 근거가 없는 저장본은 `items: []`다.
- 이미 입력을 고친 세션(이력이 있는 세션)에는 422 `restore_requires_new_session`을 반환한다.
- 저장 형식(`version: review-ui-1`)은 바꾸지 않았다. 판본이 없는 이전 저장본은 현재 판본으로 읽는다. 다른 판본 값은 기존 계약(c55a8ca)대로 입력 형식이 맞으면 복원할 수 있고, 프런트는 이를 손상·없음과 구분해 '저장 형식 판본 불일치'로 따로 알린다. 다른 판본이면서 입력 형식도 맞지 않으면 손상이 아니라 판본 불일치로 표시한다(#303).
- 잔여: 근거 저장소에 일시적으로 연결하지 못해도 그 근거는 미확인으로 강등되고, 복원된 입력이 다시 탭에 보관되므로 근거를 다시 채택해야 한다.

P32의 필터·제품 판본 바인딩·명시적 가격 채택 및 오류 계약은 [P32-FS 통합 계약](../market_intelligence/P32_FS_VALIDATION.md)을 참조한다.

## 일반화 스트레스 테스트 API

`POST /api/x1/sessions/{id}/fixed-stress`는 `GET /api/x1/sessions/{id}/risk/baseline`의
현재 baseline 전체를 사용한다. 요청은 정확히 `baseline`, `operation_id`, `terms`를
포함한다. operation_id는 공백이 아닌 최대 128자다.

```json
{
  "baseline": "<GET risk/baseline 전체 객체>",
  "operation_id": "stress-1",
  "terms": {
    "version": "fixed-stress-1",
    "mode": "combined",
    "construction_increase_percent": 10,
    "receipt_delay_months": 3,
    "sales_start": {"general_sale": "2026-11"},
    "streams": ["general_sale"],
    "other_revenues_unaffected": true,
    "financing_fixed": true
  }
}
```

`mode`는 `cost_only`(공사비 단독), `delay_only`(수납 지연 단독), `combined`(복합, 기본값 +10%·3개월) 중 하나를 선택한다. 비활성 충격 파라미터는 `0`이어야 하며(`cost_only`일 때 `receipt_delay_months=0`, `delay_only`일 때 `construction_increase_percent=0`), 기존 레거시 요청(`mode`·수치 필드 생략)도 하위 호환성을 위해 `combined`(+10%·3개월)로 유지된다. `streams`와 `sales_start`는 지연이 활성화된 모드(`delay_only`, `combined`)에서 필수이며, 나머지 수입이 영향을 받지 않고 조달 일정이 고정된다는 명시 확인이 필요하다. 기존 원가·수납·대출 조건, VAT 및 사업 범위는 기준 Run에서 가져온다.

응답은 `contract`, 요청과 같은 `baseline`, `operation_id`, `result`를 포함한다.
`baseline`의 세션·이벤트·Run·binding·source snapshot 및 비교 범위를 현재 화면과
대조하고, 응답 도착 후에도 현재 입력이 같은지 확인한다. 값은 해당 baseline에만
유효하다. 결과의 `run_id`는 baseline, operation 및 변형 결과를 결속한다.

- `calculating`은 같은 요청이 실행 중임을 뜻한다. 같은 요청을 재전송해 확인한다.
- `calculated`는 `baseline`, `stress`, `delta`, `monthly`, `streams`,
  `binding`, `run_id`, `terms`, `assumption_provenance`, `metric_reasons`,
  `limitations`, `unsupported`를 제공한다.
- `not_applicable`은 판매 수납이 0원인 경우다.
- `not_calculable`은 `reason`, `recovery`, `overflow`를 제공한다. 기간 초과 시
  `overflow`는 `stream`, `month`, `amount` 목록이다.
- `error`는 `calculation_failed`와 복구 안내를 제공한다. 새 operation ID로 재시도한다.

예시 응답의 핵심은 다음과 같다.

```json
{"contract":"fixed-stress-1","baseline":"<동일 baseline 객체>","operation_id":"stress-1",
 "result":{"state":"not_calculable","reason":"receipt_horizon_overflow",
           "overflow":[{"stream":"general_sale","month":"2027-04","amount":"600"}],
           "recovery":"Establish a fully specified baseline horizon covering delayed receipts and recalculate."}}
```

계산 성공 예시에서 아래는 요약 일부이며 실제 응답에는 명시한 월별 원장,
계정 배분, 전체 binding과 제한도 포함된다.

```json
{"contract":"fixed-stress-1","baseline":"<동일 baseline 객체>","operation_id":"stress-1",
 "result":{"state":"calculated","reason":null,"overflow":[],"run_id":"<64자 해시>",
           "baseline":{"project_profit":"562","first_shortfall_month":null,
                       "first_shortfall_amount":"0","maximum_cash_deficit":"0"},
           "stress":{"project_profit":"504","first_shortfall_month":"2026-11",
                     "first_shortfall_amount":"112","maximum_cash_deficit":"966"},
           "delta":{"project_profit":"-58","first_shortfall_month":null,
                    "first_shortfall_amount":"112","maximum_cash_deficit":"966"}}}
```
계산 결과의 각 metric map에는 `revenue`, `direct_construction`,
`cost_before_finance`, `project_profit`, `finance_cost`, `interest_paid`,
`first_shortfall_month`, `first_shortfall_amount`, `maximum_cash_deficit`,
`peak_debt_before_repayment`, `closing_cash`, `closing_debt`,
`maturity_unpaid_months`가 있다. 금액은 부호 있는 원화 정수의 10진 문자열이다.
부분 회계 범위의 사업이익은 null이며 `metric_reasons.project_profit`은
`partial_coverage`다. 최초 부족이 없으면 월은 null이고 금액은 "0"이다.
월과 월 배열은 YYYY-MM 문자열이다. delta는 복합−기준이며 월 및 배열에는 null이다.
`monthly`의 baseline/stress 배열은 월·월초 현금/차입·수납·지급·사업/금융/출자
현금흐름·기말 현금/차입·부족·이자·수수료·인출·상환·출자·분배·만기 미상환을
담는다. `streams`는 계정별 side, 인식 총액, 기간 내 현금 총액, 월별 배분을
제공한다. 월별 원장과 계정 금액도 문자열이며 `maturity_unpaid`는 불리언이다.
PF 적격성·실제 조달 한도·트랜치는 `unsupported`의 null과 reason으로 표시한다.

동일 baseline·operation ID·terms의 완료 응답은 재생되며 실행 중 재시도는
`calculating`을 반환한다. 동일 ID에 다른 요청은 409 `operation_id_conflict`다.
편집·Undo·재계산 및 기타 세션 이벤트는 결과를 무효화하고 이전 baseline은
409 `risk_baseline_changed`다. 다른 사업의 baseline은 거부된다. 실패한 실행은
같은 ID로 재생되므로 재실행 시 새 ID를 사용한다. 저장은 프로세스 내이며
서버 재시작 후 재계산해야 한다.

주요 비계산 reason은 `stress_confirmation_required`,
`stress_dependencies_unconfirmed`, `no_eligible_sales_cash`,
`shared_weights_cannot_isolate_stream`, `sale_start_or_link_unverified`,
`receipts_before_sales_start`, `receipt_horizon_overflow`,
`sale_start_horizon_overflow`, `shared_weight_tail_not_zero`,
`rate_precision_unrepresentable`, `calendar_overflow`,
`invalid_stress_input`, `blocked_missing_inputs`다. 비용 단가의 정확한 표현 범위를
넘거나 혼합 판매의 일부만 지연하는 경우 명시 거부한다. DEV1의 일반분양 정확 원장
override는 현재 X1 세션 계약 및 결속에서 전달하지 않으므로 자동 재분류하지 않는다.
분석기간 연장과 차입·상환 변경을 자동으로 수행하지 않는다.

### Task B 화면 연동 및 Task C 인계

Finance의 확인 입력은 스트레스 요청에만 사용하고 기준 Run을 변경하지 않는다.
`App`의 단일 `useFixedStress` 상태를 Finance와 Decision에 전달한다.
세션·이벤트·요청 순서·원천·mapping·결과 binding이 바뀌거나 편집 초안/작업
진행 중이면 결과를 숨긴다. 전달된 baseline과 operation ID, 원천 및 binding,
기간과 계정 배분 길이, 정수 문자열 delta를 검사한 후 표시한다. 네트워크 오류
등 완료 여부가 모호할 때는 같은 operation ID로 확인하고, 확정된 계산 실패는
새 operation ID로 재시도한다. 결과 금액은 문자열로 포맷하고 Number로 변환하지 않는다.

`frontend/tests/fixed-stress.test.ts`는 X1 loopback HTTP, 응답 검증, 큰 정수,
공유 화면 렌더링, 보류·재생·중복 요청, 지연 응답 무효화 및 후속 실행을 확인한다.
Task C는 실제 1440px 화면에서 시작월·대상 입력, Finance↔Decision 전환, 편집·Undo·
사업 전환 중 지연 응답, 분석기간 초과와 재시도, 정확한 원 단위 화면 및 접근성을
확인한다. Task A의 실패 재시도 HTTP 검증도 Task C에서 수행한다. 선택적 혼합 판매와
단가 정밀도 초과는 현재 미지원으로 표시한다.

### Task C 수락 및 I1/I2 인계

가정의 확인 주체는 인증된 개인 식별이 아닌 현재 세션 사용자이며, 서버가 생성한
UTC 확인 시각·가정 버전·기준 입력 hash를 결과에 기록한다. 기준 Run이 바뀌면
대상·시작월·다른 수입·고정 조달 확인을 초기화한다. 가정 편집 중에는 기존 결과가
마지막으로 확인한 가정의 결과임을 표시한다. 실행 중 같은 operation의 확인 요청을
허용하고 늦게 도착한 보류 응답은 완료 결과를 덮어쓰지 않는다.

| 원래 수락 항목 | 판정 | 근거 |
| --- | --- | --- |
| 동일 Site/Plan·가정의 결합 재계산과 기준 보존 | 충족 | 독립 유리수 oracle 기준·단일·복합 및 전체 월별 원장, 1440px 실제 요청과 기준 불변 |
| 직접 공사비 기준·반올림·수납 금액 보존 | 충족 | 단가/명시 총액, 원 단위 경계 및 계정 배분 대조 |
| 선택한 혼합 판매 일부만 지연 | 승인 범위에서 미지원 | X1 정확 수납 원장 결속 부재. 실제 화면에서 사유를 표시하고 결과를 내지 않음 |
| C1 정밀도 범위를 초과한 단가 | 승인 범위에서 미지원 | 단가를 임의 반올림하지 않고 화면에서 사유 표시 |
| 결과·차이·부족월/금액·차입·금융비 및 출처 | 충족 | Finance/Decision 동일 Run 및 원장, 큰 정수 문자열 확인. 실제 PF 적격·트랜치는 null |
| 편집·Undo·Run 교체·프로젝트 전환 및 지연 응답 | 충족 | 실제 화면 편집/Undo/재계산/제안 전환 및 지연 응답 차단, HTTP 중 기준 변경 409 |
| 기간 초과·0 판매·부분 회계·오류/재시도 | 충족 | 실제 화면의 구체적 거부/이연 금액, 부분 사업이익 null, HTTP 실패 재생 및 새 ID 복구 |
| Finance↔Decision 전환과 동일 결과 | 충족 | 실제 화면 동일 Run·수치 및 전환 중 단일 실행 요청 |
| 1440px 시각·접근성 | 부분 충족 | 실제 화면과 레이블, 월별 표 가로 스크롤 키보드 포커스 확인. 전체 키보드 경로, 스크린리더 및 명암비 전수 검증은 미수행 |
| 실제 사업·PF 및 I1/I2 출시 | 미검증 | 고척4·신당10은 명시적 연장·금융 가정을 둔 fixture. 실제 약정, 운영 환경 및 전체 제품 E2E는 별도 검증 |

재현은 `npm --prefix frontend ci`, `npm --prefix frontend run build` 후
Python Playwright와 설치된 Chrome에서 `python -B -m tests.fixed_stress_browser`를
실행한다. 캡처는 `experiments/finance-combined-stress/acceptance/`에 보관했으며
`results.json`은 fixture, 기준 binding, 결과 ID, 반례 상태 및 캡처 경로를 담는다.
고척4/신당10의 연장·가격·조달은 연구 가정이다. 1440px 캡처는 대상 섹션 이미지다.

`python -B -m pytest -q tests/test_fixed_stress.py tests/test_rs1_risk.py
tests/test_rv3_r5_risk.py tests/test_p32_adoption.py tests/test_p33_product.py
tests/test_investment_export.py tests/test_p35_policy.py tests/test_review_ui.py
services/x1_consumer/test_comparison.py services/x1_consumer/test_sessions.py
urban-renewal-data/tests/test_dev1_model.py urban-renewal-data/tests/test_c1_finance_bridge.py
urban-renewal-data/tests/test_quantity_finance_adapter.py`는 138 tests 및 33 subtests,
`npm --prefix frontend test`는 133 tests 통과했다. typecheck와 build도 통과했다.
Node 20은 설치된 Mapbox 의존성의 Node 22 이상 명시 조건을 충족하지 않는다.
이번 로컬 빌드와 오프라인 경로는 통과했으나 지원 Node 환경에서의 I1 재검증이
필요하다. react-test-renderer 폐기 예정 경고와 큰 번들 경고도 관찰됐다.

I1은 통합 환경의 지원 Node 버전, 전체 브라우저 경로, 접근성 및 회귀를 확인한다.
I2는 공식 사업·법적/금융 근거, 운영 데이터·실제 PF 주장과 배포를 별도 판정한다.
현재 권고는 조건부 시나리오 구현의 통합 검토이며 제품 출시 승인 근거는 미완료다.

Planning responses distinguish `auth_failed`, `provider_failed`, `feature_limit`, `incomplete` and `invalid_response`, alongside existing extent and empty states. Coverage remains unknown; `partial` indicates omitted geometry. The provider cap remains 500 features and the query area limit 9.5 km².

### PF 관측 검증과 금융 입력 채택

PF 조회는 관측 원문과 함께 필드별 판정, 중복 위치 및 D의 기존 시설 관계를 반환한다. R10-C4에서 같은 시설로 확인된 보고 행은 같은 reviewed exposure ID를 공유한다. 대출잔액, 보증, 유동화증권은 각각의 필드 의미를 유지하며 합산하지 않는다. 미확정 관계도 개별 참조를 차단하지 않는다. DEV1 채택은 개시 잔액 또는 약정 한도 한 칸을 교체하며 시설 합계는 제공하지 않는다.

기존 `POST /api/x1/sessions/{id}/pf-evidence/preview`의 `selection`에 `mode`와 ISO 일자 `information_cutoff`를 선택적으로 입력한다. 기존 apply 요청에 같은 selection과 확인 토큰을 전달한다.

- `project_specific`이 기본값이다. 관측의 검증된 PF 링크가 단일 사업에 해당하고, 선택한 카탈로그 행과 검토 판본의 연결이 일치해야 한다. 명시적 확인으로 미지정 시설·차주를 초기화할 수 있다. 지정된 시설·차주가 다르면 채택을 차단한다. 예전 B1 확인서 기반 채택도 재검증한다. 계산일과 관측일이 같으면 관측값으로 유지한다.
- `user_confirmed_reference`는 사업지, 시설, 차주 일치와 무관하게 용도에 맞는 단일 값을 가정으로 채택한다. 사용자 참조 모드는 독립 대조가 없는 관측도 명시적 확인 후 가정으로 사용할 수 있으며 근거 판정은 부분 검증으로 남는다. 출처·단위·날짜·값 충돌·대체 판본 검사는 유지한다.
- 관측일이 계산일보다 이르면 `carry_forward_confirmed: true`로 이월을 가정할 수 있다. D에서 확인한 실행 대환이 이미 해당 시설을 대체한 경우 사업지별 이월을 차단한다. 기준일 이후 관측과 정보 기준일 이후 공표는 채택하지 않는다. 정보 기준일의 기본값은 계산일과 오늘 중 이른 날이다. 사후 분석은 실제로 정보가 가용했던 날짜를 명시한다.
- 확인한 입력은 기존 DEV1 근거의 `source_ref`와 `note`에 관측일, 공표일, 계산일, 정보 기준일, 채택 모드, 검증 판정과 사용자 확인을 남긴다. X1과 Management는 계산과 현재 결과 조회에서 참조를 재검증한다. 예전 이월 입력은 새 계약으로 다시 확인해야 한다.
# 분석 초기화 (B-1)

`POST /api/x1/sessions`의 `case`는 `manual` 또는 명시적 고급 가상 예시
`illustrative`를 지원한다. 생략하면 `manual`이다. `synthetic` 등 기존 산술
예시는 과거 입력 복원과 테스트를 위한 명시적 호환 경로다. 가상 예시의 금액은
관측치나 시장 추정치가 아니다. 사업지 없는 수동 입력과 세부 자료 없는 사업지
선택은 미확인 값으로 시작하며 계산 결과 없이 세션을 편집·보관할 수 있다.
수동 Plan의 `reference_date`는 C1 필수 형식을 위한 `2000-01-01` 식별 기준일로,
사업기간이나 관측일이 아니다. 미확인 자금 개시일·대출 기간은 null이다.

재연결 요청의 `rebinding.fields`는 명시적으로 선택한 `footprint`, `construction_rate`,
`interest_rate`, `sale_price`만 받는다. 각 항목은 가정인지 확인하며 목적지에 이미 값이
있으면 덮어쓰지 않는다. 분양 가격은 동일 주택형의 미입력 가격이 있을 때만 이월한다.
완성되지 않은 목적지도 세션으로 생성하고 다른 금융 입력·일정·결과는 이월하지 않는다.
원본 세션은 생성 성공 전 변경되지 않는다. 미입력은 `blocked_missing_inputs`이며
실제 사업성이나 법적 적격 판정이 아니다.

### PF Evidence E-1

- `GET /api/pf/search` accepts `project`, `borrower`, `contractor` (disclosure filer), `facility`, `field`, `limit`, `offset`. Filters are combined; results are observations with source, dates, facility and site links. `GET /api/pf/sites/{catalog-id}/candidates` returns candidate/ambiguous evidence without asserting verified identity. Existing facility and disclosure endpoints expose related conditions.
- (#305, 필드 추가) 검색·사업지·시설·공시 조회 응답은 기존 `status`를 그대로 두고 `empty_reason`을 추가한다. 결과가 있으면 `null`이다. 빈 페이지에서 `offset>0`이면 `page_exhausted`이며, 이미 받은 앞 페이지는 유효하다. 첫 빈 페이지의 경우 검색은 PF 관측이 전혀 없으면 `no_evidence`, 관측은 있으나 조건에 맞지 않으면 `no_match`를 반환한다. 이 전체 존재 확인 쿼리는 검색의 첫 빈 페이지에서만 실행한다. 사업지·시설·공시 조회는 범위 외의 조건이 없으므로 `no_evidence`(해당 범위에 관측 없음)를 반환한다. 공식 사업지 연결을 해석하지 못한 조기 응답(`unresolved_site_identity`, 사업지 미확정)은 이 필드를 포함하지 않는다. 어떤 값도 차입 부재를 뜻하지 않는다(`absence_implies_no_debt=false`).
- F preview/apply additionally accept `interest_rate` and `maturity`. Percent rates must convert exactly to integer annual bps; loan maturity is converted to the DEV1 month. User-selected references remain assumptions; observation and publication dates, information cutoff and source are preserved. Maturity provenance is kept in X1 `pf_maturity_adoption`; manual maturity changes remove it. Identified conflicting facilities cannot be combined. Unidentified facilities are not aggregated or asserted identical.
- Finance uses `PfEvidenceSearch` and `pf-contract.ts`; Management/Risk UI adoption is deferred to E-2. The opening balance date must be supplied before evidence adoption. Existing F revalidation, session revision, Undo and calculation contracts continue to apply. No actual loan eligibility or project identity is implied.

### PF Evidence E-2

- Management embeds the E-1 read-only search and verified-site event endpoint. Inspection does not mutate actuals, baselines, forecasts or X1 sessions. Candidate matches and independently searched disclosures remain unverified references. Facility and disclosure detail reuse the existing PF endpoints.
- `GET /api/pf/schedule-risk?bridge_maturity=YYYY-MM-DD&first_pf_expected_draw=YYYY-MM-DD` applies `services.management.pf_schedule.schedule_view` without persistence; an empty date means unknown. This is a date-order condition, not a financing or refinancing cash-flow calculation.
- The X1 univariate risk axis `loan_limit` operates on the existing single-loan limit in KRW. A value below the baseline scheduled peak borrowing yields `loan_limit_below_scheduled_borrowing` rather than a fabricated recalculation. Interest-rate points require the opening-balance rate mode. PF-backed baselines are revalidated before Risk and scenario changes become assumptions. Existing Finance monthly schedule editing, comparisons and Undo handle maturity and single-loan draw timing; actual bridge-to-main PF cash flows and multi-tranche repayment are K interfaces and remain unsupported.

### Package D 보충 식별 자료

`project_review.basic_information`은 선택한 카탈로그의 원문 필드, 기준일과 판본을 반환한다. 누락 원문은 `null`이다. 보존된 초기 계획이 없는 경우 공급 예정 세대수는 카탈로그 행을 출처로 개발안 총량에 반영된다. 주택형별 배분, 일반분양 세대수, 분양가와 법정 면적은 이 총량으로 추정하지 않는다.

`project_review.assessment`는 카탈로그, 사업 연결, 공간, 계획, 인가, 건설, 금융, PF, 시장별 상태와 사유, 이용 범위, 수록 범위, 출처와 관측 건수를 반환한다. 상태는 `observed`, `reference`, `queryable`, `missing`, `unavailable`이다. 시장의 `queryable`은 지역 조건을 제공하며 실제 원천별 거래 수집 범위는 시장 조회 응답에서 확인한다. `identification`은 판본이 맞는 관계, 원래 검증 상태, 출처와 관측을 유지한다. 각 출처의 `relationship`은 verified, supported, candidate, ambiguous, conflicting을 유지한다. 조회에 실패한 자료와 확보된 자료가 함께 있으면 `coverage=partial`이다. `data_availability`는 기존 클라이언트용 요약이다. 검토 사업 연결은 현재 인가 효력과 전체 필지 소속을 확정하지 않는다.

`identification.historical_references`(#238/#307, 선택 키)는 현재 카탈로그 판본이 이전(legacy) 판본과 **검증된 동일 사업지**일 때에 한해 이전 판본의 R6/R8 관측을 과거 참고자료로 제공한다. 조건: 같은 `site_id`에 두 판본이 각각 정확히 한 행씩 `reviewed_project_identity`로 연결되고, 같은 기관의 같은 공식 사업 식별자를 가지며, 저장된 원본 행 해시가 현재 행과 일치할 것. 이름·주소 유사성, 복수 행 연결, 해시 불일치, 이전 판본 적재 불가는 모두 제공하지 않는다(부분 제공 없음). 각 행의 `status`는 항상 `historical_reference`(원래 상태는 `retained_status`)이고 `succession`에 원래 행(`from_catalog_id`·`from_edition`)·근거(`basis`)·`scope_revalidated=false`·`current_use=reference_only`를 담는다. 현재 판본의 `relationships`에는 들어가지 않으므로 verified/supported R8 소속 행을 읽는 규제·필지 소비 경로는 이를 현재 근거로 쓰지 않는다. 구역·필지 구성과 근거 유효성의 재검증은 수행하지 않으며(미구현, 법적 규칙 승인 필요), 화면 표시는 아직 없다.

PostgreSQL 모드에서는 Package E를 해당 카탈로그 판본에 대해 읽기 전용으로 생성해 프로세스당 최대 15분 재사용한다. 최초 조회 또는 만료 후 한 번만 배치 매칭하며 개별 프로젝트 요청마다 재실행하지 않는다. `URF_IDENTIFICATION_SNAPSHOT_FILE`을 지정하면 해당 Package E 스냅샷의 해시와 판본을 확인해 같은 주기로 읽는다. `snapshot_sha256`, `loaded_at`, `refresh_seconds`, 관측별 `edition`은 스냅샷과 원천을 구분한다. 오류 또는 파일/판본 불일치는 식별 자료 `unavailable`로 표시하며 카탈로그 등록은 계속 가능하다. 자료가 새로고침되어도 참고 관계는 기존 재무 입력과 기존 `source.snapshot_id`를 변경하지 않는다. 검증·참고 관계는 법적 판정, 공식 필지 소속, 금융시설 채택이나 Finance 입력으로 자동 승격하지 않는다.

카탈로그 프로젝트는 계산 전 수동 판단과 메모를 보관해 기존 Management 등록을 사용할 수 있다. 계산이 없는 등록은 `calculation_status=not_calculated`이며 검증된 계산의 `decision_reference`를 생성하지 않는다. 저장된 Site/원천 판본 확인 후 기존 사업지 역조회로 Atlas를 열며 workspace 소유권은 기존 Management 계약을 따른다.

### Package I 외부 근거 조회와 채택

- 기존 `GET /api/pf/sites/{catalog-id}/candidates`는 Package E의 판본별 카탈로그 인덱스로 관측을 찾고 정확한 `observation_id`와 `snapshot_id`를 결합한다. 결과에는 `scope=project`, 식별 스냅샷 상태, 선택 사업의 `project_relationship` 및 원래 PF 링크가 포함된다. 식별 스냅샷이 일시적으로 없으면 기존 적재 후보와 `identification.state=unavailable`을 반환한다. 공식 조회와 채택은 저장된 공식 관계를 별도로 검증한다.
- 기존 `GET /api/pf/search`는 `receipt`(정확한 공시 접수번호), `institution`, `party`, `observed_from`, `observed_to` 필터를 추가했다. 기간은 관측일의 양쪽 경계를 포함한다. 독립 검색과 공시·시설 상세의 `scope=reference`는 현재 사업에 대한 검증을 부여하지 않는다. 상충 수치는 `conflicting_value`로 보존하고 노출을 합산하지 않는다.
- 기존 `GET /api/review/contract-disclosures?mode=retained`는 `project`, `party`, `receipt`, `source`로 보존 DB 레코드를 조회한다. 결과는 최대 100개이며 초과 시 `truncated`가 표시된다. 원래 공시·비교 모드의 검증 조건은 그대로 적용한다. `project_review.external_evidence`는 Package E의 원천 판본·레코드 키로 연결된 도급 관측과 R8 및 검토 자료의 인가·고시 관측을 서로 독립적으로 표시한다. 도급 총액·시공사 지분·수주잔고·추정 사업비는 원천의 금액 범위를 유지한다.
- Finance preview/apply는 독립 대조된 R10-B1/B2/C1/C2의 날짜형 `maturity_date`를 기존 만기 입력으로 변환한다. 원천 일자·판본을 보존하고, 계산에는 기존 월 단위를 사용한다. 계산된 만기 월, 실행일, 대출 기간 텍스트는 해당 입력의 채택 근거로 승격하지 않는다. 실행이 확인되고 정보 기준일 내에 공시된 대환 이후의 기존 시설 조건은 사업별 확인 조건으로 채택할 수 없다. 명시적으로 확인한 사용자 참조 가정에는 기존 개별 입력·재검증 규칙이 적용된다.
- 브라우저에서 열람·검색만 하면 Finance, Risk, Decision, Management의 계산, 기준계획, 전망이 변경되지 않는다. 선택한 Finance 입력을 채택한 뒤에는 기존 재계산과 Undo 절차를 이용한다.

### Package J 판본 선택

`0008_dataset_activation`은 기존 Planning 검증·활성 테이블에 범위 키를 추가한다. 마이그레이션과 적재는 새 범위를 활성화하지 않는다. `python -m services.source_geo.planning_editions validate <snapshot> --scope <scope> --artifact <path>`, `activate <snapshot> --scope <scope>`, `rollback --scope <scope>`를 기존 유지보수 연결에서 사용한다. Planning 기본 명령은 기존과 동일하다. 적용 가능한 런타임을 배포하고 호환성을 확인한 뒤 별도의 운영 결정으로 활성화한다.

| 자료 | 판본 선택과 검증 | 과거 소비 |
| --- | --- | --- |
| 전국 정비사업 | `catalog`에서 활성 판본을 읽는다. 기존 수집 명령의 `catalog <csv> --manifest <json>`으로 적재하며, 검증은 CSV 해시와 원문·자료형·DB 행을 대조한다. 페이지 순회는 시작 판본을 고정한다. | 기존 카탈로그 ID와 `edition` 검색은 정확한 판본을 읽는다. R6 검토 오버레이는 원래 판본에서만 사용한다. |
| 필지·건물 | `parcel:<지역코드>`와 `building:<지역코드>`를 독립적으로 선택한다. 검증은 기존 적재 원본 판본 해시, 검증된 수집 보고서의 shard별 행 수, 지역·형상·SRID·공간 인덱스를 대조한다. | 공간·계획의 명시적 필지 판본은 기존 데이터에서 그대로 조회한다. 원천 판본과 shard를 별도로 반환한다. |
| Planning | 현재 검증과 단일 포인터를 유지한다. | 기존 정확한 판본 조회 및 롤백을 유지한다. |
| 지리 시장 | `market`은 해시가 고정된 호환 묶음이다. manifest의 `members`, `counts`, `districts`, `district_months`에 제공자별 판본·행 수·지역명·성공 수집 월을 기록한다. 공고·주택형·경쟁률의 식별자 일치와 관측 지역·월을 검증한다. | 기존 P32 검토 스냅샷과 채택 가격, 관측 ID, 계산은 원래 판본을 사용한다. |
| PF·도급·인가 | 누적 원천 및 검토된 판본을 조회한다. PF의 개별 관측 검증·채택과 공시 개정 이력에는 활성 포인터가 없다. | R10 날짜형 만기의 독립 대조 요건 및 R8의 원래 지자체·원천 해시를 유지한다. |

첫 활성화 이전에는 기존에 승인된 정확한 수집 판본을 유지한다. 활성 포인터는 캐시하지 않으며 다중 조회는 반복 가능 읽기 트랜잭션 안에서 수행한다. 다른 카탈로그에서 R6 주소 투영과 R8의 고정 행 번호를 재사용하지 않는다. 해당 카탈로그의 명시적 지번 단서는 원천과 필지 판본을 함께 반환한다. Package E의 DB 캐시는 카탈로그 판본과 관측·공시·신원 결속의 트랜잭션 변경 번호로 갱신한다. 명시적인 스냅샷 파일은 원래 판본과 파일 교체 여부로 결속한다.


### 범위별 금융 산출과 제안 이력

현재 DEV1 응답이 `blocked_missing_inputs`일 때에도 검증된 `quantity`와 금액이 있는 `lines`를 제공한다. `scoped_metrics`는 각각의 필수 입력을 충족한 지표만 포함한다. 수익과 비용 합계는 해당 쪽의 모든 항목과 X1의 회계 분류가 확인된 가정에 한해 제공한다. 차입잔액과 상환 전 최대 차입은 개시 잔액과 실행·상환 일정으로 산출한다. 이자·수수료가 빠진 경우 금융비용을 산출하지 않는다. 미확정 값은 합계의 0으로 취급하지 않는다.

부분 응답의 `economics`와 `periods`는 null이다. 비교 및 단변량 민감도는 일치하는 판본·정의에서 두 안 모두 산출한 지표의 차이를 반환한다. 역산은 현재 기준에서 산출되는 목표를 평가하며 회사 정책은 필요한 값이 없는 개별 조건을 미확인으로 반환한다. Decision 등록 시 결속이 확인된 범위 지표를 보관하고 Management에 표시한다. 전체 현금흐름이 필요한 복합 스트레스는 해당 원장이 있을 때 실행한다.

Deal Pipeline에서 검토된 사업 식별과 제안의 원천·계획·시나리오 판본을 따로 보존한다. 동일 탭에서 제안별 최근 계산 판본과 입력 해시를 최대 50건 보관한다.


## X1 작업 용량과 역산 결과 보관

Finance 실행은 서버 소유 입력 복사본에서 전역 세션 잠금 밖에서 계산한다.
수락 시 세션 존재와 동일 pending ticket을 확인하며, 그 사이 수정·새 계산·취소·삭제가
발생하면 이전 작업은 결과를 덮어쓰지 않고 409/404를 반환한다. 동일 operation의 동시
재시도는 실행을 공유한다. 명령 한도는 신규 작업을 제한하고 이미 시작한 작업의
complete/cancel과 유효한 Undo를 허용한다. 이 복구 명령도 멱등 응답을 보관한다.
동일 명령·대안 적용의 완료를 기다리는 HTTP 요청은 실행 슬롯을 반환한다.
이 대기자는 별도 총 16건·workspace당 8건으로 제한하며, 완료 후 기존 입장 대기열에서
슬롯을 다시 확보한다. 한도 초과·재입장 시간 초과는 기존 `request_capacity / 503`이다.
역산 대안의 재계산·검증도 공유 잠금 밖에서 수행하고, 등록 직전에 baseline·취소·후보를
다시 확인한다. 동일 적용은 한 번만 등록하며 동일한 대안 세션을 반환한다.

역산은 같은 baseline에서 최근 미적용 후보 32건의 전체 결과를 보관한다.
후보 정리는 새 정상 후보가 완성된 뒤에만 실행한다. 실패·취소·후보 없음은 기존 후보를
만료시키지 않으며 적용 중인 후보도 보관한다. 더 오래된
후보는 `failed / p33_result_expired`로 반환하며 적용할 수 없다. operation fingerprint와
이미 적용한 대안 참조는 유지해 ID 재사용·중복 적용을 방지한다. 작은 수신 기록은
세션 `max_commands`(기본 512)로 제한하고, baseline 변경 시 이전 baseline 기록과
작업을 정리한다. 새 baseline 또는 새 세션으로 용량을 회복할 수 있다. 두 실행 슬롯,
120개월·6초 계산 예산은 유지한다. 화면 이동·컴포넌트 종료는 전송 취소와 함께
원래 baseline/operation의 서버 cancel을 요청한다. 완료된 결과의 탐색 복원은 유지한다.

## Monthly Finance Analysis Simplification (Pre-Financing Feasibility Scope)

예비 도급타당성 검토 목적에 맞춰 상세 자금조달(차입·상환·출자) 계획·실행 관련 6개 기능을 활성 계약에서 제거했다.

- **제거 항목**: (1) 월별 차입 실행(`debt_draw`), (2) 월별 원금 상환(`principal_repayment`), (3) 월별 출자금 납입(`equity_injection`, `equity_cf`, `investor_cf`), (4) 대출 한도 입력 및 한도 초과 검증(`finance.loan.limit`, Risk `loan_limit` 축, `loan_limit_exceeded`), (5) 대출 만기·인출기간 입력 및 만기 미상환 검증(`finance.loan.available_from`, `finance.loan.maturity`, `pf_maturity_adoption`, `maturity_unpaid`, `draw_outside_loan_window`), (6) 기말 차입금 잔액 계산·표시(`opening_debt`, `closing_debt`, `terminal_debt_unpaid`, `peak_debt_before_repayment`, `peak_borrowing_balance`, 투자 내보내기 `'debt'` 시트).
- **보존 및 신규 노출**: 일반분양 수입(`revenue`), 직접공사비(`cost_before_finance`), 공사기간(`duration`), 금융 전 월별 현금흐름(`project_cash_flow[]`: `receipts`, `payments`, `project_cf`, `cumulative_project_cf`, `cash_shortfall`), 금융 전 최대 누적 부족액 및 발생 월(`pre_financing_summary`: `maximum_cash_shortfall`, `first_shortfall_month`, `max_shortfall_month`, `shortfall_months`, `scoped_metrics.pre_financing_max_cash_shortfall`), 일반분양 납부·공사비 지급 일정(`project_schedule`), 추정 금융비용(`fees_paid`, `interest_paid`, `finance_cost`, `explicit_schedule` 모드)과 공사비·수납지연 스트레스 테스트(`fixed_stress`)는 유지한다.
- **`opening_balance_rate` 의존성 보고**: 기존 `opening_balance_rate` 이자 모드는 제거된 차입 잔액 롤포워드에 의존하므로 대체 추정 모델을 임의로 도입하지 않고, `status='blocked_missing_inputs'`, `reason='financing_cost_requires_debt_schedule'`, `financing_cost_dependency='opening_balance_rate_requires_removed_debt_schedule'`로 명시적으로 차단한다. 이 상태에서도 `project_cash_flow`, `pre_financing_summary`, `scoped_metrics.pre_financing_max_cash_shortfall`는 정상 계산한다. UI 일정 편집기(`FinanceScheduleEditor`)에서 `opening_balance_rate` ↔ `explicit_schedule` 전환을 제공한다.
- **레거시 호환성 및 사전 결과 무효화**: 기존 저장 세션/요청 JSON에 남아 있는 제거 필드(`opening_debt`, `limit`, `available_from`, `maturity`, `revolving`, `equity_injection`, `debt_draw`, `principal_repayment`, `equity_distribution`, `pf_maturity_adoption`)는 DEV1·X1·P33·restore 검증 시 파괴적 마이그레이션 없이 선택 필드로 허용·무시한다. `loan.facility_id`, `borrower_id`, `purpose`, `terms_note`, `annual_rate_bps` 누락·공백은 입력 제출이나 계산을 차단하지 않으며, 단순화 이전 계산 결과(`closing_debt`, `financing_sufficient`, `opening_balance_rate`의 `calculated` 등)는 `valid_view`, Management `saved_results`/`calculation`, 프론트엔드 `boundRun`/`currentCalculationMatches`에서 현행 결과로 취급하지 않고 무효화(`stale`)한다.
- **PF 채택 및 시맨틱 보정**: `pf_adoption.evaluate()`는 계산에 영향을 주지 않는 `interest_rate` 채택을 차단하면서 공시 검색·열람·원천 검증(`validate_bound`)은 보존한다. `dev1_model`·`p33_underwriting`·`investment_projection`·UI의 `financing_sufficient`는 모형상 월말 부족 부재를 뜻하는 `no_modeled_cash_shortfall`로 교정했다.
- **부분 결과 게이트 완화 (`Risk`, `Policy`, `Comparison`, `Export`)**:
  - `comparison.py` / `comparison.schema.json`: `closing_debt`, `principal_repayment`, `peak_debt_before_repayment` 제거, `pre_financing_max_cash_shortfall` 비교 포함.
  - `risk.py` / `RiskWorkspace`: 금융비용 미산정(`scoped`) 상태에서도 `scoped_margin_before_finance`, `pre_financing_max_cash_shortfall` 산출; 계산 미반영 `interest_rate` 민감도 실행 차단.
  - `fixed_stress.py`: `closing_debt`, `peak_debt_before_repayment`, `maturity_unpaid_months`, `debt_draw`, `principal_repayment`, `equity_injection`, `equity_cf`, `investor_cf` 제거, `cumulative_project_cf` 및 `pre_financing_*` 지표 포함.
  - `p33_underwriting.py` / `p35_policy.py`: `terminal_debt_unpaid`, `maturity_unpaid`, `closing_debt`, `peak_debt_before_repayment` 조건 제거, `revenue`, `cost_before_finance`, `pre_financing_max_cash_shortfall` 지원 추가, `no_modeled_cash_shortfall` 반영.
  - `investment_export.py` / `investment_projection.py` / `investment_xlsx.py`: `debt` 시트 제거, 금융비용 미산정 시에도 유효한 금융 전 현금흐름·부분 수지 내보내기 허용(미산정 항목은 0 대체 없이 공란/`산정 불가` 유지), `annual_rate_bps`·미사용 메타데이터를 계산 반영 입력과 분리해 참고 정보로 구분.

## Finance Core Stabilization (PR A)

- **입력·증거 채택 경로 통합**:
  - `ProjectFinanceInputs`, `ConstructionPricing`, `construction_benchmarks.build_cost_adoption_request`, `selection.build_rebound` 모두 공사비 단가/총액·`budget.base_evidence.construction`·`semantic_scope.cost_finance.construction`·`plan.construction_basis`를 일관되게 갱신한다.
  - 단가(`원/평` 또는 `원/㎡`) 입력·채택 시 총액 방식 잔존 `construction_total`과 상충하지 않도록 상호 배타 정합성을 유지하며, 평당 도급공사비 변경 관측(`원/평`)도 `1평 = 3.3058㎡` 환산(`원/㎡`)으로 원천·기준일·판본·범위 한계(`assumed`, `assumed_from_amendment_rate`)를 보존한 명시 가정으로 채택할 수 있다.
- **초기화·시맨틱 검증 정상화**:
  - `catalog_only_request` 및 DB 초기 검토 스냅샷(`inspect_project`에서 구조적 자리표시자만 있는 경우)은 제거된 `opening_balance_rate` 대신 `explicit_schedule`로 초기화한다(단, 기존 `snapshot_id` 결속은 유지하며 명시적 `opening_balance_rate` 이력/테스트 입력은 계속 명시 차단).
  - 제거된 항목이나 미입력(`unknown`) 공사비, 그리고 사용자 직접 입력·벤치마크/근거 채택·확인 메모(`explicit_user_entry`, `assumed_from_...`, `adopted_from_...`)로 정의가 확립된 공사비에 대해 불필요한 `semantic_classification_required`로 독립 지표를 제거하지 않는다. 금융비 포함 여부(`includes_finance=true` 또는 `null`)가 실제 미해결인 경우에만 공사비 의존 지표(`C`, `R-C`, `R/C`)를 제한하고 독립 가능한 `R`, `F`는 유지한다.
- **부분 산정 및 상태 계약 확장 (`x1-session-candidate-1` / `x1-finance-safety-1`)**:
  - `view.calculation_status` 및 `finance_safety.calculation_status`: `'not_yet_calculated' | 'partially_calculated' | 'calculated' | 'recalculation_required' | 'missing_or_conflicting_inputs' | 'calculation_failed' | 'calculating'`.
  - `finance_safety.support`: 부분 지표가 산정된 경우 `'not_calculable'` 대신 `'partial'`을 반환하며, 기존 `'limited'` / `'not_calculable'`과 구분한다.
  - `result.unavailable_metrics`: `{ [metric]: { reason, missing_inputs[] } }` 형식으로 미산정 지표별 부족 입력·제한 사유를 명시한다.


## #399 원천 공사비 보존 및 부분 Excel

관측/파생 공사비를 최초 사용자 가정으로 편집할 때 기존
`construction_observed_evidence`에 `input_snapshot.version=construction-observation-1`을
추가한다. 최초 단가, 도급총액 근거 객체, 면적 기준/지정면적, 관측/가정 총연면적,
개발안 근거 상태 및 금융비 의미 선언을 편집 전에 복사한다. 이들은 보존 당시의 입력이며
개발안 가정 또는 의미 선언이 실제 계약의 관측값으로 격상되지 않는다. 후속 편집과 단가/총액
전환에도 최초 객체를 유지한다. 기존 메타데이터 전용 저장본은 현재 가정값으로 소급 보충하지 않는다.
X1 요청/입력 해시/계산 스냅샷/저장·복원에서 보존하고 DEV1 계산 입력에서는 기존처럼 제외한다.

지원 Excel의 출처 및 판본 시트는 원천 관측과 적용 계산 가정을 별도로 표시한다.
원천 객체의 `usage_rights`와 기존 source/record 권리 규칙이 출력을 허용할 때만
보존값/출처/기준일/VAT·금융비 의미를 출력한다. 권리가 미확인 또는 제한이면 원천값을
출력하지 않고 제한 상태를 남긴다. 비밀문자열·수식 안전 처리는 기존 경로를 사용한다.

기간이 미입력(null)인 유효 부분 Run도 기존 P8 적격성 관문을 통과한 독립 지표는 출력한다.
기간 시작/종료/개월 수는 공란·미산정으로 두며 임의 기간, 월별 금융비 또는 전체 원장을 생성하지 않는다.
공사비 의미 오류 `semantic_classification_required`, `semantic_scope_unverified`,
`finance_cost_scope_unresolved`, `finance_inclusive_cost_unsupported`가 있어도 X1 서버가
의존 지표를 제거한 뒤 남긴 `scoped_metrics`는 현재 Run 결속·원천·권리 검증을 거쳐 출력한다.
금융 제약 위반, 유효 scoped 지표가 없는 결과, display-only 지표, 의미 오류가 남은 월별 현금흐름은
이 예외로 허용하지 않는다. Risk/역산/Decision/Management 안전 관문은 변경하지 않는다.

주택형 물량(`plan.products`) 또는 가격 목록(`scenario.price_rows`)이 null인 부분 Run은
주택형 표에 임의 세대·가격을 생성하지 않는다. 독립 C 등은 출력하며 미산정 R·기간·금융비는
공란 및 기존 사유를 유지한다. 알려진 주택형의 세대수 불일치·중복 가격 행·미등록 주택형은
기존 `export_housing_mapping_invalid` 차단을 유지한다. 대안 비교 입력 투영도 같은 null 계약을 따른다.

### Standard AX 자연어 작업공간

`POST /api/ax/sessions/{session_id}/execute`의 `query_mode: composite`는 기존 검토 세션을 사용한다. 화면은 첫 요청과 후속 요청에 선택적 `expected_review`(이벤트 버전, 입력 리비전, 계산 요청 순번)를 보낸다. 서버는 불일치 시 실행 전에 HTTP 409를 반환한다. 후속 요청은 `context_ref`를, 추가 확인 답변은 기존 `answer_to`를 함께 보낸다. 화면은 자연어 답변을 그대로 보내며 구조화 `answer_intent`는 기존 호출자용으로 유지한다.

응답의 `review.report` 및 `section_updates`가 통합 보고서와 갱신 상태를 제공한다. 선택 보고서는 해당 요청의 `result.report`와 스냅샷 해시를 사용한다. 개별 작업의 선택적 `tables`는 기존 결과에서 뽑은 표시용 표이며, 보고서 생성이나 별도 산정을 수행하지 않는다.

`section_updates`의 `operation_id`는 갱신을 시도한 복합 요청을 가리킨다. `stale`은 그 섹션의 이전 결과가 남았음을, `status: partial`은 재확인이 필요한 이전 행이 새 결과와 함께 남았음을 뜻한다. Interpretation은 해당 보고서의 스냅샷에 결속되며, 재확인이 필요한 섹션과 행은 최신 수치 근거로 인용할 수 없다.

대안은 기존 서버 승인 정보가 있는 경우 명시적으로 별도 Review 세션에 적용할 수 있다. 원본 세션과 사업관리 기준계획에는 AX 화면에서 직접 쓰지 않는다.

### Extension AX 작업공간

세션의 복합 실행은 기존 `results[].tables`에 Extension 표시용 표를 전달한다. 문서의 제목·초안 여부·기준일·근거 문구는 `results[].result.document`에 있다. 보존된 컨텍스트 없이 문서만 요청해 차단된 경우 응답의 `context_ref`는 `null`이다.

`POST /api/ax/execute`는 세션과 무관하다. `operation_id`와 탐색용 `message` 또는 구조화 `intent` 하나를 보낸다. 기존 응답에 작업공간 표시용 `tables`가 추가되며, 세션 컨텍스트와 Standard 보고서는 이 응답에 포함되지 않는다. 화면의 다사업지 비교는 선택한 카탈로그 ID 2~5개를 `compare_projects`에 전달한다. 등록 사업 재검토는 `reassess`로 등록 기준선(v1)과 현재 예측안을 읽기 전용으로 비교한다. E8-B의 장기 이력 보존 및 전수 변화 추적은 유보한다.
