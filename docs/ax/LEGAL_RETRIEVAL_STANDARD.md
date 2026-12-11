# #426 Standard — deterministic legal reference producer

> [현재 구현 지도](09_AX_IMPLEMENTATION_MAP.md)는 PR #444의 정적 코드 구조를 정리한다. 운영 DB 적재와 실제 실행 결과는 [P0 실행 기록](LEGAL_P0_VALIDATION_20261212.md)에 기록했다.

## Consumer contract (#410)

Call the read-only server function `services.review_ui.legal_retrieval.retrieve(source, site_id=..., reference_date=..., review_topics=[...])` with the existing selected ProjectReview **response** (not untrusted client-supplied source). Use `source["records"][0]["site_id"]` and the same scenario reference date. The caller is responsible for existing session authentication, authorization and revision binding. No new HTTP endpoint, AX workflow or state changes are introduced.

Allowed topic enum:
- `development_scale`: BCR/FAR, development/area and plan references.
- `housing_mix`: rental housing / housing-size / supply references.
- `far_relaxation`: relaxation / incentive reference documents.
- `area_definition`: legal area definitions and calculation references.

Use only the selected topics; the Mother LLM selects the enum, not documents, SQL or legal outcomes. The server uses the existing ProjectReview catalog, source/site version binding and verified regulatory context. First supported scope is ordinary Seoul redevelopment/reconstruction. Unknown or conflicting jurisdiction, mismatched site, unsupported type, and future-effective provisions are excluded. Project-wide parcel/zone coverage is not certified. Existing individual approval evidence remains in ProjectReview/#408, not part of the general law corpus. Do not replace approval values with ordinance general values or total GFA with FAR-counted GFA.

Output `ax-legal-retrieval-1`: binding, topic, source state, P0 manifest, missing/conflicting reasons, and evidence with exact document ID, version, native locator (article with branch, PDF page or HWP extracted paragraph), XML where available, original/extracted text, source URL, capture/retained/article hashes, dates, source kind, origin, and applicability prerequisites. `partial` means reference observations were returned; `no_retained_match` means no match in available retained sources (not proof no law exists); `source_unavailable` means source access/integrity failure; `unsupported_scope` means no retrieval attempted. Missing exact locators are reported even if a BM25 candidate is returned. `reference_only`, `needs_expert`, `current_legal_threshold=null`, `activation_enabled=false` remain invariant. No rule activation, legal ceiling, or legal judgment.

Examples:
- ordinary Seoul redevelopment, `area_definition` -> retained Building Act Enforcement Decree Article 119 where date permits; Article 119-2 is not an exact match.
- `housing_mix` -> explicit missing L13/L17 and missing Article 10 when only a historical excerpt is available, possibly ranked lexical reference candidates, not a verified housing ratio.
- another province or public/small-scale type -> unsupported, no broad query.

## P0 수집 및 운영 적재

[법률 코퍼스 인벤토리](legal_p0_inventory.json)에 17개 문서군의 수집 상태, 판본·시행일, 출처, 원문과 정규화본 SHA-256, 부칙·별표·첨부 상태를 기록했다.

- 법제처 XML 본문 26개 판본을 검토했다. R8 보관본 17개와 신규·개정 취득 9개다. L01–L12, L14–L15의 목록상 현행 판본을 2026-12-12에 조회했다. 이전 판본은 별도 식별자로 보존했다. 부칙과 별표는 응답의 XML 노드 범위를 보존했고 별표 연결 파일은 별도 확보 대상이다.
- L13 국토교통부고시 제2024-26호의 공식 웹 본문과 부칙은 보관했다. 법제처 행정규칙 API에서 권한 오류를 받았으므로 XML 패킷으로 승인·적재하지 않았다.
- L16의 주거환경정비사업 부문 기본계획 본보고서(2024-465)와 일부 변경 고시(2025-348)를 각각 PDF 페이지 근거로 적재했다. 원본 계획 PDF 384쪽 중 376쪽, 변경 고시 PDF 10쪽 전부에서 텍스트를 추출했다. 별도 첨부 PDF 7종은 원본으로 보관했다. 두 판본은 해당 기준일에 존재하는 독립 참고자료로 검색하고 변경 조항을 자동 통합하지 않는다.
- L17 서울특별시고시 제2022-493호 본문과 부칙을 서울시보 제3835호 PDF 3쪽(인쇄 쪽수 2)에서 검토하고 적재했다. 기존 R15 PDF 텍스트 추출을 이용했으며 글꼴 매핑이 깨진 표제는 페이지 렌더링 및 서울시보 목록에서 확인했다. 후속 고시의 대체 여부와 사업별 경과조치는 별도 확인 대상이다.

운영 Source & Geo에는 16개 문서군 29개 판본을 기존 source snapshot/document 계약으로 적재했다. 백엔드는 해시 고정된 증거 패킷을 기준일·문서군으로 제한하여 일괄 읽는다. 개별 판본이 누락되면 판본별 재조회로 나머지 증거를 보존한다. 기존 excerpt 조회도 유지한다. 법률 패킷은 읽기·검산용 참조이며 Rule OFF/HOLD 및 `needs_expert` 계약을 유지한다.

