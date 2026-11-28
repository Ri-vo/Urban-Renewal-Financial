# P35 진행 기록

- 기준: `001539809d262f51dc213700cb9284475630a0b0` (통합 main). 기존 사용자 작업은 별도 작업 트리에 보존.
- 완료: DEV1 사업 범위 정수 지표 평가와 합성 기대값, X1 현재 Run 검증 HTTP 경로, 프로필·판본·파일·세션 UI, 동일 Run 비교, P33 조건 전달, P34 기본 제외·명시적 메모 포함, 계약과 P34-D/P35-D/I1 인계.
- 확인: P33은 X1의 현재 Run 참조와 서버 소유 결과를 검증하고, P34는 별도 스냅샷과 권리 계약을 사용한다.
- PR: [#214](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/214), `feature/p35-corporate-underwriting`, open. 자동 승인 검토가 명시적 병합 승인 및 필수 CI 상태 부재를 이유로 병합을 거절했다. 우회하지 않고 열린 PR로 유지한다.
- 검증: P35/P34/Review UI/X1/P33 관련 회귀 49 passed; 프런트 전체 125 passed; typecheck 및 빌드 통과. 합성 UI에서 Run 192, 기준 200의 차이 −8, P33 전달, 편집 취소 보존 및 P34 기본 미선택 확인. 재로드 후 프로필 복원·Run 재계산 요구와 이미 열린 Risk에서 기준 250 재전달 확인. npm ci는 Node 20에서 한 패키지의 Node 22 엔진 경고를 출력했다.
- 결정: 기준값과 결과를 URL에 두지 않고, 기존 세션과 Run의 판본 변경 시 평가를 폐기한다. 금융 계산 자체는 수정하지 않는다.
- 후속: I1의 전체 E2E/접근성, 실제 기업 워크플로와 원천 권리, P34-D의 설치형 Excel 및 디자인 수용은 완료 주장하지 않는다.
- 추가 보완: P33 이익률의 유리수 계약, P34 상환 전 최대 차입과 X1 금융비용을 재사용한다. 하한은 실제−하한, 상한은 상한−실제이며 배타 경계의 0은 미충족이다. 프로필 판본의 시공사/시행사 관점과 사용자 정의/가상 예시 출처를 보존한다. 기존 파일의 누락 필드는 관점 미지정·사용자 정의로 해석한다.
- P34: 명시적 포함 시 기존 8개 시트의 심사 요약에 조건별 표를 추가하고 서버가 현 Run에서 재평가한다. 메모 2,000자 제한을 우회하며 기존 출력 권리·동결을 따른다. 프로필별 선택 판본·진입 경로 복원과 지연 가져오기·응답 무효화를 보강했다.
- 보완 검증: `python -m pytest tests/test_p35_policy.py tests/test_review_ui.py tests/test_investment_export.py tests/test_p33_product.py -q` 26 passed; `node --import tsx --test tests/p35-policy.test.ts tests/api.test.ts` 7 passed; typecheck 및 빌드 통과. 합성 40개 조건 XLSX와 권리 제한, 정확한 이익률·최대 부채 및 P33 비율 전달을 확인했다. 로컬 UI에서 예시 비표준 표시와 두 관점·확장 지표 선택지를 확인했다.
