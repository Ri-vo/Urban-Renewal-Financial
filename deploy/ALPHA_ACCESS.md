# 익명 글로벌 Alpha 운영 계약 (#229)

## 정책
로그인, 가입, 사용자 사전 승인 없이 공개 HTTPS 홈페이지를 사용할 수 있다. 프록시 비밀은 사용자 인증이 아니라 컨테이너 ingress의 신뢰 경계다. 별도의 장기 워크스페이스 서명 비밀로 서버가 발급한 CSPRNG 256-bit 식별자와 만료 시각을 HMAC 인증한다. 쿠키의 위변조/만료/미존재 시 홈페이지 GET에서 새 ID를 발급하며 API에서는 401로 거부한다. 쿠키는 HttpOnly, Secure(HTTPS), SameSite=Lax, Path=/, host-only, 30일 갱신형 만료이다. 유효한 쿠키의 만료가 7일 이내로 남은 경우 홈페이지 GET에서만 동일 워크스페이스로 30일 갱신한다. API 호출은 갱신하지 않는다. HTTPS에서는 __Host-peak_workspace 이름을 사용하고 명시적 로컬 HTTP 테스트는 별도 이름을 사용한다. Lax는 외부 링크를 통한 재방문에서 기존 쿠키를 유지하기 위한 선택이며 모든 변경 요청은 정확한 Origin을 요구한다. 서명 비밀을 유지하면 재시작 후 같은 쿠키로 Business 데이터를 다시 열 수 있다. 쿠키 삭제·만료 또는 비밀 회전 시 기존 데이터는 자동 복구하지 않는다. 브라우저 사용자와 실제 인물의 신원은 동일하지 않다.

기존 X1 SessionStore를 워크스페이스별로 분리한다. 같은 쿠키를 가진 탭은 같은 서버 워크스페이스에 접근하고 서로 다른 브라우저 쿠키는 접근할 수 없다. 기존 검토 세션은 서버 재시작 또는 2시간 미사용 후 소멸한다. 기존 탭 저장 입력·제안·기업 기준은 공개 비밀이 아닌 별도의 scope marker가 다르면 초기화한다. 기존 탭 복원 범위를 확대하지 않는다. 동일 브라우저의 다른 탭에서 쿠키를 삭제하거나 교체하면 이전 탭의 비밀이 아닌 scope 헤더가 새 쿠키와 일치하지 않아 변경 및 private 조회가 409로 거부된다. 열린 탭을 다시 불러와야 한다. 교차 기기 복구는 지원하지 않는다.

Management는 모든 워크스페이스에 허용한다. Business DB 0003으로 각 사업에 workspace_id를 추가하고 proposal_id를 해당 범위에서만 고유하게 유지한다. 모든 기존 서비스 작업의 트랜잭션은 해당 소유권의 사업·기준·전망·이력만 읽고 쓴다. 저장소의 쿼리 필터와 PostgreSQL RLS를 중첩 적용하고 소유권 변경을 트리거로 차단한다. 앱 DB 역할에 BYPASSRLS 및 객체 소유권을 부여하지 않는다. 등록 body의 owner는 기존 업무 표시값이지 보안 식별자가 아니다. 기존 소유권 없는 기록은 빈 workspace_id의 로컬 전용 데이터로 유지하고 외부 사용자에게 배정하지 않는다. 인증 쿠키를 가진 기존 브라우저는 PostgreSQL 재시작 후에도 같은 사업을 조회할 수 있다. 데이터 자동 삭제나 계정 복구는 지원하지 않으며 만료된 쿠키로 남은 기록의 보존·삭제 정책은 운영자가 확정해야 한다.

Source & Geo는 기존 읽기 전용 연결 및 승인된 참조 데이터 공유를 유지하고 Business 앱 계정과 분리한다. SP2/WFS/WMS 시험 및 진단 스키마는 공개하지 않는다. 기존 제품 API의 필요한 ID·근거 판본은 유지한다.

## Runtime 및 배포
기존 release Compose, 비루트 컨테이너, 읽기 전용 파일 시스템, loopback 게시 포트, health/readiness, 사설 DB를 유지한다. 실제 비밀이나 도메인은 Git에 저장하지 않는다.

```dotenv
URF_ALLOWED_ORIGINS=https://peak.example.invalid
URF_ALPHA_PROXY_TOKEN_FILE=/run/peak-secrets/alpha-proxy-token
URF_ALPHA_WORKSPACE_SECRET_FILE=/run/peak-secrets/alpha-workspace-secret
```

독립된 CSPRNG 비밀 두 개를 각각 생성한다(예: python -c "import secrets; print(secrets.token_urlsafe(32))"). 프록시와 컨테이너만 ingress 비밀을 공유하고 서명 비밀은 컨테이너만 읽는다. 운영 서명 비밀을 재시작 시 보존한다. 공개 Origin은 두 비밀 없이 시작하지 않는다. 기존 로컬 개발 모드는 유지한다. 공개 모드에서는 임시 Business 메모리 저장을 금지한다. 0003을 먼저 적용한다. 공개 프로세스 시작 시 실제 Business 앱 역할로 RLS 활성화, 정책 식, 역할·소유권, 고유 제약, 트리거 및 무범위/미등록 범위 읽기 차단을 검사하며 실패 시 시작하지 않는다. 반복 readiness는 기존 경량 DB 접근 검사만 수행한다. DB 권한·스키마 변경 시 재시작하여 보안 검사를 다시 실행한다. 새 release.sh는 Alpha runtime.env에서 소유권 계약 레이블이 없는 이전 이미지로 롤백하지 않는다. 운영 VM의 설치된 controller 스크립트를 먼저 교체하고 테스트해야 한다. 구버전은 RLS로 업무 행을 읽지 못하지만 다른 공개 API 보호도 호환되지 않으므로 최초 전환과 수동 구버전 복원 시 **공개 ingress를 먼저 차단**한다. 호환 이미지 사이 기존 rollback 절차는 유지한다.

