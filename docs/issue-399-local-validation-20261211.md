# #399 로컬 결함 수정·검증 (2026-12-11)

## 기준 및 범위

- 기준 main: `c894638a6e18f4c90e5384d04fc6c71782bb657e`.
- 격리 브랜치: `fix/399-observation-export-20261211`.
- 기존 #438/#439 구현을 재사용했다. #437을 병합하거나 cherry-pick하지 않았다.
- 제품 변경은 공사비 입력 helper와 Excel projection 두 파일이다. FinanceAssumptionForm/FinanceEvidenceSurface/DecisionBrief 및 #404 디자인 파일은 수정하지 않았다.
- 병합·배포·원격 push·운영 DB 접속/쓰기·권한 변경을 수행하지 않았다.

## 원천 숫자·의미 보존

`construction_observed_evidence.input_snapshot`에 최초 편집 전 단가, 도급총액 근거 객체,
지정면적/면적 기준, 관측/가정 총연면적, 개발안 근거 상태, 금융비 의미 선언을 복사한다.
후속 편집 및 단가/총액 전환에도 최초 객체를 보존한다. VAT 미확인·금융비 null·명시적 0을
가정의 확정값으로 바꾸지 않는다. 보존한 개발안 가정은 실제 계약 면적으로 격상하지 않는다.

메타데이터만 남은 기존 저장본의 원 숫자는 복구할 수 없으므로 현재 가정으로 소급 채우지 않는다.
기존 request/input_hash/계산 snapshot/저장·복원 경로를 사용하고 DEV1 계산 입력은 변경하지 않았다.

## Excel 원천 근거 전달

기존 “출처 및 판본” 시트에 적용 가정과 분리된 원천 관측 표를 추가했다.
원 단가/총액/면적, 상태/출처/기준일, VAT·금융비 미확인 상태를 표시한다.
기존 source/record/관측 객체의 출력권한이 허용한 경우만 원천값을 내보낸다.
권리 미확인·제한 자료는 제한 상태만 표시한다. 저장되어 있다는 이유로 재배포 권한을 추정하지 않는다.
자료에 권한 근거가 없는 실제 사례는 #425에서 해당 근거를 확인해야 한다.

기존 텍스트 보안 처리, 수식/외부 링크 방지, 원 단위 수치 정밀도 처리를 재사용했다.
현재 계산 가정으로 과거 원천 숫자를 만들어 넣지 않는다.

## 기간 미입력 부분 Excel

`scenario.periods=null`인 유효 부분 Run의 horizon을 출력 내부에서 빈 목록으로 안전 처리한다.
독립 매출과 동일 binding을 유지하고 기간 시작/종료/개월 수는 공란과 미산정 사유로 출력한다.
임의 기간·월별 금융비·전체 금융 원장·차트를 생성하지 않는다.
빈 기간 목록 `[]` 입력은 기존 계산 계약대로 오류로 거부한다.
P8 semantic_reason 허용 목록 및 Risk/역산/Decision/Management 적격성 관문은 변경하지 않았다.

## 수정 전 main 재현

새 회귀 테스트만 감사용 원본 main snapshot에 복사하여 다음 실패를 직접 확인했다.

- 프런트 회귀 6건 중 원 숫자·면적 보존 및 총액 보존 **2 FAIL / 4 PASS**.
- Excel 새 표적 회귀 **5 FAIL / 11 deselected**:
  기간 null TypeError, 허용 원천 표 누락, 제한/미확인 권리 상태 누락, legacy 원천 표 누락.
- 제품 코드와 테스트를 함께 바꾸고 성공만 확인한 것이 아니라 수정 전 결함 재현까지 대조했다.

## 최종 검증

| 검사 | 결과 |
|---|---|
| Python X1·복원·Excel·Management·기록/합성 Finance | **67 PASS + 14 subtests PASS**, FAIL/SKIP 0 |
| 프런트 표적 회귀 (신규 공사비 6건 포함) | **47 PASS**, FAIL/SKIP 0 |
| #404 C안·A안 기존 회귀 | 위 47건에 포함하여 통과 |
| TypeScript `npm run typecheck` | exit 0 |
| `npm run build` | exit 0 |
| `git diff --check` | 통과 |

백엔드 명령:

```text
python -m pytest -q -p no:cacheprovider services/x1_consumer/test_session.py tests/test_restore_evidence.py tests/test_investment_export.py services/management/test_registration_decision.py tests/test_finance_data_integration.py
```

프런트 디렉터리 명령:

```text
node --import tsx --test tests/construction-observation-399.test.ts tests/finance-schedule.test.ts tests/finance-data-integration.test.tsx tests/finance-evidence-404.test.tsx tests/semantic-display-296.test.ts tests/peak-management-finance.test.ts
npm run typecheck
npm run build
```

환경: Node v24.21.0, Python 3.13, tsx 4.23.15, zod 4.6.7, pytest 9.0.2.
Python 로컬 의존성 경로를 PYTHONPATH에 추가하고 PYTHONDONTWRITEBYTECODE=1로 실행했다.
처음에는 로컬 의존성에 react-test-renderer/타입과 한글 폰트가 없어 타입 검사·빌드가 실패했다.
저장소에 선언된 동일 버전(19.2.7 / 19.1.0 / 5.3.1)을 기존 로컬 폴더에서 격리 node_modules로
복사한 후 위 최종 검사를 통과했다. package.json/lockfile 및 다른 작업 폴더의 의존성은 변경하지 않았다.
빌드에는 기존 라이브러리 주석·큰 chunk 경고가 있으나 오류는 없다.
첫 기간 [] 테스트는 기존 계약에 어긋난 fixture였으므로 기존 오류 거부 회귀로 분리했다.

원시 로그: PEAK/issue-399-audit-20261211/ 아래
`fix-python-tests.log`, `fix-frontend-tests.log`, `fix-typecheck.log`, `fix-build.log`,
`fix-baseline-python.log`, `fix-baseline-frontend.log`.

## 남은 수락 경계

- 본 결과는 GCP 없는 기록/합성·메모리 검증이며 실제 운영 검증을 대신하지 않는다.
- #425: 배포 SHA/컨테이너 digest, 실제 DB 활성 판본·사업지 대응, 실제 고척4/신당10 동일 Run의
  화면/지원 Excel, 기존 운영 500의 서버 로그, 배포 후 사용자 화면 수락은 미검증.
- `semantic_classification_required` 등 다른 의미 사유의 P8 독립 지표 허용 범위는 이번 세 결함과 별도 잔여다.
- 관측 객체의 권리가 미확인인 경우 원천값을 Excel에서 숨기는 동작은 유지한다.
- #399 전체 또는 #425 완료를 주장하지 않는다.

