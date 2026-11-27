# P32-FS 통합 및 검증

PR #191의 시작점은 `9134eb28`이며 검토 시 main은 `f12ffcac58229f32db074eda807a99c2a177d0ab`이었다. #184 head `31e016af`와 #185 head `61026e3`에 대해 `git merge-base --is-ancestor`가 모두 통과했다. 이전 두 연구의 거래·지적·공급 산출물을 현재 브랜치에서 재사용한다.

## 조회 및 상태 계약

- `GET /api/p32/market-evidence?site=gocheok4`는 이전 참고 조회 형태를 제공한다. 동적 필터로 `scope=primary|relaxed|district`, `months=6|12|24`, `radius_m`, `area_min`·`area_max`(전용㎡), `age_min`·`age_max`(계약 시 연식), `property_type`과 쉼표로 구분한 `include`·`exclude` 단지 ID를 받는다. 제품 기간은 12개월이다. 반경과 행정구는 별개이며 미등록 유형은 명시적 미지원이다.
- 제품 문맥에서는 `session_id`, `scenario_id`, `event_version` 및 재조회 시 `evidence_version`을 연결한다. 실제 기록에 검증된 전체 범위 및 판본 교차표가 없으면 409와 이유를 반환한다. 참고 조회는 현재 제품 Scenario와 분리한다. 합성 교차표는 공식 ID·관할·사업 범위·행정 판본을 모두 일치시킨다.
- 동적 결과는 `analysis.filters`, `summary`, `complexes`, `contract_window`, `included_district_months`, `evidence_version`, `sample_version`을 제공한다. 기존 24개월 연구 자료와 가정면적 근거는 각각 독립 필드에 있다. 행의 전용㎡당 가격과 단지 그룹을 사용해 통계를 다시 집계한다. 단지 집계에 나온 중앙값을 합성해 거래 중앙값을 만들지 않는다.
- HTTP 상태는 잘못된 입력 400, 알 수 없는 참고 키 404, 연결 또는 판본 불일치 409, 준비되지 않은 스냅샷 503이다. 자료는 파일을 원자적으로 갱신하고 판본이 바뀔 때 다시 읽는다. 누락 위치, 부분 자료, 적은 표본, 유효 빈 집합은 조회 결과 상태로 노출한다. 스냅샷의 로컬 거래 행은 응답에 첨부하지 않는다.

## 실제 자료 리플레이

기존 P32 보존본의 경로를 전달한다. 아래 `$basic`은 V-A 기본 거래 리플레이 자료다. `--env-file`을 지정하지 않아 외부 API를 호출하지 않는다.

```powershell
$p = 'tmp/p32-market'
$vb = '../p32-v-b/tmp'
$basic = '<보존된 V-A 기본 거래 폴더>'
python -B experiments/p32-v-a-market/spatial_replay.py --detail "$p/detail-housing-final" --reb "$p/reb-complexes.csv" --reb-history "$p/15106867.csv" --atlas ../../tmp/atlas-local-coverage-v1 --vworld "$p/vworld" --basic $basic --basic "$p/basic-busan" --scope experiments/p32-v-a-market/housing_anchor_scope.json --output "$p/market-p32-fs.json" --housing "$p/unused-holdout.json" --housing-review-only
python -B -m services.market_intelligence.build --bindings "$p/reference-bindings.json" --supply "$p/supply-extended.json" --competition "$vb/p32-v-b-competition-20261126.json" --market "$p/market-p32-fs.json" --occupancy "$vb/p32-v-b-final/occupancy.csv" --unsold "$p/unsold.json" --output "$p/backend-p32-fs.json"
$env:P32_MARKET_SNAPSHOT = (Resolve-Path "$p/backend-p32-fs.json").Path
```

기존 바인딩을 재생성할 때는 `experiments/p32-v-b/prepare_backend.py`에 기존 미분양 XLSX를 제공한다. 거래 행이 있는 스냅샷은 재생 산출물로 로컬에 보존한다. 데이터 없이도 같은 화면에서 명시적 unavailable 상태를 재현할 수 있다.

## Finance 및 인계

