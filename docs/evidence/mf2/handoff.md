# MF2 인계 자료

검증 구현 SHA `77dbddddfabd9735006bdaba58e8488d282c2faa` · [Draft PR #208](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/208) · 기반 [MB1 #207](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/207)

Windows PowerShell에서 백엔드 39개, 프런트엔드 112개, 타입 검사와 빌드, 실제 메모리 HTTP + Chrome 1440 CSS px를 검증했다. 최신 실행에서 간트의 미확정 점선·브릿지 만기 마름모, 일정 선택 및 자금 이동, 종료 근거 없는 위험 종료 차단과 서버 기록 보존, Atlas 복귀의 행·초점·스크롤을 확인했다. [간트 캡처](11-gantt-maturity-and-unconfirmed.png) · [이전 검증과 오류 범위](latest-verification.md)

| 구성 | 입력 및 이벤트 | API와 상태 |
| --- | --- | --- |
| ProjectManagement | 서버 project ID, 일정 ID, 탭·자금 행 선택, 지도·근거·판단 열기/복귀 | 상세 및 history, financial-comparison, pf-schedule, registration-decision. 읽기 404/503, 로딩, 판본별 stale 및 결측. |
| ManagementEditor | kind, project, openedVersion, milestoneId, riskId, month, comparison, pfDates, saving, onCancel, onSave | milestones, actuals, baselines, forecast, pf-schedule, risks 자식 경로. 저장, 취소, 409 재조회 후 명시 확인, 실패 후 입력 유지. |
| 전망 재계산 | 저장된 forecast와 동일한 입력·판본 | calculations. 지원되지 않는 실적 반영, 비용 집계 및 대출 분해는 미산정 사유 표시. |

검증 명령은 프런트엔드에서 npm run typecheck / build / test, 저장소 루트에서 python -m pytest services/management -q --tb=short 및 python -m tests.mf2_browser. 저장 중 503은 브라우저 장애 주입, 저장소 미설정 503은 실제 서버 응답이다. I1은 통합 후보 SHA에서 별도 판정한다.

추가 수락 검토: 제품 사업명과 사업 전환 후 개별 선택 보존 전수 확인, 원본 대비 최신 화면의 상태·비용 카드 차이, 지원 재계산 결과 검증, 실적 unsupported와 권한 상태 전수 검증. 운영 데이터·인증·자동판정과 신규 위험 직접 등록은 범위 밖이다.
