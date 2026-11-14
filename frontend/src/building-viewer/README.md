# 건축 모델 표시 실험

선택 사업지 Screening 아래의 **3D 샘플 열기**에서 실행한다. 기존 React의 `BuildingPreview`가 동적으로 `SampleViewer`를 로드한다. 실제 사업지 모델 연결 및 FM3/DEV9 공식 DoD 완료를 의미하지 않는다. Notion의 상태/승인된 계약은 변경하지 않는다.

## 재사용

`BuildingViewer`는 `{ asset: BuildingAsset }`만 받는다. `url`은 GLB URL, `floors[].cutHeight`는 원본 모델의 Y-up 절대 높이(미터)이다. 용도/세대수/면적을 추론하지 않는다. 모델을 교체할 때 다른 `key`를 지정해 이전 리소스와 상태를 폐기한다. 상위 어댑터는 Site/Plan/version/source_version/snapshot 변경 시 초기화한다. 재무 입력 변경은 모델 크기를 바꾸지 않는다.

NE/SE/SW/NW 네 고정 시점, 850ms 카메라 이동, 층 높이 절단, 전체 보기 복귀, reduced-motion, ResizeObserver, 로딩/실패/재시도/WebGL context loss를 처리한다. GLB에 포함된 실제 벽·창문·가구 형상을 표시한다. 절단면 cap과 세대 경계/용도 분류, 지도 좌표, 실측 재건축 모델, 법규/금융 연결은 범위 밖이다. 북쪽 표기는 원본 로컬 좌표 -Z를 사용하며 실제 지리적 북쪽의 검증을 의미하지 않는다.

별도 모델 서버를 요구하지 않도록 샘플 GLB를 lazy JS 청크에 인라인한다. 기존 Python 서버의 자산 허용 범위를 넓히지 않는다. 열기 전 Three.js/GLB는 다운로드하지 않으며 닫을 때 렌더러/geometry/material을 해제한다. 한 번 연 청크는 브라우저 캐시에 남는다.

## 샘플 출처 및 변형

**BSI (2020) “Duplex Apartment Test Files,” buildingSMART International**

- [원본 모델 및 배포 조건](https://github.com/buildingSMART-community/Community-Sample-Test-Files/tree/main/IFC%202.3.0.1%20(IFC%202x3)/Duplex%20Apartment)
- 원본: `Duplex_A_20110907.ifc`; 2층 듀플렉스 주택. 대규모 정비사업을 대표하는 자료가 아니다.
- 라이선스: [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). 배포 폴더 README는 복제·변형 허용, 위 출처 표시·GitHub URL·변형 내역 표시를 요구한다. 출처 표기는 화면에도 표시한다.
- 변형: IfcOpenShell 기하 변환 → glTF 2.0 GLB, Z-up→Y-up, 요소별 재질 단순화. `IfcSpace`/`IfcOpeningElement`의 독립 메시를 제외한다. 구멍은 벽의 기하에 반영된다. 요소별 IFC 종류/층/GlobalId를 extras에 유지한다. 형상 자체를 설계/재구성하지 않는다.
- 원본/GLB SHA256·층 Elevation·변환 개수·누락 목록은 `assets/metadata.json`에 기록한다. IFC 원본은 이 저장소에 중복 보관하지 않는다.
- 변환 도구: `tools/building-viewer/convert_sample.py` (오프라인 도구, 앱 의존성 아님). IfcOpenShell 0.9.0.post1 / trimesh 5.2.1로 생성. 원본 단위는 미터인 이 샘플에 한정한다.

## 검증

`npm run typecheck`, `npm test`, `npm run test:building-viewer`, `npm run build`.

브라우저 검증은 `tools/building-viewer/browser-smoke.mjs`를 참조한다. 이 증거는 샘플 표시 실험에 한정하며 실제 사업지 데이터·지리적 방향·제품 배포·GPU 성능을 검증하지 않는다.

로컬 검증 환경 준비: `npm install --no-save --package-lock=false playwright` (frontend 폴더), 저장소 루트의 `.test-deps/python`에 Python requirements 및 shapely를 설치한다. `PLAYWRIGHT_BROWSERS_PATH`를 `.test-deps/browsers`의 절대경로로 설정하고 `node frontend/node_modules/playwright/cli.js install ffmpeg`를 실행한다. Chrome이 설치된 환경에서 루트의 `node tools/building-viewer/browser-smoke.mjs`를 실행한다. 8874 포트에 기존 Python 서버를 띄우며 종료 시 닫는다. 스크린샷·동영상·검증 JSON은 `.test-tmp/building-viewer`에 저장한다.

Windows에서 기존 R2 바이트 해시가 Git 자동 CRLF 변환으로 불일치하면 `domain/screening/r2_engine.py`를 HEAD의 원본 LF 바이트로 복원한 뒤 실행해야 한다. 검사 우회/기대 해시 변경은 하지 않는다. 이 실험에는 R2 코드 변경이 없다. Vite 설정에는 SampleViewer 청크의 Three.js MIT 저작권 배너만 추가한다.
