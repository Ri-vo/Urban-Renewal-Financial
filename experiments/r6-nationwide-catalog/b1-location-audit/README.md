# B1 전국 카탈로그 위치 누락 평가 — 진행 중

기준 main `2d7718ccf859071cdb19b479e65f16c5b7f4db14`. 원본 MOLIT SHA-256 `0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6`. 운영 DB는 수정하지 않았다.

## 확인된 오프라인 결과

- 원본 1,566행에 주소·PNU·좌표·문서 참조 전용 컬럼은 없다. 사업명에 포함된 위치 표현은 별도로 검사해야 한다.
- 서울 워크북 496행 중 지번 496행, 도로명 주소 445행, 현재 지번 파서에 허용되는 표현은 486행이다. 워크북과 카탈로그의 시점·대상은 다르다.
- 서울 카탈로그 644행에서 관할·문자열 단순 대조는 유일 후보 140행과 파서 허용 주소 137행, 기존 Package A 주 이름 정규화는 각각 178행과 174행이다. 37행 증가, 감소 0행. 주소 투영을 재생한 174행은 저장 파일과 동일하므로 이 개선은 이미 투영에 적용되어 있다. 실제 DB 저장·지도 반영 여부는 현재 검증하지 못했다.
- 정규화 뒤 워크북 후보가 없는 서울 행은 466행이다. 이는 명칭 차이, 원본 범위/시점 차이 등 미구분 상태이며 모두 명칭 오류라는 증거는 아니다. 유일 후보이나 지번 파서에서 제외된 행은 4행이다.
- 주소 신호 계산의 지역 제한은 서울·경기이고 681행이 그 외 지역이다. 이것은 주소 경로의 2차 제약이며 R8 등 다른 위치 경로의 결과나 주원인을 의미하지 않는다.
- 2026-12-03 Package F 보존 기록에서는 1,566행 중 157개 탐색점, 1,409개 미표시, 주소 신호 186개 중 필지 일치 156개로 보고했다. 이 수치는 당시의 기록이며 현재 운영 DB에서 재검증되지 않았다. 원본은 `tmp/package-f-pr-section.md` (로컬 비추적 자료); PR #288의 Package F 기록도 확인할 것.

## Package E 오프라인 재생

기존 접근 통제 스냅샷 `tmp/package-e-actual-snapshot.json`에 `python -m tools.package_e_replay`를 실행했다. 3,837개 관측에서 missing 3,063→2,773, candidate 526→996, ambiguous 202→22, supported 46→46이다. missing→candidate 386개와 후보 제거 후 missing 96개의 순변화다. distinct catalog 30→66. 이는 PF 등의 관측 단위 후보 대사이며 독립된 사업 위치 복구나 신규 운영 반영을 뜻하지 않는다. 원본 관측 스냅샷은 접근 통제 대상이므로 커밋하지 않는다.

## 남은 작업 및 경계

운영 DB 최신 판본·1,566행 대사, Package B/F의 필지 조회와 실제 증분 위치 회복, 외부 문서 처리/OCR 그룹, 행별 주원인·보조 원인 분류는 미완료다. 검증되지 않은 `unknown`을 소스 부재나 매칭 실패로 치환하지 않는다. 현재 환경에서 문서화된 `gcloud compute ssh` IAP 경로는 `credentials.db` 접근 WinError 5로 실패했고 SSH·DB 인증 이전에 차단됐다.

## 재현

Python 3 및 프로젝트 의존성으로 저장소 루트에서 `python experiments/r6-nationwide-catalog/b1-location-audit/seoul_identity_audit.py`. Git 원본의 고정 파일 해시가 맞는 환경을 사용한다. CSV는 행 단위 이름 대조이며 결과 요약은 JSON이다. `partial_rows.csv`의 주원인과 표시 상태는 현재 모두 unknown이다. 기존 Package E 재생은 `python -m tools.package_e_replay tmp/package-e-actual-snapshot.json <별도-출력경로>`이며 스냅샷 접근이 필요하다.
