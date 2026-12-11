# #434 배포 실패 수정 — Google Auth wheel 잠금 해시

검증일: 2026-12-11 (Asia/Seoul)
기준 main: `398f52d7249c8aefd01f712efaf9e93aa927ba7f` (#434)
격리 브랜치: `fix/434-runtime-lock-20261211`

## 원인과 수정

Dockerfile의 python-deps 단계는 `--require-hashes --only-binary=:all:`로 설치한다. 그런데 google-auth 2.40.3의 잠금 해시는 `google_auth-2.40.3.tar.gz` 소스 아카이브의 SHA256이었다. pip가 선택한 `google_auth-2.40.3-py2.py3-none-any.whl`과 달라 빌드가 실패했다. 실제 배포 로그는 Expected `500c3a29adedeb36ea9cf24b8d10858e152f2412e3ca37829b3fa18e33d63b77`, Got `1370d4593e86213563547f97a92752fc658456fe4514c809544f330fed45a7ca`로 남았다.

[공식 PyPI 버전 메타데이터](https://pypi.org/pypi/google-auth/2.40.3/json)의 배포 파일 유형·해시를 읽고 wheel을 직접 받아 SHA256을 다시 계산했다. 메타데이터와 바이트 해시가 일치했다. #434에서 추가한 cachetools 5.5.2, pyasn1 0.6.5, pyasn1-modules 0.4.2, rsa 4.9.1도 같은 방식으로 확인했으며 기존 잠금 해시가 각 wheel과 일치했다.

따라서 google-auth의 해시 한 건만 올바른 wheel 해시로 고치고 파일명을 주석으로 명시했다. 패키지 버전, 해시 검증, wheel-only 제한, Docker 베이스, 인증 정책, ADC/API Key 분기, IAM 및 DB 설정은 바꾸지 않는다.

## 실제 빌드 검증

- 저장소의 동일 Dockerfile, 수정 잠금 파일, 고정 Python 3.12/Linux amd64 베이스로 별도 `python-deps` 이미지를 빌드: 성공.
- 전체 런타임 의존성의 해시 검증 및 `pip check`: `No broken requirements found`.
- 네트워크 없는 읽기 전용 임시 컨테이너에서 google.auth 및 google.auth.transport.requests import 성공, 설치 버전 2.40.3.
- 자격증명은 로드하지 않았고 Gemini/ADC 토큰 발급 API는 호출하지 않았다. 인증 실행·권한의 실측 완료로 대신하지 않는다.

## #399 및 AX 회귀

수정된 의존성 이미지의 Python 3.12에서 기준 main의 소스를 읽기 전용 마운트하고, 운영 환경변수·자격증명·DB 연결 없이 메모리 fixture로 실행했다. 테스트 도구는 컨테이너 tmpfs에만 설치했다.

```text
python -B -m pytest -q -p no:cacheprovider tests/test_ax_evidence.py tests/test_p33_product.py tests/test_p33_apply_lifecycle.py tests/test_investment_export.py services/x1_consumer/test_session.py tests/test_restore_evidence.py services/management/test_registration_decision.py services/management/test_finance_comparison.py tests/test_finance_data_integration.py
108 passed, 14 subtests passed in 24.26s
```

Windows/Python 3.13의 같은 묶음은 107 PASS + 14 subtests PASS, P33 최대 격자 동시성 1건은 6초 예산 초과(`p33_budget_exhausted`)로 실패했고 단독 재실행도 같은 실패였다. 이 실패를 숨기거나 PASS에 합산하지 않는다. Linux/Python 3.12에서는 동일 테스트가 통과했다. P33 시간 예산이나 엔진 코드를 변경하지 않았다. #434도 해당 P33 엔진/서비스 파일을 변경하지 않는다.

`git diff --check` 통과. 프런트 디자인/코드 변경이 없어 프런트 테스트를 이 해시 수정의 신규 검증처럼 반복하지 않는다. 전체 프로덕션 이미지/실제 readiness 및 #399 실제 원천 Excel 검증은 병합·배포 후 별도로 확인한다.

## 보존

#404 checkout `b3938da371793d0d89f58e18dc3c67196f4854eb`, clean. 운영 DB 쓰기·마이그레이션·권한 변경 없이 진행한다. 테스트 이미지는 운영 서비스 컨테이너/DB를 교체하지 않는다. 기존 실패 표식을 지우거나 빌드 안전 관문을 우회하지 않는다. 새 수정 SHA를 정상 자동 배포 경로로 공급한다.
