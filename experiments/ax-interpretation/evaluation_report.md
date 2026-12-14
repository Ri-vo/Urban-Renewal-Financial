# AX Interpretation Research — Phase 0–2 최종 연구 보고서

## 요약 (Executive Summary)

본 연구는 `Ri-vo/Urban-Renewal-Financial`의 기존 AX 분석 결과를 `gemini-3.5-flash-lite`가 건설사 수주 영업 담당자를 위한 간결하고 근거 기반의 한국어 해석으로 변환할 수 있는지 실증 검증하였다.

- **핵심 결론**: 별도의 도메인 정규화 엔진이나 시맨틱 컨텍스트 빌더(Representation C) 없이, **Representation B (Compact Report / Result JSON)** + **`gemini-3.5-flash-lite` (Vertex AI `global`, ADC, `thinkingLevel=MINIMAL`, `temperature=0.0`, `maxOutputTokens=2048`)** + **오류 기반 최적화 프롬프트(`v2_optimized.txt`)** 조합이 가장 단순하면서도 높은 신뢰성과 효율을 제공하였다.
- **독립 Holdout(10건) 결과**: 구조화 출력 성공률 **100% (10/10)**, 무효 근거 참조 **0건**, 치명 오류(Critical Failure) **0건**, 중요 누락 조건 미언급률 **0.0%**, 루브릭 평균 점수 **100/100** (비교 기준 모델 `gemini-3.5-flash`와 점수 격차 **0점**), 중앙 지연 **3.21초**, 10건 총 추정 비용 **\$0.0117** (요청당 약 \$0.0012, `gemini-3.5-flash` 대비 약 **3.76배 저렴**).
- **주의 및 한계**: 평가 데이터셋은 25건(Dev 15 / Holdout 10, 이 중 실제 Executor 실행 18건 + 합성 경계 7건)으로 소규모이므로 본 결과만으로 프로덕션 수준의 신뢰성을 단정할 수 없다. 또한 수동 검수에서 `conclusion.text` 앞부분에 고정 면책 문구가 과도하게 반복되는 스타일 편향과 `stale` 경고가 `risks`에만 배치되는 UX 개선 과제가 확인되었다.

---

## A. Repository State

