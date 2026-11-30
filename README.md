# Peak v0.0.2 — Alpha

Peak는 건설사와 디벨로퍼의 부동산 개발 의사결정을 지원하는 웹 플랫폼입니다. 재개발·재건축 후보 탐색부터 공개 기록 검토, 개발 물량과 사업수지 비교, 판단 기록 및 사업관리까지 연결합니다.

## 이용 안내

공개 Alpha는 로그인이나 가입 없이 HTTPS로 이용하도록 설계되었습니다. 실제 접속 주소와 운영 활성화 범위는 배포 담당자가 확인한 뒤 안내합니다.

업무 홈에서 사업지 탐색 또는 독립 가정 분석을 시작합니다. 기존 검토와 등록한 관리 사업은 지원되는 저장 범위에서 다시 열 수 있습니다.

## 주요 기능

| 기능 | 지원 범위 |
| --- | --- |
| Atlas | 전국 기록 후보 열람, 주소·PNU 검색, 필지 선택과 주변 공간정보 조회 |
| Screening | 공개 기록, 고시, 출처와 판본 및 확인 항목 검토 |
| Spatial | 개발 물량 가정 편집, A/B 대안 비교 |
| Finance | 분양가·공사비·금리·수납 일정 등 가정별 월별 사업수지, 자금 부족, 시장 근거 및 민감도 분석 |
| Decision | 검토 판단과 근거 기록, 지원 범위의 Excel 보고서 내보내기 |
| Management | 등록 사업의 일정·위험·조치·전망·변경 이력 관리 |

Finance는 지원 조건에서 직접 공사비 10% 상승과 판매 수납 3개월 지연을 함께 계산합니다. 독립 가정 분석은 실제 사업 기록과 구분됩니다.

## 데이터와 이용 한계

- 전국 후보 열람과 실제 분석 지원은 다릅니다. 기록 기반 검토 진입이 확인된 사례는 고척4와 신당10이며, 다른 후보는 연결된 자료 범위에 따라 참고 열람으로 제한될 수 있습니다.
- 서울·경기 필지 및 건물 자료의 PostgreSQL/PostGIS 연결을 지원합니다. 건물·도시계획·행정경계 레이어는 구성된 원천과 판본에 의존합니다. 운영 DB에 실제 활성화된 범위와 데이터 최신성은 별도로 확인해야 합니다.
- 공개 기록, 원천 판본, 관측값과 사용자 가정을 구분합니다. 자료 누락이나 제공처 오류는 확인된 사실로 대체하지 않습니다.
- 지도 교차와 산출 면적은 공식 사업지 편입 또는 법정 면적을 보증하지 않습니다. 재무 결과는 가정에 따른 분석이며 법적 적합성, 투자 적격성 또는 실제 PF 승인 판정이 아닙니다.

## 저장 및 접근

공개 Alpha의 구현은 브라우저 쿠키로 익명 워크스페이스를 구분하며, Business PostgreSQL에 등록한 관리 사업을 해당 워크스페이스에 한정합니다. 계정이나 교차 기기 복구는 지원하지 않습니다. 쿠키 삭제·만료 또는 서명 비밀 변경 시 기존 기록에 다시 접근하지 못할 수 있습니다. 검토 세션은 임시 상태이며 서버 재시작 또는 세션 만료로 소멸할 수 있습니다. 민감한 개인정보나 기밀자료 입력은 피하십시오.

## 기술 구성

- Frontend: React, TypeScript, Vite, MapLibre
- Backend: Python 3.12, 동일 Origin의 웹 및 API 서버
- Data: PostgreSQL/PostGIS (Source & Geo), PostgreSQL (Business)
- Deployment: Linux amd64 Docker/Compose, 공개 Alpha용 HTTPS 프록시 구성

## 개발 및 실행

Docker가 설치된 환경에서 저장소 루트에서 실행합니다.

```sh
docker compose up --build --wait
```

기본 로컬 주소: http://127.0.0.1:8767/

기본 Compose는 파일 모드이며 운영 데이터와 영속 사업관리 기능을 자동 활성화하지 않습니다. 운영 DB 연결, 공개 접근, 개발용 로컬 실행과 검증 방법은 아래 문서를 참조하십시오.

| 문서 | 내용 |
| --- | --- |
| [실행·배포](deploy/README.md) | 로컬 개발, 컨테이너, DB 및 환경 설정 |
| [Alpha 접근 계약](deploy/ALPHA_ACCESS.md) | 익명 접근, 데이터 분리, 보안 및 복구 한계 |
| [배포 자동화](deploy/AUTOMATION.md) | 이미지 배포 및 롤백 |
| [API 계약](services/review_ui/API_CONTRACT.md) | 서비스 인터페이스 및 검증 경계 |
| [Source & Geo](services/source_geo/README.md) | 공간·원천 데이터 계약 및 적재 |
| [기술 문서 색인](docs/README.md) | 아키텍처와 기술 계약 |
| [AGENTS.md](AGENTS.md) | 코딩 에이전트 작업 규칙 |

구현 변경 이력과 검증 기록은 [GitHub 커밋](https://github.com/Ri-vo/Urban-Renewal-Financial/commits/main/) 및 [Pull Requests](https://github.com/Ri-vo/Urban-Renewal-Financial/pulls?q=is%3Apr+is%3Aclosed)에서 확인할 수 있습니다.
