# MF2 후속 위험 직접 등록 검증 및 디자인 인계

[공식 과업](https://app.notion.com/p/f8e08021f04083a6816201b3bf7c8331) · [디자인 세션](https://app.notion.com/p/60508021f04083b5aff001a7f5370116)

기준 main `563a197e97f7dfe61c64d1f30e50be8f186973d2`. #170·#180·#201·#207·#208 병합 확인. 다운로드본의 Git blob 1,530개 일치. Windows 11, Python 3.12.10, 합성 제안, Chrome 1440 CSS px, 메모리 저장소.

## 화면과 계약

- `ProjectManagement.tsx`의 위험·조치 탭에서 `RiskCreateForm`을 연다. props는 열린 시점의 `project`, 현재 프로젝트의 `changes`, 쓰기 상태 `busy`, 닫기 `onCancel`, 기존 프로젝트별 쓰기 잠금에 연결하는 `onSave`, 신규 위험 선택에 쓰는 `onCreated`다.
- 원인·영향·등록 사유를 입력하고 상태를 선택한다. 조치 상태는 `pending`으로 초기화한다. 담당자·기한·대응 조치·일정·변경 이력·재무는 생략할 수 있으며, 13개 키를 요구하는 요청 계약에 따라 빈 값은 null로 전송한다. 종료를 선택하면 종료 근거가 필요하다.
- `POST /api/management/projects/{id}/risks`의 ID는 서버 관리 사업 ID이며 `expected_version`은 열린 시점 또는 409 뒤 확인한 전망 판본이다. 200 응답의 위험 ID와 필드를 현재 사업 GET 및 history GET의 생성 이력과 대조한다. 생성 시 전망 판본은 1 증가한다.
- 저장 중에는 동일 사업에 추가 저장을 보낼 수 없다. 취소는 변경 없이 버튼으로 초점을 되돌린다. 409는 최신판을 조회하고 확인 후 수동 재시도한다. 저장소 미설정 503에서는 입력을 보존한다. 전송 결과가 불명확하면 목록과 이력에서 일치 후보를 찾아 표시하고 해당 입력의 재전송을 잠근다. 응답을 잃은 건은 내용이 일치해도 생성 확인으로 표시하지 않는다.
- 기존 MF2의 세 탭과 위험 담당·기한·조치·종료 경로를 유지한다. 서버 API와 저장소에는 변경이 없다.

## 검증

| 실행 | 결과 |
| --- | --- |
| `npm.cmd --prefix frontend run typecheck`, `npm.cmd --prefix frontend run build` | 통과 |
| `npm.cmd --prefix frontend test` | 121개 통과 |
| `python -m unittest services.management.test_service services.management.test_comparison services.management.test_finance_comparison services.management.test_pf_schedule services.management.test_registration_decision services.management.test_store` | 10개 통과 |
| `python -m pytest -q tests/test_review_management_mode.py` | 변경 전 Windows PowerShell에서 실제 루프백 3개 통과 |
| `python -m tests.mf2_browser` | 변경 전후 Windows Chrome 회귀 통과. 일부 GET 응답 전송 중 WinError 10053 로그가 있었고 최종 성공 출력 확인 |
| `python -m tests.mf2_risk_create_browser` | Windows Chrome에서 종료 코드 0. 아래 화면 및 HTTP 검증 통과 |

신규 브라우저 테스트에서 실제 메모리 HTTP 200·409, 동시 제출 1건, 취소 0건, 필수값·종료 근거 차단, A/B 별도 ID 및 위험·이력 격리, 교차 사업 일정·변경·재무 참조 거절을 확인했다. 성공 응답과 재조회 목록·판본·생성 이력이 일치했고 새로고침 뒤 새 위험을 확인했다. 503은 Playwright가 저장소 미설정 응답을 반환해 입력 보존과 복구를 검증했다. 응답 유실은 서버에서 저장한 뒤 응답 차단과 서버에 전달하기 전 요청 차단 두 가지로 재현했다. 운영 DB, 운영망 장애 및 실제 지적 데이터는 검증 범위 밖이다.

## Chrome 화면

- [최소 등록 폼](01-form.png)
- [필수 입력 오류](02-required.png)
- [409 최신 판본 확인](03-conflict.png)
- [503 및 입력 보존](04-unavailable-draft-retained.png)
- [서버 등록 성공·목록·상세·이력](05-success-list-detail-history.png)
- [응답 유실·일치 후보](06-lost-response.png)
- [응답 유실·일치 후보 없음](07-unconfirmed-no-candidate.png)
- [재진입 후 저장된 재무 근거](08-finance-after-reentry.png)

## 참조 계약 재검증

같은 합성 사업지의 독립 사업 A/B에서 메모리 HTTP로 각각 계산 결과를 만들었다. A의 신규 등록 폼에서 A의 일정·변경 이력·재무 계산을 선택했다. POST 본문·200 응답·사업 재조회·변경 이력·재진입 화면에서 참조를 대조했다.

B에서 실제 발급된 일정 ID, 변경 이력 ID, 재무 계산 ID를 A의 등록 요청에 각각 넣었다. 기대 결과와 실제 결과는 모두 HTTP 400 `invalid_reference`였고, A/B의 사업 및 이력에 변화가 없었다. [실제 참조별 결과](reference-results.json)

변경 후 `python -m tests.mf2_risk_create_browser`는 Windows Chrome 1440 CSS px에서 종료 코드 0이었다. 일부 GET 응답 전송 중 WinError 10053 로그는 발생할 수 있다. 제품 코드 변경은 없으며 테스트와 화면 증거를 갱신했다.
