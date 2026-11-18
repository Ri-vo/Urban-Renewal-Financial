# D13 · 공통 Evidence/Claim 상태 시안

작업: https://app.notion.com/p/414974d21a6d81cf99c5e4875b5718d9

이 디렉터리의 두 SVG는 NYC Transit Museum 노선 지도와 Smithsonian 표본 라벨의 **조형 원리만 자작 재현**한 시각 실험이다. 원본 저작물 이미지는 포함하지 않는다. 참조 원본 URL·확인일·이용권 상태·A/B 비평은 Notion 작업 페이지에 기록했다.

Preview 한글 재현을 위해 OFL 1.1의 Noto Sans CJK KR에서 이 시안에 사용된 글리프만 추출해 이름을 바꾼 `preview-ko-regular.otf`/`preview-ko-bold.otf`를 포함한다. 라이선스·출처·수정 표기는 `frontend/src/previews/evidence-and-claims/OFL.txt`에 있다. 동적 제품 문구 전체를 지원하는 글꼴이 아니므로 실제 제품 연결 시 시스템 한글 fallback과 별도 글꼴 검증이 필요하다.

제품과 분리된 React+TypeScript 디자인 Preview: `frontend/evidence-and-claims.html`, `frontend/src/previews/evidence-and-claims/`. `npm --prefix frontend ci`, `npm --prefix frontend run typecheck`, `npm --prefix frontend test`, `npm --prefix frontend run build` 후 Vite preview의 `/evidence-and-claims.html`에서 1440px A/B와 Slate/Paper 후보 토큰을 열람한다. 기존 Review API·계산·법적 Rule은 변경하지 않으며, 데이터는 합성 Fixture다. 법적 판정/실사업 PF·권리 승인을 뜻하지 않는다.

| 소비 | 공통 상태 → 화면 적용 | 미해결 수신 |
| --- | --- | --- |
| D4/FM2-B | Catalog/Identity/Spatial; Source/근거/권리, 정상 0건·장애 분리 | 기존 D4 TSX와 토큰 대조 및 제품 소비 |
| D6/DEV4-B | Administrative/Legal, 판본/Rule OFF/원문 복귀 | P16 실제 화면 및 API 결합 |
| D7–D12/DEV10/FS1–FS6 | Finance observed/assumed, 명시 0/결측, stale/Delta 보류 | 각 화면 재회귀 |
| D3/I1 | 1440px A/B/반례 사용자 경로 | 실사용자 관찰·SR 수동 검증·제품 E2E |

`frontend/tests/d13-model.test.ts`는 0/null, stale, 0건/원천 장애, Rule OFF/권리 독립성을 검사한다. `tests/d13_browser.py`는 빌드된 React 화면의 1440px A/B, 주요 라벨, 키보드 Escape/초점 복귀, 체크 기본값 및 화면 넘침을 검사하고 두 스크린샷을 Actions artifact로 남긴다. 이는 실제 Chrome 실행 증거이지만 Windows NVDA 발화·실사용자 성과·전체 WCAG 인증은 별도다. 후보 팔레트와 A 조건부 선택은 D13 최종 승인이 아니다.

기존 D4 TSX는 별도 [PR #95](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/95)에 있으며 이 Preview는 해당 브랜치의 소스나 기능 코드를 복사하지 않는다. D4 원본/Final 화면과의 시각 비교는 실제 캡처를 확보해 Notion에서 이어서 검토한다.
