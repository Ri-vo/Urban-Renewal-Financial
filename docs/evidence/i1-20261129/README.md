# I1 사전 수락 감사 · 2026-11-29

[I1 원본 업무](https://app.notion.com/p/2c917e46209283edb40101069efa265e). **전체 I1 수락은 BLOCKED/진행 중**이다. 이 보고서는 사용자 시각 검토 전의 기술 감사이며 출시 승인, 운영 DB 검증, 실사업 금융·법률 검증이 아니다.

## 입력과 재사용

- 감사 기준 main: `bd75b3386c7a65a33b745e698aba201b4a18dfc7`. 이 PR의 프런트 수정까지 포함한 소스 지문은 [frontend-inventory.json](frontend-inventory.json)의 `source_tree_sha256`에 기록했다. 보고서가 포함된 PR의 head/merge SHA는 GitHub에서 확인한다.
- 현재 승인 제품 사양: [Product Specification](https://app.notion.com/p/d2817e4620928346b9a381b93fd7f1eb), [디자인 구현 원본](../../design/peak-v0.4/IMPLEMENTATION.md). 111개 디자인 ID는 [design-checklist.csv](design-checklist.csv)에 색인했다. **색인과 모듈 연결은 항목별 시각 PASS가 아니다.**
- GitHub 현재 조회에서 #210, #211, #215, #216, #219는 병합 완료. 이 기능을 다시 구현하지 않았다. #213 사업관리 DB 분리 테이블은 Draft/미병합이며 이 PR에 복사하거나 대신 병합하지 않았다.
- #219의 승인된 Screening 문서 요청/업로드 제거를 반영했다. 이전 디자인 S07/S08은 NOT INCLUDED이며 연결 결함으로 재구현하지 않는다.
- 검증 환경: Windows, Python 3.13, Node 24.21.0, React 19.2.7, IAB Chromium 1440×1000. CI Node 22와 실제 운영 환경의 동일성은 주장하지 않는다.

## 수정 및 직접 검증

| 발견 | 조치 | 직접 결과 |
| --- | --- | --- |
| 기본 Python 회귀가 management/source_geo 디렉터리를 수집하지 않음 | root 검증 목록에 추가하고 목록 누락 방지 테스트 추가 | 새 root가 559건을 수집. 557 PASS / 1 FAIL / 1 SKIP |
| 개발 의존성만 설치하면 Source & Geo 테스트 수집 시 psycopg 누락 | 현재 Source & Geo의 고정 버전 3.3.8을 개발 의존성에 추가 | 수집 오류 해소. 일회용 PostgreSQL 연결 검사는 미설정으로 SKIP |
| atlas-layers의 2개 단위 테스트가 npm 기본 목록에서 누락 | 기본 테스트에 추가 | 새 초점 회귀 포함 프런트 138 PASS |
| 일반 관리 편집 취소/저장 후 초점이 BODY로 유실 | 편집을 연 버튼 식별자와 사업 ID를 기억하고 저장 후 재조회/재마운트를 기다려 복귀 | 실제 브라우저 일정 취소·저장, 위험 Escape 복귀 PASS. 회귀 테스트에서 비활성 버튼·재조회·사업 전환·이전 사업 지연 완료 검사 |
| 위험의 '원인 일정'에 위험 설명이 표시됨 | milestone_id로 연결된 실제 일정명 표시. 연결 없음 별도 표시 | 변경한 'I1 수정 일정'과 화면의 원인 일정 일치 |
| 저장된 판단이 있어도 무조건 스냅샷 미지원 안내 | captured 응답이면 읽기 전용 근거 확인 안내 | typecheck/build PASS. 이번 브라우저 fixture는 미지원 분기만 제공하므로 captured 문구의 실브라우저 검사는 미실행 |

## 실행 결과

| 검사 | 결과 및 한계 |
| --- | --- |
| `python -m tools.verify core`의 compile/c1/dev1/r2/r3 | compile PASS, c1 46 PASS, dev1 50 PASS, r2 38 PASS, r3 65 PASS / 1 SKIP. 최초 root는 psycopg 수집 오류였고 의존성 추가 후 별도 재실행 |
| `python -m tools.verify root` | **FAIL: 557 PASS / 1 FAIL / 1 SKIP, 132 subtests PASS**. 실패는 `tests/test_p33_product.py::test_concurrent_maximum_grid`의 `p33_budget_exhausted` |
| P33 실패 단독 재현 | 동일 257개 그리드 동시 계산에서 기존 6초 예산 초과, 1 FAIL / 14.76초. 시간 제한·검사를 완화하지 않음. P33/계산 구현은 이 PR에서 변경하지 않음. 선택 기능의 포함/이월 여부와 성능 해결은 I1 잔여 판정 |
| management/source_geo 직접 검사 | `python -m pytest services/management services/source_geo -q`: 54 PASS / 1 SKIP. root와 중복인 결과이므로 합산하지 않음 |
| 프런트 | `npm run typecheck`, `npm run build`, `npm test`: PASS / PASS / 138 PASS. 기존 지도 청크 크기 경고 유지 |
| HTTP 소비 계약 | RT1 계약/상태/HTTP, D11, DEV8 rebind, FS4 spatial, RV1, Site identity 실행 그룹 PASS. 합성/Recorded 로컬 HTTP이며 실자료 공급 성공이 아님 |
| 정적 감사 | `node tools/i1_frontend_inventory.mjs docs/evidence/i1-20261129/frontend-inventory.json`: 상대 import 미해결 0, npm 목록 밖 `.test.ts` 0 |

PowerShell 재현 시 개발 의존성을 설치하고 각 명령을 해당 저장소/프런트 폴더에서 실행한다. 로컬 격리 의존성 경로는 `PYTHONPATH`로 주입했다. 하위 Python에서 누락된 `GIT_CONFIG_VALUE_0` 때문에 기존 `git show` 검사가 실패한 첫 시도는 셸 주입 환경 오류였다. 후속 root는 **해당 프로세스에서만** `GIT_CONFIG_COUNT=0`으로 실행했으며 사용자 Git 설정 파일과 원본 작업 디렉터리는 변경하지 않았다. 실패를 숨기거나 PASS에 포함하지 않는다.

## 실제 브라우저 관찰 기록

동일 소스의 production build + 실제 Review Handler + 임시 MemoryRepository를 사용했다. 운영 데이터는 쓰지 않았다. 아래 절차는 실행 관찰 기록이며 독립 화면 캡처 11장의 시각 승인이나 자동 브라우저 러너로 제출한 증거는 아니다.

| 경로 | 관찰과 판정 |
| --- | --- |
| Excel 생성→다운로드 | 가정 계산 후 필수 시트 고정, 선택 시트 해제, 수동 판단/메모 입력, 생성 중→준비→실제 XLSX 다운로드 PASS. 생성 파일 33,816 bytes / 7시트 / SHA256 `661e463e7de04b14e993bb2246dd1dc38900b3ca7e5e256a8e6a503f26153d89` |
| 다운로드 내용 | openpyxl로 시트 열기 PASS. '심사 요약' B39의 `=2+2` 메모는 수식이 아닌 문자열(`s`)로 보존 |
| Excel 취소·stale | 준비된 내보내기 취소→취소 안내, 금리 변경→이전 결과·내보내기 은폐 및 재계산 안내 PASS |
| 관리 편집 | 일정 생성 취소(추가 일정 0), 기존 일정명/예상일 수정 저장·이력, 위험 종료 근거 누락 거절·입력 보존, 정상 위험 담당/조치 수정 PASS |
| 실제 0·격리 | 2026-11 payments 확인값 0 저장·재조회·사업 왕복 후 0 유지, 미입력/미산정과 구분 PASS. A는 전망 v3→v7, 기준계획 v1/원본 baseline 불변. B는 전체 프로젝트 응답이 초기값과 동일 |
| 편집 초점 | 새 코드에서 일정 취소→`pm-milestone-create`, 저장 후 재조회→`pm-milestone-edit`, 위험 Escape→`pm-risk-edit` PASS. 1440px 위험 화면 수평 overflow 없음, 브라우저 console error 0 |
| 관리 전망 재계산 | 수정 후 기존 결과를 재계산 필요로 숨김→명시 재계산→손익 562/최대 차입 300/부족액 0 복원. 실적 반영 집계는 미산정 유지, 기준계획 불변 |
| 대표 검토 경로 | Landing 업무 시작→후보 탐색→Recorded 고척4 선택→미검증 가정 확인→Screening 7축/법적 미판정→물량 건축면적 2500→2600→Finance 재계산→A/B 표→Decision PASS |
| 대표 결과 경계 | 고척4 식별 자료와 합성 금융 3개월·원 단위 fixture를 구분. 이익 562, 상환 전 최대 차입 300, 종료 현금 192는 실제 사업 추정치가 아님. 건축면적 변경이 공사비 기준면적을 자동 변경하지 않음 |
| 복합 스트레스 부정 | 확인 전 비활성, 일반분양만 선택하면 일부 수납 지연 미지원, 전체 선택·2026-11 시작이면 2027-02~04 기간 밖 수납을 보여 주며 계산 차단 PASS. 그 상태가 Decision에도 전달됨. 기간을 늘린 양성 결과의 이번 실브라우저 검사는 미실행 |
| 판단 | 수동 보류·검증 메모 저장→현재 조건 판단 표시 PASS. 제안으로 보관하지 않은 검토의 관리 등록은 비활성. 동일 탭 임시 저장과 영구 보관의 차이를 안내 |

월 입력 자동 `fill`만으로 React 변경이 전달되지 않는 도구 경계가 있었으며, 실제 키보드 위/아래 입력을 거쳐 조건 활성화와 서버 응답을 확인했다. 이를 제품 장애로 집계하지 않는다. 작업 후 새로 만든 브라우저 탭 두 개와 임시 viewport 설정을 정리했고 기존 사용자 탭은 닫지 않았다.

## 연결·Dead Code·데이터 감사

[기능 삼자 대조표](features.md)와 [정적 import/API 목록](frontend-inventory.json)을 함께 읽는다. Integrated는 연결 존재를 뜻하며 모든 상태 수락 PASS를 뜻하지 않는다.

- 현재 제품 진입점에서 115개 TS/TSX/CSS 중 93개 도달. 나머지 22개는 preview 20개, 공간정보 lab 1개, preview가 사용하는 PlanViews 1개다. 동적 import를 포함한 보수적 목록이며 연구/디자인 재현 목적을 확인하지 않고 삭제하지 않았다.
- 제품→preview 의존 7개: 5개 기능의 공용 primitives와 main의 tokens/product CSS. 실제 제품 의존이므로 'preview 전체 미사용' 판단으로 삭제할 수 없다. 공용 계층 이동은 별도 정리 후보다.
- API client의 `diagnoseRatio`는 제품의 직접 호출이 확인되지 않았다. `/api/b2/evaluate`의 내부 진단/연구·테스트와 구분해 Backend-only 후보로 남긴다. API 삭제나 법적 Rule 활성화 근거가 아니다. API consumer 텍스트 검색은 완전한 실행 call graph가 아니다.
- `Landing content.screens`는 렌더 소비가 확인되지 않는 남은 데이터 후보다. 원본 디자인·연구 자산과 legacy CSS의 의미적 중복/미사용 export·분기 전체 증명은 미완료다. CSS 삭제를 추측으로 수행하지 않았다.
- Recorded 선택은 `selection.py`→`factory.py`의 미검증 초기 Plan/Finance를 사용한다. 이번 브라우저에서 명시 확인·원 단위 가정·법적 미판정 안내를 직접 확인했다. 실제 사업 데이터→계산 정합성/외적 타당성은 검증하지 않았다.
- `sources.py`의 Recorded 조회 평가일은 `2026-11-06`으로 고정. 과거 오프라인 replay 계약이며 오늘의 Live 최신성 검증 근거가 아니다. 날짜를 현재로 바꿔 과거 증거를 새 관찰처럼 만들지 않았다.
- 제안/임시 판단은 sessionStorage, 관리 fixture는 메모리, Source & Geo는 설정에 따른 file/Postgres 소비다. #216 코드 병합은 운영 DB 적재/권한/재시작/복구 성공의 증거가 아니다. #213의 미병합 구현을 현재 서버 소비로 주장하지 않는다.
- 기존 법적 Rule OFF/needs_expert, geometry/권리 미확인, null/zero, stale 은폐를 보존했다. 새로운 경제적 가정·법적 판단·데이터 권한을 승인하지 않았다.

## 남은 수락과 I2 인계

1. **기술 FAIL:** P33 최대 그리드 동시 계산의 6초 예산 초과를 해결하거나 선택 기능의 이월/노출 범위를 명시하고 재검증한다. 이 PR의 편집 초점/검증 수집 수정과 별도 원인이다.
2. **사용자 화면 확인:** 11개 승인 화면과 실제 화면의 배치·문구·글자 크기·시각 위계, 정상/부분/실패/미지원 상태의 이해 가능성. 111개 색인만으로 완료 처리하지 않는다.
3. **접근성/추가 경로:** 전체 키보드 순서·스크린리더·명암비, 스트레스 양성 경로, P32~35의 적용 가능한 실제 화면 교차 경로 및 아직 미실행인 디자인 상태. 이번 편집 초점 검사만으로 전체 접근성 PASS를 선언하지 않는다.
4. **환경 증거:** 실제 Source & Geo/지도 공급·관리 영속성·재시작·복구는 해당 소유 작업의 현재 기록과 대조한다. 승인 출시 범위의 필수/의도적 미포함을 구분하며 모든 DB 전환을 일괄 새 Gate로 만들지 않는다.
5. **최종 동결:** 최종 포함/이월 및 정확한 통합 SHA에서 적용 검사를 확정하고 [I2](https://app.notion.com/p/6dc17e46209283538c0e01bd8a560470)에 PASS/FAIL/BLOCKED/NOT INCLUDED와 잔여 위험을 인계한다. 코드 병합은 I1 Done·출시·배포와 별개다.
