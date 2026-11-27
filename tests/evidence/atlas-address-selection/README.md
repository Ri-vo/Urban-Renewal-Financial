# Atlas 주소 후보 선택 회귀 증거

2026-11-26 · 기준 main `f12ffcac58229f32db074eda807a99c2a177d0ab`.

세 PNG는 빌드된 React 앱을 실제 로컬 Review HTTP handler와 Chrome(1440×1000 CSS px)으로 실행한 화면이다. 주소 제공처와 지적 도형은 `tests/atlas_address_selection_browser.py` 및 기존 `tests/atlas_parcel_fixture.py`의 **합성 fixture**다. 실제 Juso 호출이나 실제 지적 데이터의 증거가 아니다. 화면의 예시로 주소와 PNU 결속은 테스트 전용이다.

- `fixture-candidates-1440.png`: 복수 정확 후보, 주소·지번·PNU, 명시 선택 전 0필지.
- `fixture-selected-1440.png`: 두 번째 후보만 선택·하이라이트. 공식 소속·면적 미확인 유지.
- `fixture-stale-1440.png`: 상세 HTTP 409, 이전 필지 선택 억제 및 재시도 가능.
- `summary.json`: 18개 브라우저 검사와 실제 요청 경로. 키·실제 원천 자료 없음.

재현: 기존 프로젝트 Python 의존성과 Playwright, Chrome 설치 후 저장소 루트에서 `python -m tests.atlas_address_selection_browser --output .test-tmp/atlas-address`.

프런트: `npm --prefix frontend run typecheck`, `npm --prefix frontend test`(119건), `npm --prefix frontend run build`. 기존 Python 계약: `python -m pytest tests/test_atlas_address.py tests/test_review_ui.py -q`(15건). 모두 통과. 빌드의 기존 대형 chunk/의존성 주석 경고는 남아 있다.

현재 세션에는 Juso 키와 로컬 지적 인벤토리 환경 설정이 없어 Live 검증은 미실행이다. 승인된 키·인벤토리에서 실제 복수 정확 후보가 반환되는 검색을 별도 실증해야 한다. 최종 UI 배치·스타일은 Notion Atlas 디자인 Task에 인계한다. main 병합·배포는 수행하지 않는다.
