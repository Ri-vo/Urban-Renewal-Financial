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
