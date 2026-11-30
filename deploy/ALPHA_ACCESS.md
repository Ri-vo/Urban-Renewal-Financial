# 제한된 Alpha 외부 접근 계약 (#229)

## 범위 및 운영 결정
- 기존 Backend VM 및 사설 PostgreSQL VM, 읽기 전용 Source & Geo와 Business 앱 계정, 루프백 게시 포트, 컨테이너 내부 health/readiness 및 이미지 rollback을 유지한다.
- TLS와 사용자 인증은 VM의 리버스 프록시(예: 개별 계정의 Basic 인증 또는 기존 검증된 IdP)에서 처리한다. **공유 로그인은 금지**한다. 백엔드는 프록시가 검증된 사용자에 대해 부여하는 비밀값과 사용자 ID를 모든 HTTP 요청에서 검사한다. 프록시 외부에서 제출한 두 헤더는 무조건 폐기한다. IP나 Forwarded 헤더로 인증하지 않는다.
- 저장소 권한: 각 허용 사용자는 독립된 X1 SessionStore를 갖는다. 세션 ID는 같은 사용자 저장소에서만 조회된다. 기존 Finance, Spatial, P32–P35, 비교, 취소, Undo 및 export 구현을 그대로 사용한다.
- Management의 기존 사업과 이력은 개인 소유권이 기록되어 있지 않으므로 지정된 단일 관리자에게만 전체 읽기·쓰기를 허용한다. 관리자를 지정하지 않으면 모든 외부 사용자의 Management 요청을 거부한다. 팀 공유, 관리자 이외 등록 및 데이터 이관은 미지원이다.
- 브라우저 탭 내 저장 복원은 현재 인증 ID의 해시로 구분한다. 다른 ID로 다시 접속하면 해당 탭의 이전 저장 검토·제안·기업 기준을 삭제하고 초기화한다. 공유 브라우저 프로필, 계정 공유, 세션 중 다른 사용자에게 브라우저 넘기기는 허용하지 않는다. 로그아웃·계정 전환·동일 단말기 사용 절차는 프록시/별도 브라우저 프로필 책임이다. 사용자별 서버 세션은 프로세스 재시작 시 사라지는 기존 계약을 유지한다.
- Alpha 최대 16명, 사용자당 세션 32개, 동시 인증 요청 8개. 정해진 용량 초과는 503으로 실패한다. 기존 세션 내부 명령/작업 한도, HTTP 본문 제한과 판본 검사를 유지한다. #242–244 연결 풀·쿼리·잠금·재계산 최적화는 수정하지 않는다. 프록시에서 연결 수/요청률·헤더/본문·시간 제한을 별도로 적용해야 한다.
- 진단 스키마, SP2 시험 경로와 외부 WFS/WMS는 Alpha 모드에서 404로 닫는다. 제품에서 사용하는 원천/예시 데이터 및 API 식별자는 임의 제거하지 않는다. 기존 데이터의 이용권한과 응답 필드 전체에 대한 별도 확인이 필요하다.

## Runtime 설정
기존 release Compose의 runtime.env와 읽기 전용 /run/peak-secrets를 사용한다. 예시는 실제 주소/비밀이 아니다.

```dotenv
URF_ALLOWED_ORIGINS=https://peak.example.invalid
URF_ALPHA_PROXY_TOKEN_FILE=/run/peak-secrets/alpha-proxy-token
URF_ALPHA_USERS=reviewer-a,reviewer-b,admin
URF_ALPHA_MANAGEMENT_USER=admin
```

프록시 토큰은 운영자가 CSPRNG로 만든 32바이트 이상의 랜덤 값을 URL-safe 형태로 생성하고 두 서비스에만 파일로 공급한다. 예: python -c "import secrets; print(secrets.token_urlsafe(32))". 비밀 파일을 Git, 브라우저, 로그 또는 오류 본문에 포함하지 않는다. 기존 _FILE 로더로 환경변수와 파일 동시 지정 시 시작을 중단한다.

