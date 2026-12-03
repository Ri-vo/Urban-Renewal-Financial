# Peak 서버 배포

서버의 `peak-update.timer`는 읽기 전용 GitHub 배포 키로 약 1분마다 `origin/main`을 확인한다. 서버가 가져온 전체 커밋 SHA를 고정하고, 해당 커밋에서 추출한 소스로 Linux amd64 이미지를 `peak-local:<SHA>`로 빌드한다. 빌드가 성공하면 서버 로컬 이미지와 같은 커밋의 Compose 파일로 교체하고 `/health` 및 `/ready`를 확인한다. GitHub Actions와 GHCR은 배포 경로에서 사용하지 않는다. 변경 소유자가 병합 전에 해당 변경을 검증한다.

## 서버 설정

- Ubuntu Linux amd64에 Docker Engine, Buildx, Compose v2, Git, Bash, flock, tar를 설치한다. `peakdeploy`는 Docker와 `/srv/peak`에 접근한다. `source.git`은 해당 리포지터리의 `origin`만 등록한 bare Git 저장소다. 서버에서 키를 생성하고 공개 키만 GitHub에 읽기 전용 Deploy key로 등록한다. SSH 호스트 키는 GitHub 공식 지문으로 확인한다.
- `/srv/peak/runtime.env`, `deploy.env`, `secrets/`, `data/`를 운영자가 관리한다. `deploy.env`의 `PEAK_HOST_PORT` 기본값은 8767이다. `runtime.env`에는 필요에 따라 아래 설정을 지정한다.

```dotenv
URF_ALLOWED_ORIGINS=http://127.0.0.1:8767
URF_SOURCE_GEO_MODE=postgres
URF_SOURCE_GEO_POSTGRES_DSN_FILE=/run/peak-secrets/source_geo_dsn
URF_MANAGEMENT_POSTGRES_DSN_FILE=/run/peak-secrets/business_dsn
```

DSN 파일은 컨테이너 UID 10001만 읽을 수 있게 배치하고 `data/`에는 동일 UID의 쓰기를 허용한다. 앱은 로컬 루프백만 사용한다. 외부 사용을 열기 전에 HTTPS와 인증을 적용하고 `URF_ALLOWED_ORIGINS`를 실제 브라우저 Origin으로 수정한다. PostgreSQL 사설 네트워크, 역할, TLS, 스키마와 선택 데이터 판본은 별도로 확인한다. 배포는 마이그레이션을 실행하지 않는다. X1 세션은 메모리에 있고 Business 레코드는 외부 DB에 남는다.

검토된 체크아웃에서 다음을 실행한다. 컨트롤러 스크립트와 systemd 단위 자체의 변경은 운영자가 같은 방법으로 반영한다.

```sh
sudo install -d -m 0755 /usr/local/lib/peak
sudo install -m 0755 deploy/update-main.sh deploy/release.sh /usr/local/lib/peak/
sudo install -m 0644 deploy/systemd/peak-update.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now peak-update.timer
sudo systemctl start peak-update.service
```

## 로그와 복구

자동 배포는 기록된 현재 커밋의 조상 관계를 확인하고 Business 또는 Source & Geo 마이그레이션 파일이 달라진 후보를 건너뛴다. 이는 DB 적용 여부를 판정하는 것이 아닌 보수적 차단이다. 관리자가 별도 작업에서 스키마와 호환성을 검토·적용하고 안전한 수동 배포를 마친 뒤 자동 배포를 재개한다. 현재 기록이나 커밋이 없을 때에도 중단한다. 결과와 차단 사유는 `journalctl -u peak-update.service`에서 확인한다. 자동 배포 중지는 `sudo systemctl disable --now peak-update.timer`를 사용하며 진행 중인 서비스는 중단하지 않는다.

```sh
sudo journalctl -u peak-update.service -n 150 --no-pager
sudo systemctl list-timers peak-update.timer
sudo -u peakdeploy sed -n '1p' /srv/peak/current /srv/peak/previous
sudo -H -u peakdeploy bash /usr/local/lib/peak/update-main.sh /srv/peak retry
sudo -H -u peakdeploy bash /usr/local/lib/peak/update-main.sh /srv/peak rollback
```