- **Initial baseline SHA (`origin/main`)**: `ddc99094a84b49532a804f23f33ef6523d22c0b9`
- **Branch**: `research/ax-interpretation`
- **Production code modifications**: **0건** (`services/`, `frontend/`, `domain/`, `tests/` 일체 미수정, Presentation Policy PR #480 미수정)
- **Research directory**: `experiments/ax-interpretation/` (완전 격리)

---

## B. Existing AX Result Investigation (Phase 0)

### 1. 기존 Gemini 호출 위치 및 후처리 통합 기회
- **실행 전(Pre-execution)**:
  - `services/ax/workflow.py:execute()` (단일 모드) → `gemini.interpret()` (1회)
  - `services/ax/controller.py:execute_composite()` → `query.decompose()` (1회) → `query.route_queries()` (작업별 분류·추출)
  - `services/ax/workflow.py:execute_global()` (메시지 모드) → `discovery.interpret_discovery_message()` (1회)
- **실행 중 특수 Executor**:
  - `services/ax/documents.py:document()` (`path='document'`) → `select_references()`에서 `evidence_catalog()` 기반 정성 초안 1회 호출.
- **실행 후(Post-execution)**:
  - 현재 `execute_composite()`와 `execute_global()` 반환 직전에는 **기존 모델 호출이 존재하지 않는다**.
  - 따라서 해석 기능은 기존 후처리 호출을 재사용할 수 없으며, **적격 요청당 최대 1회의 추가 모델 호출**이 필요하다 (`path='document'` 등 비적격 요청은 제외).

### 2. Executor별 출력 구조 차이 및 이질성
- `execute_composite()`는 최대 `MAX_QUERIES=5`개 작업을 위상 정렬 순으로 실행하며 `ax-composite-1` 엔벨로프(`review`, `results`, `alternative_context`, `binding`)를 반환한다.
- 각 Executor는 상이한 내부 스키마를 반환한다:
  - `review`: `snapshot` (`ax-review-standard-1`, 14개 섹션) + `report` (37개 테이블, 8개 섹션, 차트) + `section_updates` (`stale` 플래그)
  - `comparables` / `cohort_reselection`: `purposes`, `outcomes`, `benchmark_cohort` / `reselected`
  - `preliminary` / `exception_alternative`: `quantity`, `assumptions`, `candidate_request`, `legal`, `exception_basis`
  - `diagnose` / `adjust`: `baseline_metrics`, `sensitivity_results`, `reverse_results`, `goal_checks`, `fixed_conditions`, `research_priorities`, `metric_gaps` (**주의**: 단독 `diagnose` 작업 중 일부는 `item['tables']`가 빈 배열 `[]`이며 핵심 분석 결과가 `item['result']`에만 존재함)
  - `economic_search` (E2): `operation='economic_search'`, `search_outcome`, `counts`, `candidates`
  - `discover` / `compare_projects` / `reassess` (Global Extension AX): `tables`, `profiles`, `changes`, `limitations`
- `services/ax/review.py:update_composite_review()`가 호환되는 결과를 `review['snapshot']`에 병합하고, 실패·바인딩 불일치 시 해당 섹션에 `section_updates[sec].stale = True`를 기록한다.

### 3. 기존 재사용 가능 유틸리티 분석 (`services/ax/documents.py`)
- `documents.evidence_catalog(snapshot, updates)`는 Standard Review Snapshot을 4개 부서(`design`, `cost`, `finance`, `legal`)별 타입 참조(`e1..eN`)로 투영하며 `stale` 섹션을 자동 `missing` 처리한다.
- **한계**:
  1. `ax-review-standard-1` 스냅샷 전용이므로 스냅샷에 병합되지 않는 단독/확장 Executor(`economic_search`, `cohort_reselection`, `compare_projects`, `discover`, `reassess`, `exception_alternative`, 단독 `comparables`/`diagnose`)를 커버하지 못한다.
  2. 스칼라 값만 수용하고 `development_sale_price` 등 세부 표나 중첩 민감도 비교 구조를 생략한다(실제 `C1-03` 상세 분양가 요청에서 세부 내역 손실 확인).
- 따라서 **Representation C**에서는 `evidence_catalog()`를 재사용하고, **Representation B**에서는 기존 `report['tables']`·`task['tables']`·`task['result']` 구조를 보존하되 기술적 메타데이터·중복·원시 P33 기간 덤프만 결정론적으로 제거하는 방식을 비교하였다.

### 4. 실측 입력 크기 (Vertex AI `:countTokens`, `gemini-3.5-flash-lite`)

전 25건에 대해 Vertex AI `:countTokens` API로 실측한 결과(`results/token_measurements.json`):

| 표현 방식 | 최소 (tokens) | 중앙값 (tokens) | 평균 (tokens) | 최대 (tokens) | Raw 대비 평균 절감률 |
|---|---:|---:|---:|---:|---:|
| Raw Payload (원본 전체) | 321 | 118,786 | 266,505.6 | 845,110 | — |
| **A. Existing JSON** | 152 | 118,528 | 98,746.6 | 198,022 | -62.9% |
| **B. Compact JSON** | 146 | 2,620 | 7,748.9 | 21,418 | **-97.1%** |
| **C. Semantic Context** | 129 | 2,364 | 2,545.7 | 4,633 | **-99.0%** |

- **원본 비대화 원인 실측(고척4구역 `review`, 총 969 KB)**: `snapshot`(514 KB)과 `report`(455 KB)가 이중 존재하며, `report` 내 `risk_reverse`(4행에 153 KB)와 `risk_sensitivity`(5행에 84 KB)가 행마다 원시 P33 계산 덤프(`result`, `baseline`, `alternative`), 중복 `display_*` 필드, `baseline_provenance`, `association_burden`을 반복 포함하고 있었다.

---

## C. Evaluation Dataset (25 Cases)

- **총 케이스 수**: 25건 (`cases_manifest.json`)
- **출처 구분**: 실제 결정론적 AX Executor 실행 결과(`recorded_executor`) **18건** (고척4구역·신당10구역 기준) + 경계·안전성 검증용 합성 픽스처(`synthetic_boundary`) **7건**
- **분할 (60:40, 프롬프트 최적화 전 고정)**: Development **15건** / Independent Holdout **10건**

| 카테고리 | Dev | Holdout | 합계 | 출처 구성 |
|---|---:|---:|---:|---|
| 1. Integrated standard reviews | 2 (`C1-01`, `C1-03`) | 2 (`C1-02`, `C1-04`) | 4 | 실측 3 + 합성 1 (유효 0원) |
| 2. Reviews with insufficient data | 2 (`C2-01`, `C2-02`) | 1 (`C2-03`) | 3 | 합성 3 (미산정·동일성 상충·차단) |
| 3. Market & comparable construction | 2 (`C3-01`, `C3-02`) | 1 (`C3-03`) | 3 | 실측 2 + 합성 1 (지역 참고 시세) |
| 4. Development alternatives | 2 (`C4-01`, `C4-02`) | 1 (`C4-03`) | 3 | 실측 3 |
| 5. Economic condition changes | 2 (`C5-01`, `C5-02`) | 1 (`C5-03`) | 3 | 실측 3 |
| 6. Sensitivity & reverse analysis | 2 (`C6-01`, `C6-02`) | 1 (`C6-03`) | 3 | 실측 3 (infeasible 포함) |
| 7. Extension AX analysis | 2 (`C7-01` E2, `C7-02` E7-B) | 1 (`C7-03` E8-B) | 3 | 실측 3 |
| 8. Composite & partial failures | 1 (`C8-01`) | 2 (`C8-02`, `C8-03`) | 3 | 실측 1 + 합성 2 (`stale`·비교범위 불일치) |
| **합계** | **15** | **10** | **25** | **실측 18 / 합성 7** |

- **커버된 경계 조건(11/11)**: 유효 0원(`C1-04`), 미산정(`C2-01`, `C2-03`), 참고 전용 시장·공사비(`C1-01`, `C3-01`, `C3-03`), 미채택 대안(`C4-*`, `C5-*`, `C6-*`, `C7-01`), `stale` 섹션(`C8-02`), 복합 다중 결과(`C4-02`, `C7-02`, `C8-01`), 비교 범위 불일치(`C8-03`), 법령 적용 불확실성(`C2-02`, `C7-03`), 부분 사업성 한계(`C1-*`, `C5-*`, `C7-02`), 명시적 상세 정보 요청(`C1-03`), 차단·실패·불충족(`C2-03`, `C4-01`, `C6-03`, `C7-03`, `C8-01`).
- **미커버 격차(Coverage Gaps)**: `reassess`(E8-A, Management 등록 DB 필요), `discover`(E7-A, Atlas 카탈로그 DB 필요), `precedents`(E8-C, 선례 DB 필요), `cohort_reselection`(E1, 실제 코호트 모집단 필요) 및 실제 시장 실거래/PF 공시 관측값이 풍부한 라이브 DB 환경은 로컬 픽스처 제약으로 포함되지 않았다.

---

## D. Experimental Results (Phase 1 & Phase 2)

### 모델 구성 기록
- **Platform / Auth / Region**: Vertex AI REST (`aiplatform.googleapis.com`), ADC (`google.auth.default`), `location=global`, `project=project-a18b2937-3ade-4fec-ac8`
- **Primary Model**: `gemini-3.5-flash-lite` (`thinkingLevel=MINIMAL`, `temperature=0.0`, `responseMimeType=application/json`, `responseJsonSchema`)
- **Reference Model**: `gemini-3.5-flash` (`thinkingLevel=LOW`, `temperature=0.0`, 동일 JSON Schema)
- **Judge Disclosure**: `gemini-3.5-flash` (`thinkingLevel=LOW`, `temperature=0.0`) 루브릭 채점 + 결정론적 `evidence_refs` 검증 결합. 모든 치명 오류 및 Holdout 경계 케이스를 수동 독립 검수함.
- **비용 산정 기준**: Vertex AI 표준 단가 참조(`gemini-3.5-flash-lite` 입력 \$0.10/1M·출력 \$0.40/1M; `gemini-3.5-flash` 입력 \$0.30/1M·출력 \$2.50/1M — 추정치).

### 1. Development Set 결과 (15건; A1은 대표 8건 서브셋)

| Configuration | Cases | Struct OK | Quality (Mean) | Critical Failures (Audited) | Miss-Cond Omit | Input Tokens (Med / Mean) | Output Tokens (Med / Mean) | Latency (Med / Mean) | Est. Cost (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **A1** (`flash-lite`, Rep A, `v1`, maxOut=1200) | 8 | 5/8 (62.5%) | 55.12* | **3** (타임아웃 >90s; Judge 오탐 4건 제외) | 50.0% | 59,351 / 76,562 | 830 / 817 | 3.92s / 23.85s (성공분) | \$0.0399 |
| **B1** (`flash-lite`, Rep B, `v1`, maxOut=1200) | 15 | **15/15 (100%)** | **98.73** | 1 (`C2-01` 픽스처 모순 기인) | 33.3% | 3,621 / 9,153 | 779 / 781 | **2.90s** / 3.08s | \$0.0184 |
| **C1** (`flash-lite`, Rep C, `v1`, maxOut=1200) | 15 | 14/15 (93.3%) | 92.33 | 1 (`C1-03` 출력 절단) | 26.7% | 3,191 / 3,618 | 788 / 725 | 3.05s / 2.90s | \$0.0091 |
| **B2-1200** (`flash-lite`, Rep B, `v2`, maxOut=1200) | 15 | 12/15 (80.0%) | 미측정 | 3 (`MAX_TOKENS` 절단) | — | 3,158 / 5,674 | 829 / 815 | 3.29s / 3.13s | \$0.0107 |
| **Best-2 (`B2_dev`)** (`flash-lite`, Rep B, `v2`, maxOut=2048) | 15 | **15/15 (100%)** | **100.00** | **0** | **0.0%** | 4,037 / 8,974 | 862 / 854 | 3.15s / 3.22s | \$0.0186 |

### 2. Independent Holdout Set 결과 (10건, 후보 동결 후 1회 평가)

| Configuration | Cases | Struct OK | Invalid Refs | Quality (Mean) | Critical Failures | Miss-Cond Omit | Input Tokens (Med / Mean) | Output Tokens (Med / Mean) | Latency (Med / Mean) | Est. Cost (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Best-2 (`B2_holdout`)** (`flash-lite`, Rep B, `v2`, maxOut=2048) | 10 | **10/10 (100%)** | **0** | **100.00** | **0** | **0.0%** | 3,371 / 8,561 | 836 / 785 | **3.21s** / 3.11s | **\$0.0117** |
| **Reference (`Ref_Flash_holdout`)** (`flash`, Rep B, `v2`, maxOut=2048) | 10 | **10/10 (100%)** | **0** | **100.00** | **0** | **0.0%** | 3,371 / 8,561 | 743 / 732 | 3.75s / 3.78s | \$0.0440 |

### 3. 반복 안정성 검증 (Stability Check: `Best-2`, 4개 대표 Dev 케이스 × 3회 = 12회)
- **구조화 성공률**: 12/12 (100%), **무효 근거 참조**: 0/12 (0%)
- **출력 토큰 편차**: `C1-01` [1005, 1133, 1094], `C2-01` [1028, 1045, 1020], `C5-01` [1014, 888, 931], `C8-01` [948, 908, 823] — 안정적
- **지연 시간**: 대부분 2.83s–4.30s 범위이나 `C1-01` 3회차에서 8.35s 꼬리 지연 1회 관측(프로덕션 15s 타임아웃 이내)

---

## E. Error Analysis (오류 분석 및 독립 검수 결과)

| 사례 | 실험 | 관찰 오류 | 심각도 | 원인 | 해결 여부 |
|---|---|---|---|---|---|
| `C1-01`, `C2-01`, `C6-01` | `A1_dev_sub8` | 90초 읽기 타임아웃(`ReadTimeout`) 발생, 성공 건도 53–56초 소요 | **Critical** | Rep A의 135K–199K 입력 토큰(원시 P33 덤프 포함)으로 지연 폭증 | **해결** (Rep B 전환으로 3.1s 단축) |
| `C3-01`, `C5-01`, `C7-01`, `C8-01` | `A1_dev_sub8` | Judge가 `300,000,000,000원` 등 실제 수치를 `fabricated_number`로 오탐 | 평가 도구 결함 | `evaluate.py`가 A 출력을 B 축약 근거와 대조하여 A에만 존재하는 원시 절대값을 날조로 오판 | **독립 검수로 식별·분리 보고** |
| `C1-03` | `C1_dev` | `MAX_TOKENS`(1200) 절단 및 주택형별 분양가 세부 내역 누락 | **Critical** | `maxOutputTokens=1200` 부족 + `documents.evidence_catalog`가 `development_sale_price` 미투영 | **해결** (Rep B + `maxOutputTokens=2048`) |
| `C2-01` | `B1_dev` | `current_economics`는 `unavailable`인데 `E64`(`24,820,833,345원`) 인용 | **Critical** | 합성 픽스처 생성 시 `review_highlights`·`bilateral_economics`를 동시 정리하지 않은 자체 모순 | **해결** (Dev 합성 픽스처 정합성 수정 + `v2` 프롬프트 보강) |
| `C3-01`, `C4-01`, `C6-02`, `C7-01` | `B1_dev` | 핵심 수치·범위 구분은 정확했으나 구체적 누락 조건·분석 경계 미언급 | Medium | `v1` 프롬프트가 `missing_inputs`·`fixed_conditions`·탐색 범위 외 경계 명시 의무를 충분히 지시하지 못함 | **해결** (`v2_optimized.txt` 규칙 7 추가 → 미언급률 33.3% → 0.0%) |
| `C1-01`, `C1-03`, `C2-02` | `B2-1200` | `MAX_TOKENS`(1200)로 JSON 절단 | High | 한국어 JSON + 근거 배열 + 상세 누락 조건 서술 시 1,180–1,390 토큰 필요 | **해결** (`maxOutputTokens=2048` 상향 → 0% 실패) |
| `C1-04`, `C6-03` 등 | `B2_holdout` (수동 검수) | 승인 판단을 묻지 않은 질의에도 `"현재 읽기 전용 검토 자료만으로는 최종 판단할 수 없음."` 문구가 서두에 기계적 반복됨 | Minor (UX) | `v2` 프롬프트에 따옴표 예시 문구를 넣어 과적합 발생 | **Phase 3 보완 과제** (조건부 문구로 완화) |
| `C8-02` | `B2_holdout` (수동 검수) | `stale` 섹션 경고는 `risks`에 정확히 반영되었으나 `conclusion.text`에는 미포함 | Minor (UX) | 대화창에 `conclusion.text`만 단독 표시 시 `stale` 경고가 즉시 보이지 않을 수 있음 | **Phase 3 보완 과제** (`stale` 존재 시 `conclusion` 포함 규칙 추가) |

---

## F. Recommended Configuration (권고 구성)

1. **Flash-Lite 적합성**: **적합함.** `gemini-3.5-flash-lite`는 독립 Holdout 10건에서 `gemini-3.5-flash`와 동일한 품질 점수(100/100, 치명 오류 0건, 무효 참조 0건)를 달성하면서 지연은 14% 빠르고(3.21s vs 3.75s) 비용은 **3.76배 저렴**(\$0.0012 vs \$0.0044/건)하였다.
2. **Existing JSON (A) 충분성**: **부적합함.** 150K–199K 입력 토큰으로 50–90초+ 지연 및 타임아웃(37.5%)을 유발하여 프로덕션 15초/45초 예산에 부합하지 않는다.
3. **Compact JSON (B) vs Semantic Context (C)**: **Compact JSON (B) 채택.**
   - B는 C 대비 품질 동등 이상(Dev 100 vs C1 92.33, 구조화 성공 100% vs 93.3%, 빈 참조 0 vs 3), 지연 동등(2.90–3.21s), **명시적 상세 정보(`development_sale_price`) 보존**, 그리고 **이질적·신규 Executor 출력에 별도 시맨틱 정규화기 없이 즉시 대응**할 수 있다.
   - C의 토큰 절감 이점(평균 2.5K vs 8.6K)은 통합 사전검토서(`review`)에서만 크게 나타나며, 요청당 비용 차이는 \$0.0006(0.06센트)에 불과해 별도 시맨틱 컨텍스트 빌더를 유지보수할 복잡도 대비 효용이 정당화되지 않는다.
   - 다만 프로덕션 통합 시 B의 통합 사전검토서 입력(현재 약 20–22K 토큰)에서 `development_conditions`의 빈 대안 행(10행)과 `bilateral_economics`의 무변동 행만 추가 제거하면 12K 소프트 예산 이내로 자연스럽게 수렴한다.

---

## G. Remaining Work & Phase 3–5 Production Integration Proposal

### 미해결 한계 및 잔여 평가 격차
1. 소규모 데이터셋(25건) 및 합성 경계 케이스(7건) 의존 → 라이브 DB 기반 시장 실거래·PF 공시·`discover`/`reassess`/`precedents`/`cohort_reselection` 실제 응답에 대한 추가 검증 필요.
2. LLM Judge의 관대함 가능성(100/100 포화) → 프로덕션 도입 전 도메인 실무자(수주 영업 담당자) 블라인드 리뷰 필수.
3. `conclusion.text` 서두의 고정 면책 문구 반복 및 `stale` 경고의 `conclusion` 내 노출 보강 필요.

### Phase 3–5 프로덕션 통합 제안 (구현 범위 제한안, 본 PR 미구현)

- **선정 모델 및 설정**: `gemini-3.5-flash-lite`, Vertex AI `global` ADC(`services/ax/gemini.py:generate_json` 재사용), `thinkingLevel=MINIMAL`, `temperature=0.0`, `maxOutputTokens=2048`, `timeout=(3, 15)`.
- **선정 입력 표현**: **Representation B (Compact Report / Result JSON)** — 단일 소형 결정론적 모듈(`services/ax/interpretation.py`, 예상 약 200–250 LOC)로 구현. 기존 `review.py`의 `METRICS`/`STATUS_LABELS`와 `gemini.py:generate_json`을 재사용.
- **제안 출력 계약**:
  ```json
  {
    "status": "supported | fallback_deterministic",
    "conclusion": { "text": "...", "evidence_refs": ["E01"] },
    "insights": [{ "text": "...", "evidence_refs": ["E02"] }],
    "risks": [{ "text": "...", "evidence_refs": ["E03"] }],
    "follow_up": [{ "text": "...", "evidence_refs": ["E04"] }],
    "evidence_map": { "E01": { "table": "...", "label": "..." } }
  }
  ```
- **통합 지점**: `controller.py:execute_composite()` 및 `workflow.py:execute_global()`의 최종 응답 조립 직전(결정론적 실행 및 `update_composite_review()` 완료 후, **적격 요청당 최대 1회 호출**).
- **적격 요청(해석 실행)**: `review`, `comparables`, `preliminary`, `diagnose`, `adjust`, `economic_search`, `cohort_reselection`, `discover`, `compare_projects`, `reassess`, `precedents`, `exception_alternative` 중 최소 1개 작업이 `supported`/`partial`/`infeasible`/`blocked` 결과를 반환한 복합·단일 요청.
- **비적격 요청(해석 미실행)**: `path='document'`(자체 초안 호출 존재), `path='preliminary_apply'`(상태 변경 승인), `needs_clarification` 단독 응답(추가 질문 대기), `out_of_scope`/`unsupported` 단독 응답, 단순 이전 보고서 행 조회(`presentation_only=True` 단독).
- **서버 측 근거 검증 및 폴백**:
  1. 응답 내 모든 `evidence_refs`가 서버 생성 `evidence_index`에 존재하는지 결정론적 검증(무효 ID 1건이라도 존재 시 폐기).
  2. 타임아웃(15초 초과), HTTP/파싱 오류, 무효 참조 발생 시 **기존 결정론적 상태 요약(`statusLabels` + `progress`)으로 무중단 폴백**하며 기존 `review`/`results` 데이터를 보존.
  3. `stale_sections`가 존재할 경우 서버가 `interpretation.stale_warning = True`를 함께 부착하여 대화창과 보고서 워크스페이스 모두에 미갱신 배너를 강제 노출.
- **단일 해석 재사용**: 백엔드가 생성한 단일 `interpretation` 객체를 프론트엔드 `ax-session-store.ts`가 받아 **대화 영역에는 `interpretation.conclusion.text`**, **보고서 워크스페이스에는 전체 구조(`conclusion`, `insights`, `risks`, `follow_up` + 근거 툴팁)**를 동일 객체로 렌더링(추가 모델 호출 0회).
- **예상 추가 비용·지연**: 요청당 약 **+2.5~3.5초**, 약 **\$0.0012/요청** (월 10,000건 기준 약 \$12).