## 프록시 계약 (미실행 예시)
공개 가상 호스트의 Host를 정확히 검증하고 HTTP는 HTTPS로만 리디렉션한다. 외부 사용자가 보내는 ingress 비밀·Forwarded·X-Forwarded-*·X-Real-IP 등은 전달하지 않는다. Cookie 및 Origin은 그대로 보존한다. 사용자 인증 프록시는 필요 없다. 다음은 실제 TLS/도메인/속도 제한 구성 전의 템플릿이다.

```nginx
location = /health { return 404; }
location = /ready { return 404; }
location / {
    proxy_pass http://127.0.0.1:8767;
    proxy_http_version 1.0;
    proxy_request_buffering on;
    proxy_pass_request_headers off;
    proxy_set_header Connection close;
    proxy_set_header Transfer-Encoding "";
    proxy_set_header Host peak.example.invalid;
    proxy_set_header Origin $http_origin;
    proxy_set_header Cookie $http_cookie;
    proxy_set_header X-Peak-Workspace-Scope $http_x_peak_workspace_scope;
    proxy_set_header Content-Type $content_type;
    # Root-readable include supplies proxy_set_header X-Peak-Proxy-Token "<secret>";
    include /etc/nginx/peak-alpha-proxy-secret.conf;
    proxy_cache off;
    client_max_body_size 1m;
    proxy_connect_timeout 5s;
    proxy_read_timeout 120s;
}
```

모든 변경 요청은 정확한 Origin을 요구한다. 비허용 Origin·Host·위조 ingress 헤더·유효하지 않은 쿠키를 거부한다. 브라우저 쿠키를 로깅하거나 공개 캐시에 저장하지 않는다. 공개 DB/컨테이너 포트를 열지 않는다. 프록시 IP별 요청률/동시 연결 제한, 헤더·본문·시간 제한을 설정한다. 애플리케이션은 초기에 분당 새 워크스페이스 120개, 동시 요청 8개, 메모리 상주 검토 저장소 64개 및 저장소별 세션 16개, 유휴 2시간으로 자원을 제한한다. 동시 실행 8개는 유지하고, 승인된 요청의 짧은 순간 부하는 최대 0.5초 대기한다. 대기는 전역 16개·워크스페이스별 8개로 제한하며 초과/시간 만료는 기존 request_capacity 503이다. 다른 워크스페이스가 기다리면 현재 실행 중인 요청이 가장 적은 워크스페이스부터 다음 빈 슬롯을 배정하고, 실행 수가 같으면 도착 순서를 유지한다. 대기 시간이 만료된 요청은 늦게 깨어나 슬롯이 비었더라도 실행하지 않는다. 대기열은 요청 메타데이터만 보관하며 workspace 세션·캐시·데이터를 공유하지 않는다. 이것은 가입자 수 제한이 아니며 실제 부하에 맞게 조정한다. 만료된 메모리 저장소는 다음 요청에서 정리하고 진행 중 요청의 저장소를 제거하지 않는다. #242–244의 연결 풀·잠금·쿼리 최적화는 재구현하지 않는다.

## 검증 범위
tests/test_alpha_access.py, services/management/test_postgres_repository.py, 전체 core 및 frontend typecheck/build를 #235/#236 최종 통합 트리에서 실행한다. 실제 HTTPS 프록시 쿠키 속성, 재방문, 위조 헤더·교차 워크스페이스 요청, 동일 참조 사업 등록, PostgreSQL 재시작, P34 다운로드, 실제 데이터 권리·DB 역할 및 롤백을 별도로 검증한다. 이 설정 문서는 운영 검증 결과가 아니다.

업스트림은 버퍼링된 HTTP/1.0 요청과 Nginx가 계산한 Content-Length를 사용한다. 브라우저의 Content-Length를 수동으로 복사하지 않는다. Chunked/중복 Content-Length 헤더는 백엔드에서 거부한다. 실제 프록시에서 HTTP/2 브라우저 POST가 정상 변환되고 P34 XLSX가 다운로드되는지 확인한다.

### Atlas 지도 읽기 취소 (#292)

`URF_ATLAS_READ_CANCEL_PEERS`는 인증된 HTTPS ingress의 HTTP1.0/Connection-close 지도 GET에서 DB 읽기 취소를 허용할 **정확한 private proxy IP**만 지정한다. 기본값은 loopback이며 Docker 전체 대역을 자동 신뢰하지 않는다. CIDR/wildcard/public IP는 거절한다. Docker gateway를 승인받아 한 주소씩 등록하고 실제 Nginx client-abort 전달·취소된 연결 폐기·다른 workspace를 검증해야 한다. 이 설정은 DB/HTTP 상한과 별개다. libpq 안전 취소 기능이 없으면 기존 SQL timeout을 유지한다. 운영 적용은 별도 승인하며 자세한 근거는 [#292 운영 후속](../docs/evidence/atlas-live-db-292.md)에 기록한다.
