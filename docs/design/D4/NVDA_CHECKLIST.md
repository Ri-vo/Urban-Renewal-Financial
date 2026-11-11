# D4 TSX v1.2 — Windows Chrome + NVDA 확인

**모든 수동 항목은 NOT RUN이다.** 과거 HTML v0.5 결과를 이 TSX 결과로 대체하지 않는다. 이 파일은 검사 절차이며 실제 발화·디자인 승인·담당자 수락 기록이 아니다.

## 실행 (설치 없이 기존 Python 3.9 이상 사용)

1. `D4_NVDA_PREVIEW.zip` 전체를 일반 폴더에 압축 해제한다. ZIP 안에서 직접 실행하지 않는다.
2. Windows에서 `START_D4_PREVIEW.cmd`를 연다. 실행기는 기존 `py -3` 또는 `python`을 사용해 파일 SHA-256을 확인한 뒤 127.0.0.1의 빈 포트에만 서버를 연다. 소프트웨어 설치·외부 API 조회·제품 데이터 변경을 하지 않는다.
3. 표시된 URL을 **Chrome**에서 연다. 기본 브라우저가 다른 경우 URL을 Chrome 주소창에 복사한다. 실행 창은 열린 채로 둔다. Ctrl+C로 종료한다.
4. NVDA를 실행하고 평소 음성 설정으로 확인한다. 필요하면 NVDA Speech Viewer를 켜 실제 읽힌 내용을 기록한다.
5. 실행 창의 source head와 `manifest.json`을 결과에 함께 남긴다. 파일 검증 실패 시 같은 ZIP을 새 폴더에 다시 풀어 확인하고 실패를 PASS로 바꾸지 않는다. 해시는 묶음 내부 무결성 확인이며 제3자 서명·접근성 인증이 아니다.

명령행 대안: 폴더에서 `py -3 start_preview.py`. 브라우저를 자동으로 열지 않으려면 `--no-browser`, 파일만 확인하려면 `--verify-only`. Python이 없으면 저장소의 기존 `npm --prefix frontend run dev`와 `http://127.0.0.1:5173/d4.html?layout=a`를 사용한다.

대표 대상은 **데스크톱 1440 CSS px, A 구조**다. B는 비교 실험이며 승인 A를 대체하지 않는다. 200%/400% 확대는 같은 데스크톱 창에서 실제 Chrome 메뉴로 변경해 기록한다. CSS viewport/forced-colors 에뮬레이션과 구별한다. 합성 Fixture이며 실제 API·지도·계산·세션이 연결되지 않는다.

## 실제 환경·결과 기록 (확인자가 작성)

| 항목 | 실제 값 |
| --- | --- |
| 확인자 / 일시 / 시간대 | NOT RECORDED |
| source head / manifest 파일 | NOT RECORDED |
| Windows / Chrome / NVDA 버전 | NOT RECORDED |
| Chrome viewport / 확대율 / Windows 배율·대비 설정 | NOT RECORDED |
| Speech Viewer·관찰·이미지 근거 | NOT RECORDED |
| 구조 A 또는 비교 B | NOT RECORDED |

## 확인 항목 (전부 NOT RUN)

정확히 같은 음성 문장을 요구하지 않는다. 의미·후보 일치·포커스 이동과 복귀를 실제로 확인한다.

| ID | 실제 동작 | 기대 결과 | 실제 결과 / PASS·FAIL |
| --- | --- | --- | --- |
| SR-01 | Tab으로 '본문으로 이동' → Enter | 본문으로 이동하고 검색 입력에 도달 가능 | NOT RUN |
| SR-02 | '후보명 · 지역 검색'에 신길 → Enter | 결과 안내를 인지, 제외된 이전 후보 상세 없음 | NOT RUN |
| SR-03 | '신길 B 검토 후보' → Enter | 선택 후보 제목으로 포커스 이동, 후보 이름·선택 상태 인지 | NOT RUN |
| SR-04 | Inspector 요약 읽기 → '문서값·출처·판본 상세 확인' 열기/접기 | 현재 확인 가능한 사실·미확인 사항이 먼저 읽힘. 출처·문서 기준일·수집일·면적·판본은 상세에서 접근 가능 | NOT RUN |
| SR-05 | '근거 확인' → Enter | 이름 있는 '근거와 확인 범위' 모달, 같은 후보의 근거·미확인 범위 읽힘 | NOT RUN |
| SR-06 | 모달 Tab/Shift+Tab → Escape | 배경 조작 없이 모달에 머무름. 닫힌 뒤 열었던 버튼으로 복귀 | NOT RUN |
| SR-07 | **'법적 미판정·추가 확인 보기 →'** | Screening 제목으로 포커스 이동, Rule OFF·필요 자료·추가 확인 인지. 구버전 '사전 검토 →' 버튼은 현재 없음 | NOT RUN |
| SR-08 | Screening에서 다음 행동 읽기 | '확인할 근거·판본 보기 →'가 1차 행동, '독립 가정 분석 안내'는 별도 2차 경로. 법적 PASS로 읽히지 않음 | NOT RUN |
| SR-09 | 상태를 Loading·정상 0건·원천 조회 실패로 변경 | 변경 안내 인지, 실패 ≠ 정상 0건, 이전 후보의 수치·Claim 숨김 | NOT RUN |
| SR-10 | 정상 복원 → '유효 0 상태 표본' / '성수 C 검토 후보' 선택 → 상세 열기 | 0㎡와 '미확인 — 0 아님'을 발화로 구별 | NOT RUN |
| SR-11 | Stale 선택 | 이전 값 숨김·구버전 사유를 인지, 현재 법적/금융 결과로 읽히지 않음 | NOT RUN |
| SR-12 | Screening의 7축 표를 키보드·표 탐색으로 읽기 | 표 이름·열/행 머리글·7축 독립 상태 접근 가능. 종합 적격 점수 없음 | NOT RUN |
| SR-13 | '독립 가정 분석 안내' → 닫기 | '가정 분석 진입 경계', 계산·세션 없음 인지. 실행 버튼으로 포커스 복귀 | NOT RUN |
| SR-14 | '← 탐색으로 복귀' | 검색어·선택 후보 유지, 같은 후보 Inspector로 돌아옴 | NOT RUN |
| SR-15 | Chrome 실제 확대 200%·400%에서 검색·상세·근거·Screening·복귀 반복 | 핵심 문구·버튼·초점이 잘리거나 겹치지 않음. 표 내부 스크롤과 전체 화면을 구별해 기록 | NOT RUN |
| SR-16 | B 비교 구조에서 관련 경로 반복 | 축별 접힘의 이름·상태와 펼친 사유 읽힘, 법적 경고는 접힘 밖 유지. B는 미승인 실험 | NOT RUN |

발화 누락·잘못된 포커스·가림은 FAIL로 기록하고 source/동작/실제 결과를 남긴다. CI·DOM·해시 검증만으로 PASS를 기입하지 않는다. D13 최종 토큰 승인·최종 시각 수락·FM2-B 실제 수신은 별도다.
