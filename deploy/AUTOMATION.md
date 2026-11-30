# Peak 배포 자동화

`Peak container`는 문서만 바뀐 push를 제외하고 `main`의 기존 CI를 통과한 뒤 Linux amd64 이미지를 빌드하고 스모크 테스트한다. GHCR `ghcr.io/<owner>/peak:<전체 커밋 SHA>`로 게시하고 반환된 digest를 배포에 전달한다. 태그는 조회용이고 실제 배포 및 복귀 기준은 digest다. GitHub 패키지 권한과 GHCR의 태그 수정 정책은 별도 관리한다. GitHub Actions 또는 원격 서버에서의 실제 실행은 로컬 검증과 별개다.

## 서버 사전 준비

Linux amd64 서버에 Docker Engine, Compose v2 (`--wait` 지원), Bash, flock, tar를 설치한다. 배포 계정이 Docker와 설치 경로에 접근해야 한다. 설치 디렉터리의 `data/`, `secrets/`, `runtime.env`, `deploy.env`는 서버가 소유하고 배포 번들로 덮어쓰지 않는다. Actions는 `packages: read` 권한의 작업 토큰을 SSH 표준 입력으로 전달해 서버의 임시 Docker 설정에서 GHCR에 로그인한다. 배포가 끝나면 메모리 파일시스템의 임시 설정을 제거한다. 수동 배포에서 비공개 이미지를 내려받으려면 실행 계정의 Docker CLI에 별도로 GHCR 읽기 권한을 제공한다.

예시 (실제 값과 비밀은 서버에서만 작성):

```sh
install -d -m 700 /srv/peak /srv/peak/secrets /srv/peak/data
printf 'PEAK_HOST_PORT=8767\n' > /srv/peak/deploy.env
cat > /srv/peak/runtime.env <<'EOF'
URF_ALLOWED_ORIGINS=https://peak.example.org
URF_SOURCE_GEO_MODE=postgres
URF_SOURCE_GEO_POSTGRES_DSN_FILE=/run/peak-secrets/source_geo_dsn
URF_MANAGEMENT_POSTGRES_DSN_FILE=/run/peak-secrets/business_dsn
EOF
chmod 600 /srv/peak/deploy.env /srv/peak/runtime.env
```

DSN 파일은 서버의 `secrets/`에 별도로 작성하고 컨테이너 UID 10001에 읽기 권한을 부여한다. `data/`는 `/var/lib/peak`에 마운트하며 필요한 경우 UID 10001이 쓸 수 있게 소유권을 설정한다. 현재 X1 세션은 프로세스 메모리이고 재시작 시 사라진다. Business 데이터는 외부 DB에 저장된다. 외부 Source & Geo 및 Business DB의 DNS, 네트워크, 권한, TLS와 스키마 호환성은 운영자가 별도로 확인해야 한다. 자동 배포는 마이그레이션을 실행하지 않으며 이미지 롤백은 DB를 되돌리지 않는다.

컨테이너 포트는 호스트 루프백에만 노출된다. 실제 사용에는 서버 외부에서 별도로 관리하는 TLS와 접근 제어가 필요하다. `URF_ALLOWED_ORIGINS`를 브라우저가 실제 사용하는 Origin으로 정확히 지정한다. 이 배포 작업은 P34 접근 경계를 변경하지 않는다.

## GitHub 설정

리포지터리 Actions의 `GITHUB_TOKEN`에 `packages: write`가 허용되어야 한다. 다음 repository variables를 설정한다.

| 이름 | 값 |
| --- | --- |
| `PEAK_DEPLOY_HOST` | SSH 호스트명 또는 IPv4 주소. 비워두면 이미지 게시 후 배포를 명시적으로 건너뛴다. |
| `PEAK_DEPLOY_USER` | SSH 계정 |
| `PEAK_DEPLOY_PATH` | 공백 없는 절대 설치 경로 (예: `/srv/peak`) |
| `PEAK_DEPLOY_SSH_PORT` | 선택 사항. 기본 22 |
| `PEAK_DEPLOY_IAP_PROVIDER` | IAP 사용 시 GitHub OIDC를 신뢰하는 GCP Workload Identity Provider의 전체 리소스 이름 |
| `PEAK_DEPLOY_IAP_PROJECT` | IAP 대상 GCP 프로젝트 ID |
| `PEAK_DEPLOY_IAP_ZONE` | IAP 대상 GCE 인스턴스의 존 |

IAP를 사용할 때는 세 IAP 변수를 함께 설정하고 `PEAK_DEPLOY_HOST`에 GCE 인스턴스 이름을 지정한다. Workload Identity Provider는 저장소 및 소유자 ID, `main` ref, 이 워크플로로 제한한다. 해당 주체에는 인스턴스 조회 권한과 대상 VM의 SSH 포트로 터널링할 권한이 필요하다. 배포 작업은 OIDC로 인증한 뒤 OpenSSH의 `ProxyCommand`로 IAP를 사용한다. `PEAK_DEPLOY_KNOWN_HOSTS`의 호스트명은 IAP 인스턴스 이름과 일치해야 한다. 세 IAP 변수가 모두 비어 있으면 기존 직접 SSH 경로가 사용된다.

Repository secrets `PEAK_DEPLOY_SSH_KEY`에 배포 전용 개인키, `PEAK_DEPLOY_KNOWN_HOSTS`에 독립적으로 확인한 서버 host key의 known_hosts 줄을 지정한다. DB 비밀은 GitHub에 넣지 않는다. GitHub Environment의 승인 대기 기능은 사용하지 않는다. 승인된 서버 설정 후에는 성공한 이미지가 자동 배포된다. Actions 동시 실행 제한과 서버의 `flock`이 교체를 직렬화한다.

## 장애와 복구

배포는 이전에 승인된 이미지 digest와 릴리스 경로를 `current`에 원자적으로 기록한다. 시작 또는 `/health`, `/ready` 검사 실패 시 이전 이미지와 Compose 파일을 사용해 복귀하고 실패 코드를 반환한다. 이전 릴리스가 없으면 실패한 컨테이너를 중지한다. 기존 컨테이너가 있는데 `current`가 없거나 이미지가 기록과 다르면 교체를 거부한다. 실패 로그와 복귀 결과는 Actions 로그에 출력된다. 컨테이너 로그는 10 MB씩 세 파일로 회전한다. 중단된 최초 배포의 컨테이너는 운영자가 확인한 후 제거해야 한다. 설치 경로의 `data`, `secrets`, DB와 `current`는 제거하지 않는다.

서버의 런타임 설정은 복귀 시에도 공통으로 사용된다. 설정 변경 또는 DB 스키마가 이전 이미지와 호환되는지 확인해야 한다. 프로세스 강제 종료나 호스트 장애가 교체 도중 발생하면 자동 복귀가 실행되지 않을 수 있다. 이 경우 `current`, 실제 컨테이너 및 로그를 확인하여 수동 복구한다. 이미지 정리 정책은 이전 digest를 보존해야 한다.
