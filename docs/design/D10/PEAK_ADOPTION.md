# D10 peak Spatial Studio · 승인 전 시안

D10 담당자의 Notion 「담당자 디자인 방향 결정」 및 「추가 결정」을 반영하고 D13 병합 커밋 `4e4f3ccb0d8dfa884082eb85c449df009bedef91`의 `tokens.css`·`product.css`를 스코프 내부에서 가져온다. 상단 peak 앱 틀과 팔레트는 D13과 같은 클래스·CSS를 사용한다. 기존 D10 글로벌 CSS를 스코프 안으로 옮기고 그래디언트·남색 임시 테마는 제거했다.

- 기본 `Spatial Studio`는 편집 작업대다. 왼쪽 패널은 Plan 물량과 펼친 금융 가정(평균 분양가·공사비 단가·PF 금리·기준 건축면적)을 별도 묶음으로 보여준다. 금융 기준 건축면적은 편집 가능한 가정(㎡)이며 가운데 Plan 물량표의 면적과 별개다.
- 중앙은 합성 입력의 2D 물량표만 보인다. 3D 매스, 자동 산출한 사업이익·IRR과 공식 C1 QuantityOutputs는 보이지 않는다. `Alternatives` 탭은 물리량 A/B 비교이고, 다른 Site·판본·범위 밖·null 비교를 차단한다. PF 금리만 바꾸면 Plan 물량이 그대로라는 문구를 유지했다.
- D10 Notion의 main 경로 `docs/design/D10/copy-legend.svg`, `copy-plan-index.svg`, `screenshots/d10-a-edit-1440.jpg`, `d10-b-compare-1440.jpg`, `d10-b-cross-site-1440.jpg` 다섯 파일이 실제 main 디렉터리 목록에 있음을 확인했다. 이들은 과거 캡처이며 새 화면 증거로 사용하지 않는다.
- 모든 숫자·사업지는 합성 Fixture다. 저장·재계산/API·법률 적합성/실사업 geometry 검증은 하지 않았으며 FS4에 실제 연결 상태를 인계해야 한다. Pretendard 외부 파일 로드는 CDN 제한 시 시스템 폴백을 사용한다. 현재 문서는 디자인 프리뷰 검토용이며 D10 Done을 뜻하지 않는다.
