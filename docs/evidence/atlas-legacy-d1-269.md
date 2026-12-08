# #269 Atlas 레거시 지도 API 정리

기준 main `fcb76478615fd082434182f62a572a38ea468293`. #232·#233의 구현 및 MapLibre 전환 #248을 확인했다. #247의 파일·CSV 경로와 #292의 공간 조회 성능 범위는 별도 작업이다.

| API | 소비자 및 정리 근거 |
| --- | --- |
| `/api/atlas/parcels` | 유지. `services/source_geo/verify_l5_backend.py`가 서울·경기 일반 필지의 파일/PostGIS 결과를 대조한다. `tests/atlas_parcel_fixture.py`도 같은 라우트에서 원천 필지 조회를 검증한다. |
| `/api/atlas/display-parcels` | 유지. `frontend/src/features/site-selection/parcel-data.ts`의 동적 `get(route, ...)`가 MapLibre 뷰포트의 bbox와 zoom으로 호출한다. 표시 전용 기하와 압축 응답 계약을 유지한다. |
| `/api/atlas/candidate-outlines` | 유지. 같은 프런트엔드의 사업지별 호출과 `verify_l5_backend.py`의 매개변수 없는 검증에 사용된다. 후보 윤곽과 공식 편입은 별도 계약이다. |
| `/api/atlas/reference-wfs` | HTTP 라우트 제거. 프런트엔드의 동적 호출, 배포 smoke, 운영 설정에서 소비자가 확인되지 않았다. `tools.team_review --check-wfs`가 `reference_wfs.get_district_reference`를 직접 호출하므로 공급자 모듈과 응답·오류 테스트를 유지한다. |
| `/api/atlas/reference-wms` | HTTP 라우트와 전용 고정 레이어 요청·bbox 파서·미리보기 설정 제거. 제품·내부 CLI·배포 smoke에서 해당 URL을 호출하는 실행 경로가 확인되지 않았다. 제품의 참고 타일·재개발 경계와 CLI WFS가 공유하는 자격증명·타일 상수·오류 타입을 유지한다. |

`deploy/smoke.py`의 Atlas 호출은 카탈로그다. `deploy/AUTOMATION.md`의 지도 운영 점검은 화면의 도시계획 요청을 재생한다. 두 레거시 URL을 재활성화하던 팀 서버 시작 설정을 제거했다. Alpha 진입점의 두 URL 차단은 workspace 검사 전에 기존 404를 유지한다. 일반 실행에서는 공통 미등록 URL 응답으로 404를 반환한다.

## 검증

- 정적 비교에서 미리보기 HTTP 라우트 2개와 전용 활성화 설정 1개가 사라졌다. `get_map_png`, `preview_enabled`의 실행 코드 참조는 0개다. 지도 이미지 응답은 참고 타일에서 계속 사용한다.
- 라우팅·Alpha 접근 제어, WFS 공급자 오류, 일반·표시 필지, 후보 윤곽, 편입, 주소, 건물, 행정경계 식별자, 도시계획, 참고 타일·교차, 재개발 경계의 표적 회귀를 실행했다. **68개 통과, 하위 사례 15개 통과**.
- 추가 실행에서 Windows 루프백 제한으로 HTTP 테스트 2개가 실행 환경에서 실패했다. PostGIS SQL 테스트 더블 2개는 `DB.execute`가 누락되어 실패했다. 행정경계·Alpha 통합 스위트는 `openpyxl` 미설치로 수집할 수 없었다. 공통 실패는 변경 전 기준에서도 재현됐다. 신규 미리보기 회귀는 실제 요청 바이트를 메모리에서 Review Handler로 전달하고, Alpha 검사는 실제 인가 로직을 호출한다.
- 프런트엔드 코드·상호작용·렌더링 계약의 변경이 없어 브라우저 검증 대상에 해당하지 않는다. 운영 배포, 실데이터 PostGIS, 실 VWorld 호출 및 운영 실측은 수행하지 않았다.

독립 수락 검토에서 API별 소비자와 변경 diff를 대조한다.
