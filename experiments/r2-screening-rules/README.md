# R2 Screening Rules — bounded experiment

국내 정비사업의 **한 개 정량조건에 대한 사전검토** 실험이다. 인허가·법적 적합성·투자/PF 승인을 판단하지 않는다. 실사업지 활성 규칙은 **0개**다. 고척제4구역은 BCR/FAR 모두 `needs_expert`, 적용 상한과 산정 결과는 null이다. 합성 테스트 통과를 법적 검증으로 해석하지 않는다.

## 통합/활성화 경계 (2026-11-05)

이 실험 코드는 검증·추적 가능한 비활성 규칙 구현으로서 main에 보존할 수 있다. **코드 병합은 실사업지 법적 Rule 승인 또는 서비스 활성화를 의미하지 않는다.** 실제 활성 규칙은 0개이며 고척4구역 BCR/FAR는 `needs_expert`를 유지한다. 법규 근거 Source of Truth는 Notion R03, 적용/변경 승인 책임은 RG1, 독립 검증은 V1, 서비스 연동은 B2/X1에서 관리한다. 법적 적용 범위가 증명되고 권한 있는 승인 및 독립 검증이 완료되기 전에는 실제 정량 Rule을 활성화하지 않는다.

## 실행

Python 3.12.12에서 검증. 엔진·오프라인 재현·테스트에는 외부 패키지/인증키가 필요 없다. 저장소 루트에서:

```powershell
python -m unittest discover -s experiments/r2-screening-rules/tests -v
python experiments/r2-screening-rules/run.py
```

`run.py --output <새 JSON 경로>`로 결과를 저장할 수 있다. checked_at은 실행 시각이며 snapshot_digest는 입력·근거·규칙·엔진 버전에 대해 결정적이다. 보관 결과는 `reports/gocheok4_results.json`.

## 원문 취득 / 독립 대조 재현

공식 URL의 공개 파일만 읽는다. 첫 제한환경 소켓 오류도 evidence/access_failure_manifest.json에 보존했다. 실제 네트워크 허용 후 받은 응답 해시·URL·시각·형식은 evidence/source_manifest.json에 있다. HTTP 200인 다른 공고/빈 화면은 제목·본문을 확인하기 전 근거가 아니다. 최신성 전체 확인을 자동 보증하지 않는다.

```powershell
python experiments/r2-screening-rules/acquire.py --output experiments/r2-screening-rules/evidence/reprobe-new
python -m venv experiments/r2-screening-rules/.venv
experiments/r2-screening-rules/.venv/Scripts/python.exe -m pip install -r experiments/r2-screening-rules/requirements-evidence.txt
experiments/r2-screening-rules/.venv/Scripts/python.exe experiments/r2-screening-rules/audit_sources.py --raw experiments/r2-screening-rules/evidence/reprobe-new
```

취득물은 Git 제외. 원문 전체 재배포 허락을 가정하지 않고, 개인정보가 있는 구보/HWP와 렌더링을 커밋하지 않는다. 파생 관측은 필요한 사업 면적·수치와 출처만 보존한다. `audit_sources.py`는 저장 응답 해시, HWP/PDF 양쪽 면적표, 조례 제44/48조 수치를 확인한 후 관측·실사례 fixture를 재생성한다. 같은 고시의 두 배포형식 대조이며 독립 전문가 판정이 아니다. 공공 사이트 URL/링크 순서·내용이 바뀌면 실패할 수 있으므로 새 원문을 수동 확인하고 manifest와 locator를 갱신한다.

## 입력·출력 계약과 신뢰 경계

`screening.py`의 frozen dataclass가 R2 실험 계약 v1이다. Product Specification/X1 확정 스키마를 변경하지 않는다. `from_payload`는 dataclass 필드 구조를 복원하는 내부 adapter이며 외부 서비스의 요청 검증기나 인증 수단이 아니다.