`POST /api/x1/sessions/{id}/market-price/preview`는 단일 타입·면적과 현재 근거·표본·Scenario를 검증하고 읽기 전용으로 확인 토큰 또는 비활성 이유를 제공한다. `.../apply`는 확인, 기존 operation ID, 최신 revision/event, 현재 계산 Run 및 서버 승인 근거를 다시 확인한다. 다른 승인 출처로부터 공급가를 가져오거나 탐색 중위가를 자동 적용하지 않는다. 현재 실제 스냅샷에는 확인된 제품 Site 교차표와 승인 중앙값이 없다.

일반 edit의 Plan 수정 판본 동작은 유지한다. 명시적 가격 채택은 지정된 일반분양 가격 행 하나를 Scenario에서 변경하고 Plan과 Screening 연결을 보존한다. 기존 revision·event, undo, idempotency 및 Run 무효화를 재사용한다. P33은 새 Run을 요구하며, P35는 기존 공식 고척 공급 코호트에 대한 참조이며 이전 event 요청은 409로 무효화된다. 참고·필터·미리보기·취소는 Finance 입력을 수정하지 않는다.

## 적용한 수용 검증

| 검증 ID | 증거 |
| --- | --- |
| M-T1–M-T2 | `tests/test_p32_market_analysis.py`의 독립 거래·단지 기대값, 기간·연식·면적·범위, 단지 포함·제외, 공간 결측·빈 집합 및 스냅샷 교체. 실제 보존 고척 12개월 기본 285건·23단지. 최다 거래 단지 제외 244건·22단지. |
| M-T3–M-T4 | 기존 P32 유형·금액·미분양·공급·청약 회귀를 재사용하고 화면에서 단위, 회차와 상태를 표시한다. 중복 공급 회차·불확실 공급 및 원천 근거는 기존 V-B 계약을 사용한다. |
| M-T5–M-T6 | 1440px 실제 스냅샷 위의 참고 자료 필터·단지 제외와 Finance 입력 불변. [P32-D 인계](P32_D_HANDOFF.md)에 제공 필드, 비활성 이유와 상태 예시를 정리했다. |
| IA-T1/T2 | 합성 B1의 정확한 공식 식별·관할·사업 범위·행정 판본, Site/Scenario 및 이벤트·근거 불일치 차단. |
| IA-T6/T7 | `tests/test_p32_adoption.py`의 합성 승인 및 HTTP 확인·취소·중복 명령·revision 충돌·재계산·Undo·P33/P35 이전 결과 차단. 실제 승인으로 사용하지 않는다. |

`tmp/p32-market/backend-p32-fs.json`을 준비한 상태에서 `npm run build` 후 `python -B -m tests.p32_fs_browser tmp/p32-market/backend-p32-fs.json tmp/p32-market/fs-browser`를 실행한다. Playwright 및 Chrome이 필요하다. 화면 테스트의 Finance 세션은 가정 검토용이며, 시장 값은 보존 거래에서 독립 Fraction 중앙값 산식으로 검산한다.

### 실행 결과 · 2026-11-27 KST

- `pytest` P32·Review·Atlas·P33·B1 관련 통합 실행 57개, V-A/B 17개, React Node 110개 통과. 기존 P32 56개는 적용 범위에서 유지했다. TypeScript 검사와 Vite 빌드 통과.
- Chrome 1440px에서 Finance·Atlas Inspector·Screening 진입 및 복귀, 보존 고척4 12개월 기본값, 6개월 142건·22단지, 최다 단지 제외 후 121건·21단지, 독립 중앙값 일치, 뒤늦은 응답 무시, 비활성 승인 CTA와 Finance 입력 불변을 확인했다. 결과와 화면은 로컬 `tmp/p32-market/fs-browser`에 있다.
- 합성 HTTP 테스트는 실제 운영 승인을 사용하지 않는다. 현재 공개 원천은 공식 Site 적용 판본 교차표 및 승인 중앙값이 없고, 이 버전은 검증된 경쟁 사업 연결을 제공하지 않는다. 전체 PF 및 출시 준비 판단은 기존 릴리스 게이트에 따른다.