빌드 중에는 기존 컨테이너가 계속 실행된다. 후보가 시작되지 않거나 준비성 검사에 실패하면 직전 이미지와 Compose 파일로 복귀한다. 최초 배포가 실패하면 해당 컨테이너를 제거한다. 실패 SHA는 `failed/`에 남기며 다음 폴링에서 건너뛴다. `retry`는 현재 main 실패 SHA의 재시도를 허용한다. `rollback`은 이전 릴리스를 적용하고 되돌린 SHA의 자동 재배포를 막는다.

`current`와 `previous`는 이미지 태그 및 보존된 Compose 디렉터리를 기록한다. 운영 정리 시 두 이미지 및 릴리스 디렉터리는 유지한다. `data/`, DB, 운영 설정 및 비밀 파일은 이미지 교체와 복귀에도 보존된다. 호스트가 교체 도중 중단되면 타이머를 중지하고 실제 컨테이너 이미지 ID 및 `current`를 비교한다. 기록과 다른 컨테이너는 운영자가 확인해 제거한 뒤 기록된 상태를 적용할 수 있다.

```sh
sudo systemctl stop peak-update.timer
sudo systemctl is-active peak-update.service
sudo docker inspect peak-peak-1 --format '{{.Image}}'
sudo -H -u peakdeploy bash -c '
  mapfile -t release < /srv/peak/current
  bash /usr/local/lib/peak/release.sh /srv/peak "${release[0]}" "${release[1]}"
'
sudo systemctl start peak-update.timer
```

## 익명 Alpha 롤백 경계 (#229)

공개 ingress 활성화 전 운영 VM의 설치된 controller/release.sh를 소유권 계약 레이블 확인 버전으로 갱신한다. Alpha 비밀이 runtime.env에 선언된 상태에서는 org.peak.alpha-workspace-contract=1이 없는 이미지의 시작 및 자동/수동 rollback을 거부한다. 최초 전환 실패 시 호환 이전 이미지가 없으면 서비스를 중지하고 운영자가 공개 ingress를 닫은 상태에서 복구한다. 기존 호환 이미지 간 자동 rollback 및 health/readiness는 유지한다. 실제 VM에서 이 경계 및 설치된 controller 버전을 검증하기 전 공개하지 않는다.


## 기능 가용성과 DB·데이터 판본을 포함한 복구 판단 (#318)

### 확인 범위

`/health`는 프로세스 생존, `/ready`는 프런트엔드 진입 파일과 구성된 DB의 연결·대표
테이블 조회만 확인한다. 공개 Alpha의 Business 소유권·RLS·앱 권한 계약은 별도의
시작 시점 `business_security_acceptance()`가 검사한다. readiness에 이 전수 검사를
반복 추가하거나 복구 목적으로 시작 검사를 끄지 않는다.

다음 상태는 `/ready` 200과 동시에 발생할 수 있다. 장애가 실제로 발생했다는 주장은
아니며, 릴리스 후 또는 판본 변경 후 승인된 운영자가 기능별로 확인할 항목이다.

| 기능 | 기존 읽기 경로와 확인 항목 | 정상 빈 결과와 장애의 구분 |
| --- | --- | --- |
| Atlas 카탈로그 | `/api/atlas/catalog?page_size=1`, 현재 카탈로그 식별자·출처 | 검색 결과 없음과 `catalog_unavailable` 503을 구분 |
| 도시계획 지도 | 실제 화면이 사용한 `/api/atlas/planning` 요청을 같은 범위·축척·레이어로 재생, 활성 판본·coverage·unresolved 확인 | `no_result`와 `coverage=full`은 정상 빈 결과일 수 있음. `partial`, `unavailable`, 판본 불일치를 빈 결과로 대체하지 않음 |
| 사업 근거·PF | 선택한 사업의 `/api/review/project-source?catalog_id=…`와 기존 PF 열람 경로, 사업 식별·원천 해시·판본·관계 상태 | `catalog_only`·미연결·관측 없음과 조회 실패를 구분. PF 후보를 승인이나 Finance 자동 채택으로 취급하지 않음 |
| Market | `/api/p32/market-evidence?site=…`, 승인된 자료 해시와 분석 범위 | 정상 자료 없음·부분 범위와 `market_snapshot_unavailable` 등의 실패를 구분 |
| Business | 동일 워크스페이스의 기존 사업 조회, baseline/forecast 판본과 이력 | 권한/DB 실패와 사업 없음 구분. 쓰기 성공·동시 등록·재시작 영속성은 승인된 격리 검증에서 별도 확인 |
| Finance | 기존 검토의 입력·원천·Run 결속, 미입력과 산출 가능한 범위 지표 | 미입력·stale·계산 실패와 명시적 0 구분. 실제 사업성과 PF 승인을 주장하지 않음 |