| 객체 | 필수 의미 |
| --- | --- |
| RuleDefinition | rule/version, 관할, 사업유형, site/parcel/zoning 범위, plan version/notice, 시행일부터 종료일(종료일 제외), reviewed_until, 법정 면적 정의, BCR/FAR 분자·분모, 임계값, 법적 출처·적용 검토 근거 |
| ScreeningInput | 같은 site/parcel/plan/관할/기준일의 법정 산정면적(m2·10진 문자열), Evidence, 변경계획 확인 상태, 특례/조건/출처 충돌 |
| Evidence | ID, HTTPS 원문, 조항/쪽/표 위치, 원응답 sha256, 자료 기준일, timezone 포함 조회시각, observed/derived/assumed/unknown, site/plan 범위 |
| ScreeningResult | outcome와 freshness 분리, 이유 전체, 원문 trace, input/legal evidence IDs, 입력 snapshot digest, rule/plan/site version, checked_at, 값/상한/비교(미판정이면 null), 다음 조치·고지 |

`RuleDefinition.activation=reviewed`는 **신뢰된 서버측 등록부에서 별도 법적 적용 검토를 거쳐야 하는 표시**다. JSON의 reviewed=true와 같은 사용자 주장을 승인으로 취급하면 안 된다. 이 저장소에는 실제 reviewed 등록부나 외부 입력 활성화 API가 없으며 CLI도 활성화된 실사업지 fixture를 거부한다. 합성 규칙은 기본 차단되고 테스트 전용 명시 인자와 `synthetic:` site에서만 계산한다.

자동 계산 전 national_law / ordinance / plan_chain / area_definition / exceptions / transitional_provisions 각각에 근거를 연결해야 한다. 미확정 법적 대지면적을 정비구역면적이나 GIS 면적으로 대신하지 않는다. 총연면적을 FAR 산입연면적으로 바꾸지 않는다. 본 엔진은 개별 면적의 법정 산입/제외를 자동 추출하지 않는다. observed/derived는 출처 인식 상태이며 그 자체로 법적 검증 완료를 뜻하지 않는다. assumed/unknown 입력은 계산을 차단한다.

## 상태와 변경

- `precheck_pass` / `precheck_fail`: **그 한 조건**의 한정 수치비교. 후자는 사업 전체 법적 불가가 아니다. 정확한 유리수 교차비교로 판정하고 반올림은 표시에만 사용한다.
- `unknown`: 자료·관할·면적·효력 불명. `needs_expert`: 복합 용도지역·특례·상충·미지원 규칙. `conditional`: 알려진 미충족 조건. 조건부 결과에도 값/상한을 노출하지 않는다.
- `freshness=stale`: 계획 버전 변경·기존 효력 종료·검토 지식시점 초과 또는 snapshot 변경. 결과는 unknown이며 이전 pass/수치 재사용을 막는다. 버전명이 같아도 값/근거 해시가 바뀌면 `invalidate`가 stale로 전환한다.
- `freshness=unverified`: 현재 적용 확인이 완료되지 않은 결과. `current_snapshot`은 검토된 입력 snapshot에 대한 결과이며 실시간 법령 모니터링 의미가 아니다.
- 새 법령/고시의 **자동 탐지 서비스는 미구현**. 확인된 변경을 새 rule/input/evidence로 전달해야 한다. `reviewed_until` 이후는 재검토 전 차단하며 현재 조문을 과거 인가에 역적용하지 않는다.
- unsupported / applicability 불명인 경우 자동 `not_applicable` 판정도 하지 않는다. outcome 타입은 후속 호환성을 위해 보존하지만 현재 엔진은 제외를 추정하지 않는다.

## 범위 / 영향

SC-03 BCR, SC-04 FAR의 제한 비교와 차단 로직, 근거 추적, stale, 실자료 관측 대조만 구현. 사용·접도·주차·높이·권리·특례 적용·금융/인허가 확정은 전문가 검토 또는 별도 모듈이다. Rule Matrix와 미완료 근거는 reports/RULE_MATRIX.md, 검증·병합 판단은 reports/VALIDATION.md.

시작 시 origin/main=1f72a87 (초기 README/.gitignore만 존재). R3 브랜치 69ff1dd와 미추적 .serena/잔여 폴더를 보존했다. R2는 이 폴더 안에서만 구현하며 R3를 가져오거나 수정하지 않는다. 기존 앱/공유 객체 구현이 없으므로 실제 Atlas/Finance 연결·X1 통합 회귀는 수행되지 않았다.