## 법령 갱신 절차

먼저 R8 보관본과 공식 목록의 문서 ID, 판본 ID, 시행일, 원문 해시를 대조한다. 변경되거나 누락된 범위만 승인된 법제처 경로에서 취득한다.

```sh
PYTHONPATH=. python experiments/r8-legal-api/capture_p0.py --live --env-file <authorized-env-file> --output experiments/r8-legal-api/private/p0-update --law L09
```

새 판본은 정규화 결과의 조문 locator와 출처를 검토한 뒤 `APPROVED_FULL_PACKETS`에 추가한다. 이전 키와 해시는 유지한다. 원본과 정규화 패킷은 제한된 보관소에 둔다. 기존 L5B writer의 P0 전용 실행은 별도 레거시 패킷 경로 없이 같은 해시 검증·트랜잭션을 사용한다.

```sh
python -m services.source_geo.ingest_l5b_legal --p0-only --source-root <approved-private-packet-directory>
```

## Limited L16/L17 reuse

After obtaining an official PDF or HWP v5, retain the original privately and supply a reviewed metadata JSON with `law_id`, `document_id`, exact `title`, `version_id`, `effective_date` (ISO date), `retrieved_at` and official Seoul `source_url` (HTTPS); optionally `promulgation_date` and `amendment_id`. Do not invent dates or document identities.

```sh
python -m experiments.r8-legal-api.prepare_municipal --source <official-document> --metadata <reviewed-metadata.json> --output <private-candidate.json>
```

The offline preparation reuses P32's pypdf page extraction approach and `urban-renewal-data/scripts/extract_hwp_text.py` directly. PDF page numbers are preserved even for blank text pages; HWP locators are extracted paragraph indices, not original pagination. Confirm source bytes, exact official title, version, dates, text/locators and rights before pinning the candidate in the existing approval map. Extracted text is not proof of table completeness, legal currentness or applicability. Missing text, HWPX, image-only documents or unsupported files remain explicit manual-review cases. No automatic OCR, HWPX parser or general document service is needed. The existing BM25 fallback searches only selected approved documents.

## Approved complexity limit (2026-12-11)

C1: Capture SHA-256 proves individual source integrity, not edition identity. Use the law ID, edition ID and effective date for edition selection; compare retained text by article/branch and report article-level conflicts without dropping the entire edition for differing capture hashes.

C2: L16/L17 keep PDF page locators. The original PDFs are retained separately, and the extracted packets carry reference-only scope.

C3: Retain original supplement/table/attachment acquisition status and official source location. No automatic reference traversal, transition interpretation, table reconstruction/value extraction or legal applicability inference; refer to the original and keep `needs_expert`.

## Validation boundary

기존 회귀 테스트와 운영 DB 조회의 실행 범위 및 남은 항목은 [P0 실행 기록](LEGAL_P0_VALIDATION_20261212.md)에 기록했다.

## Standard development constraints (#426 -> #410)

Existing advisory evidence, missing references and manifest stay unchanged. The
separate `legal_constraints` object returns conditional ordinary residential-zone
BCR/FAR upper bounds from the exact retained Seoul ordinance Articles 44/48
when a verified, fully queried reference geometry has one supported zone and a
dated planning edition no later than the review date. Reference coverage is not
project-wide coverage. Mixed zones, partial coverage, missing location, verified
absence, invalid binding, unsupported scope and missing provisions do not
produce numerical constraints. The source edition, locator, digests, numerator,
denominator and conditions are retained. No Rule activation or current legal
threshold is introduced.

The preliminary workflow consumes these limits before comparable supply and
Finance calculation. For a requested development-scale scenario it fills a
missing BCR/FAR assumption only after C1 validates it, as a conditional upper
bound scenario, not an expected building size. Existing observations, user
conditions and fixed inputs are preserved. C1 rejects incompatible supply
prototypes. Existing physical-change handling invalidates unsupported direct
contract totals; Finance is still evaluated independently where possible.
`legal_constraint_application` records before/after, constraint, applicability
and conflict. Explicit fixed/requested conflicts prevent approval of that
candidate; the preview remains available for independent arithmetic. Existing
session replay and approval mechanisms are unchanged.

임대비율과 규모별 비율은 C1의 일반분양 주택형 및 전체 배정 집계만으로 산정할 수 없다. 고시의 세대수·연면적 선택 기준, 제외 임대 범주, 전용면적 기준별 전 사업지 세대 구성 및 경과조치 확인이 필요하다. 개별 사업지의 확정 법적 상한, 완화 및 인허가 판단은 전문가 검토 범위다.

## 호출 연결 검증 (2026-12-12 KST)

`10dcdda9`가 `_development_constraints` 호출을 `retrieve`의 최종 결과 조립으로 옮긴 뒤, 운영 DB에 연결한 로컬 PR 백엔드에서 #410 후보까지 제약조건 전달을 확인했다. #427의 정적 연결은 [구현 지도](09_AX_IMPLEMENTATION_MAP.md)를 참조한다.
