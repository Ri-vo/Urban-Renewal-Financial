## 결과와 병합 판단

건폐율·용적률 검토에 필요한 법정 면적·관할·시행일·계획/특례 근거가 불완전할 때 자동 통과가 발생하지 않도록 R2 독립 실험을 구현했습니다. 고척제4구역 BCR/FAR는 모두 Needs Expert이며 실제 활성 규칙은 0개입니다.

**HOLD / Draft — main에 병합하지 않습니다.** 실사업지 상한·복합 용도지역 획지/PNU·전체 변경계획·특례/경과규정 및 FAR 산입연면적이 미확정입니다. 합성 테스트 성공은 실사업지 검증 완료가 아닙니다.

## 구현과 근거

- R2 독립 폴더에 RuleDefinition/ScreeningResult, 근거 추적, 결측/전문검토/조건부, 정확한 수치 비교, 버전·효력 변경 Stale 및 오프라인 재현을 추가했습니다.
- 국가법령/서울 조례/고척 변경인가·구보를 직접 취득해 해시·시각을 보존했습니다. HWP와 PDF 면적표를 대조하고 PDF p.4를 육안 확인했습니다. 건폐율 게시값의 반올림 일관성을 확인했으며 법적 상한 검증은 아닙니다.
- 개인정보가 있는 원문·이미지는 제외하고 필요한 파생 관측만 보존했습니다. 실시간 개정 감지·전체 인허가·Atlas/Finance 통합은 미구현입니다.

## 검증

- `python -m unittest discover -s experiments/r2-screening-rules/tests -v`: 38개 통과.
- 정상/경계/초과·결측·복합지역·특례·법령 효력·면적 정의·출처·변경 전파와 실제 고척 미판정 검증.
- 새 임시 복사본에서 Python `-E -S`로 외부 패키지 없이 38개 테스트 및 실사례 replay 통과.
- 합성 독립 기대표 12개 일치, 합성 초과 False Pass 0/3. 실사업지 법적 False Pass는 독립 법적 정답 분모 0이므로 미측정.
- `git diff --check` 통과. origin/main 1f72a87 기준 새 R2 파일만 추가. 기존 앱 없음; R3 브랜치/잔여 파일 보존.

## 재개 조건

최신 정비계획/변경도서·획지/PNU·법정 면적·특례 적용 검토와 최소 한 규칙의 독립 법적 기대값을 확보한 뒤 활성화/병합을 재검토합니다. 상세는 `experiments/r2-screening-rules/reports/VALIDATION.md`와 `RULE_MATRIX.md`를 참조하세요.

[Notion R2](https://app.notion.com/p/f0dfdcc06fc782f3a98301f179e6a188)