공개 Alpha API는 기존 ingress·서명 쿠키·워크스페이스 경계를 그대로 사용한다.
인증되지 않은 curl 응답이나 다른 사용자의 세션으로 기능 정상을 판정하지 않는다.
요청·응답을 보존할 때 쿠키, 토큰, DSN, 민감 원문은 제외한다.
`deploy/smoke.py`는 합성·파일 모드 고정 기대값을 포함하므로 운영 판본 전체의 승인
검사로 사용하지 않는다. 실제 화면에서 선택한 사업과 해당 판본의 기대 상태를 대조한다.

### 이미지 복귀의 보장과 한계

`update-main.sh`의 poll/retry는 현재 이미지 커밋과 후보 main의 조상 관계 및 두
마이그레이션 디렉터리의 변경을 확인한다. 변경이 있으면 자동 배포를 중단한다.
반면 명시적 `rollback` 분기는 이 비교 전에 `release.sh`를 호출한다.
`release.sh`의 자동 복귀도 Alpha 계약 레이블 및 health/readiness를 확인할 뿐,
이전 이미지와 현재 DB·활성 판본의 모든 의미적 호환성을 증명하지 않는다.
마이그레이션 파일이 같아도 외부 적재·활성 판본이나 의미 계약은 달라질 수 있다.

이미지 복귀는 `data/`, DB, 활성 데이터 판본, 설정·비밀을 되돌리지 않는다.
Business 기존 저장 자료는 남지만 메모리 X1 세션은 재시작으로 소멸한다.
이전 세션을 복구했다거나 DB 복원이 완료됐다고 보고하지 않는다.

### 운영자의 복구 순서

1. 자동 배포 타이머를 중지하고 진행 중인 `peak-update.service`의 종료를 확인한다.
   `current`·`previous`의 두 줄, 실제 컨테이너 이미지 ID, 두 이미지 revision 및
   설치된 controller 버전을 대조한다. 기록이 다르면 명시적 rollback을 실행하지 않는다.
2. 현재/이전 이미지가 요구하는 마이그레이션과 데이터 계약, 실제 적용된 DB 스키마,
   활성 원천 판본과 해시·coverage를 비교한다. migration 파일 비교만으로 DB 적용을
   추정하지 않는다. 판본 변경 이력과 관련 PR의 검증 범위도 함께 확인한다.
3. **호환 확인:** 보존된 이전 이미지와 Compose를 사용해 기존 rollback 절차를
   수행하고 health/readiness, Alpha 시작 검사 및 위 표의 영향받는 기능을 확인한다.
   이전 이미지는 현재 DB·판본을 사용하며, 기능 검증까지 통과한 범위만 복구로 기록한다.
4. **불일치 또는 미확인:** 이전 이미지를 안전한 복귀 대상으로 두지 않는다.
   스키마/판본 변경을 승인·적용하기 전에 호환 이미지로 `current`·`previous`를
   정비하고 복구를 격리 환경에서 재현한다. 이미 실패했다면 공개 ingress를 닫고
   운영자가 검토된 호환 이미지로 수동 복구한다. readiness 성공만으로 다시 공개하지 않는다.
5. DB 복원·다운 마이그레이션·자료 판본 재활성화·컨트롤러 설치는 각각 운영 승인
   범위에서 수행한다. 자동 DB rollback, 임의 데이터 삭제, startup gate 우회는 없다.
   필요 시 복원 지점·백업 무결성과 현재 이미지의 호환성부터 검증한다.
6. 실제 적용 SHA, DB/활성 판본의 전후 상태, 기능별 결과와 미확인 항목을 남기고,
   원래 실패 SHA의 자동 재배포 방지 상태를 확인한 후 타이머 재개를 판단한다.

이 절은 현재 코드의 보장 범위와 필요한 운영 절차를 기록한다. 설치된 운영 컨트롤러,
실제 DB 역할·스키마·판본과 과거 이미지 조합을 이번 문서 변경으로 검증하지 않았다.
자동 복귀를 무조건 안전하게 만드는 새 호환성 프로토콜은 도입하지 않는다.