외부 Origin이 설정되었지만 토큰/사용자 설정이 없는 경우 서버는 시작하지 않는다. Alpha는 한 개의 명시적 Origin만 허용한다. 실제 외부 서비스는 HTTPS만 허용한다. HTTP loopback Origin은 격리 로컬 테스트용이다. 로컬 개발 및 기존 loopback 전용 모드는 별도로 유지한다; 인증되지 않은 기존 Docker 게시 포트의 P34 루프백 제한은 그대로이므로 공개 경로로 사용하지 않는다.

## 프록시 계약
- 공개 HTTPS 가상 호스트 하나를 설정한다. 알 수 없는 Host, HTTP 직접 접근(HTTPS 리디렉션 제외), /health, /ready 및 진단 경로는 외부에서 거부한다.
- 업스트림은 호스트의 127.0.0.1:PEAK_HOST_PORT. 호스트 포트를 인터넷에 공개하지 않는다.
- 모든 요청(HTML, JS/CSS, 지도, API, XLSX 포함)에 개별 인증을 요구한다.
- Host는 승인된 Origin의 authority로 설정한다. Origin은 브라우저가 보낸 값을 보존하고 없는 Origin을 만들어내지 않는다. 모든 변경 요청에는 승인된 Origin이 필요하다.
- X-Peak-User에는 인증된 사용자 ID, X-Peak-Proxy-Token에는 운영자만 아는 비밀을 넣는다. 외부에서 들어온 모든 이름의 해당 헤더를 교체하고 중복값을 제거한다. Forwarded, X-Forwarded-*, X-Real-IP, X-Original-URL, X-Rewrite-URL은 업스트림에서 받지 않는다. Authorization 등 프록시 인증 비밀도 전달하지 않는다. 필요한 요청 헤더만 허용하는 방식이 권장된다.
- 캐싱 금지; 사용자별 응답을 공유 캐시에 저장하지 않는다. TLS 검증 및 안전한 인증 로그, per-user rate limit, 동시 연결/시간 제한을 구성한다.
- DB 포트는 기존 사설 네트워크에서만 허용한다. 공개 프록시에 PostgreSQL이나 컨테이너 포트를 노출하지 않는다.

## 인수와 미검증 범위
로컬/CI에서 tests/test_alpha_access.py 및 기존 core 회귀와 frontend typecheck/build를 실행하고 #235/#236 최종 통합 트리에서 반복한다. 외부 사용자의 실제 프록시 HTTPS 인증·헤더 덮어쓰기, 다른 사용자 데이터 차단, 게시 포트에서 계산 및 XLSX 다운로드, 실제 DB 데이터 권한, 재시작 후 영속성/rollback, 공급자 데이터 이용권한을 운영 환경에서 확인해야 한다. 이 문서는 설정 계약이며 실서버 인수 증거가 아니다.

### 프록시 설정 예시 (미실행 템플릿)

기존 HTTPS 가상 호스트의 location 내부에 적용한다. 실제 도메인, 인증 파일, upstream 포트와 인증 방식은 운영자가 설정한다. 프록시 비밀은 별도 권한 제한 include 파일에만 기록한다. TLS 인증서/방화벽/DNS는 이 PR 범위가 아니다.

```nginx
location = /health { return 404; }
location = /ready { return 404; }
location / {
    auth_basic "Peak Alpha";
    auth_basic_user_file /etc/nginx/peak-alpha.htpasswd;
    proxy_pass http://127.0.0.1:8767;
    proxy_pass_request_headers off;
    proxy_set_header Host peak.example.invalid;
    proxy_set_header Origin $http_origin;
    proxy_set_header Content-Type $content_type;
    proxy_set_header X-Peak-User $remote_user;
    # Root-readable file contains: proxy_set_header X-Peak-Proxy-Token "<generated-secret>";
    include /etc/nginx/peak-alpha-proxy-secret.conf;
    proxy_cache off;
    client_max_body_size 1m;
    proxy_connect_timeout 5s;
    proxy_read_timeout 120s;
}
```

공개 가상 호스트에서 다른 location으로 인증을 우회하지 않도록 한다. 외부 헤더 제거 및 인증 사용자 매핑을 실제 프록시 테스트로 확인한 뒤에만 배포한다. 이 예시에는 도메인/TLS, per-user rate/connection 제한, 운영 인증 파일 자체가 포함되지 않는다.
