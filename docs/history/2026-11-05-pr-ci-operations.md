# Historical snapshot — collaboration and PR CI (2026-11-05)

> **Historical evidence only. Not an active instruction.** Source: [Execution & Collaboration Notion page](https://app.notion.com/p/844fdcc06fc782a6888001b5f01a2194) and repository AGENTS.md as read on 2026-11-07. The following assertions describe the state and plans when written; verify actual present GitHub and Notion status before reuse. This artifact exists to preserve the source without feeding it to agents as current policy.

## One-time B2/X1/UI merge exception from Notion

3. <b>이미 중복된 이번 작업의 예외:</b> 현재 [B2 #14](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/14) 14개 파일이 [X1 #15](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/15)에 동일하게 들어가고 [UI #16](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/16)은 #15 전체+UI 파일을 포함한다. <b>이번에는 #15를 B2+X1 단일 기술 병합 후보로 우선 검토</b>하고, #14·#16을 같은 변경의 독립 병합 대상으로 중복 처리하지 않는다. #15를 실제 병합한 뒤 #16은 UI 변경만 남긴 새로운 기준 diff/CI로 정리한다. 이는 실행 권고이며 현재 Draft 해제·실제 병합 완료를 뜻하지 않는다.

## One-time exception from AGENTS.md

- **Existing X1/B2 exception (2026-11-05):** B2 PR #14's 14 files are contained identically in X1 PR #15; UI PR #16 also contains all #15 files. Treat #15 as the single B2+X1 technical merge candidate for this case, not #14 and #15 as duplicate independent merges. Once #15 actually lands in `main`, prepare the UI PR with only UI-owned changes and fresh CI. Separate X1/B2 task ownership remains intact. This paragraph is not authorization to merge, change Draft status, or activate legal rules.

## Original dated Notion operational history

## 2026-11-05 · Branch → CI → Merge 운영 구현 증거

- <b>적용 완료:</b> [PR #4](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/4)에서 [AGENTS.md](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/main/AGENTS.md), [CI workflow](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/main/.github/workflows/ci.yml)를 신규 작성하고 <code>main</code>에 squash merge 완료. Merge SHA: <code>108ead549fa3bcd11002cdad4bfedd33de26fe0b</code>.
- <b>실제 CI 실행 증거:</b> [Actions run #41974646471](https://github.com/Ri-vo/Urban-Renewal-Financial/actions/runs/41974646471) — Python validation PASS, Node validation PASS. 다만 당일 <code>main</code>은 실행 가능한 제품/실험 코드가 없는 초기 상태이므로 이 성공은 구성 기동·문법 검증이며 C1/R2/R3 기능·실데이터·PF 정확성 검증이 아니다. 관련 실험 브랜치에 코드가 병합 또는 새 PR로 제출되면 해당 경로를 발견하여 테스트하도록 구성함.
- <b>기존 보호 규칙 확인:</b> <code>protect-main</code> Active, PR 필수, 승인 0명, 삭제 및 force push 차단. 기존 R2/R3/C1 PR의 명시적 HOLD와 미확정 근거는 해제하지 않았으며 병합하지 않았다.
- <b>미완료 GitHub 관리자 설정:</b> 저장소 <code>Allow auto-merge</code>는 현재 <code>false</code>. <code>protect-main</code> Ruleset에는 <code>required_status_checks</code>가 설정되어 있지 않다. 현 연결 도구는 해당 저장소 관리 설정의 변경 기능을 제공하지 않아 실제 강제 자동 병합 파이프라인은 <b>PARTIAL</b>. GitHub Settings → General → Pull Requests → Allow auto-merge를 켜고, Settings → Rules → Rulesets → protect-main에서 Required status checks로 <code>Python validation</code>과 <code>Node validation</code>을 등록해야 한다. 두 체크가 실제 생성된 것을 확인한 뒤에만 Required로 등록할 것.
- <b>운영 주의:</b> Auto-merge는 각 적격 PR에서 활성화해야 하며, Draft·명시적 HOLD·중요 외부 근거 미확보는 CI PASS만으로 자동 병합 대상이 되지 않는다. 비공개 저장소 Ruleset의 실제 강제 집행은 계정 요금제·권한 조건을 추가 확인한다. 작업을 Done 처리하려면 별도 Task DoD 증거가 필요하다.

## 2026-11-05 · 병합 Gate 과도 제한 수정 / 저장소 [AGENTS.md](http://AGENTS.md) 반영 완료

- <b>원인:</b> 기존 [AGENTS.md](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/main/AGENTS.md)는 모든 'external dependency / missing real-world evidence / documented HOLD'를 포괄적 Merge 불가로 묶어, 검증된 비활성 Adapter/X1 계약도 DEV2/DEV3/I1/실사업 법적 근거 대기 때문에 Draft로 남는 반복 구조였다.
- <b>Notion 조치:</b> 본 Execution & Collaboration + B2/X1 현행 Gate + P7/V1/I1/DEV2/DEV3/RG1 및 Task Ownership Map에서 기술 병합/Task 완료/실제 Rule 활성/제품 Release를 분리했다. 다른 연구·실측 Gate의 필요성은 지우지 않았다.
- <b>GitHub 실제 반영:</b> [PR #17](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/17) ([AGENTS.md](http://AGENTS.md) 1파일) 두 GitHub Actions workflow CI·DEV1 contract success 후 <code>main</code>에 merge 완료, <code>91991b0e558868a0d887f828aa21d5e13330fa40</code>. 실제 <code>main/AGENTS.md</code>에서 4개 Gate와 bounded HOLD / stacked PR 지침을 확인했다.
- <b>현재 중복 PR 임시 해법:</b> X1/B2 Task 책임은 분리하지만 B2 #14(14 파일)=X1 #15의 B2 패치와 겹치므로 #15를 단일 기술 병합 후보로 우선 재판정한다. #16은 #15 전체와 UI9파일로 구성돼 있어 후속으로 UI-only diff로 재구성한다. #14/#15/#16의 Draft·실제 병합 상태를 이번 [AGENTS.md](http://AGENTS.md) 병합 결과로 바꾸거나 완료 처리하지 않았다. 최신 main 변화에 따른 mergeability/CI는 해당 PR을 실제 병합하기 전에 재확인해야 한다.
- <b>다음부터 재발 방지:</b> 새 코드 PR은 한 소유 영역의 owned diff를 원칙으로 한다. 선행 기능이 미병합이면 해당 기능을 먼저 기술적으로 병합하거나 명시적 stacked PR base를 쓴다. CI 실패·계약 깨짐·미승인 실제 Rule 활성은 정당한 PR HOLD이나, 후속 UI E2E·실사업 자료 미확보는 비활성 코드 PR 자체를 무기한 차단하지 않는다.
