# AX Interpretation Research (Phase 0–2)

`Ri-vo/Urban-Renewal-Financial`의 기존 AX 분석 결과를 건설사 도시정비 수주 영업 담당자를 위한 간결하고 근거 기반의 한국어 해석으로 변환하기 위한 실증 연구(Phase 0–2) 디렉터리입니다.

> **주의**: 본 디렉터리는 연구·실험 전용이며 프로덕션 실행 경로(`services/`, `frontend/`, `domain/`)를 수정하지 않습니다.

## 파일 구성

- `build_dataset.py`: 고척4구역·신당10구역 실제 결정론적 AX Executor 실행 결과(18건)와 경계·안전성 검증용 합성 픽스처(7건)로 총 25건(Dev 15 / Holdout 10) 데이터셋(`cases.json`, gitignored)을 재현 생성합니다.
- `cases_manifest.json`: 25건 평가 케이스의 메타데이터, 분할, 출처, 엣지 태그, 참조 평가 기준 요약본입니다.
- `representations.py`: 3가지 입력 표현(A: Existing JSON, B: Compact JSON, C: Semantic Context) 및 안정적 근거 ID(`E01`...) 인덱싱 구현입니다.
- `measure_tokens.py`: Vertex AI `:countTokens` API로 Raw 및 A/B/C 표현의 실측 입력 토큰 수를 측정합니다.
- `run_experiment.py`: 기존 `services/ax/gemini.py`와 동일한 Vertex AI ADC REST 방식으로 실험을 실행하고 실측 토큰/지연/구조화 성공률/참조 유효성을 기록합니다.
- `evaluate.py`: 결정론적 근거 참조 검증 + 100점 루브릭 및 Critical Failure 평가를 수행합니다.
- `prompts/v1_initial.txt`, `prompts/v2_optimized.txt`: 초기 및 개발 세트 오류 기반 최적화 프롬프트입니다.
- `results/`: 토큰 실측 결과(`token_measurements.json`) 및 각 실험의 실행·평가 결과 JSON입니다.
- `evaluation_report.md`: Phase 0–2 최종 연구 보고서 및 Phase 3–5 프로덕션 통합 제안서입니다.

## 재현 방법

```powershell
# 1. 데이터셋 생성 (cases.json, ~30MB)
python experiments\ax-interpretation\build_dataset.py

# 2. 실측 토큰 수 측정 (Vertex AI ADC 필요)
python experiments\ax-interpretation\measure_tokens.py

# 3. 실험 실행 (예: Frozen B2 on Holdout)
python experiments\ax-interpretation\run_experiment.py --exp-id B2_holdout --rep B --model gemini-3.5-flash-lite --prompt prompts/v2_optimized.txt --split holdout --max-output-tokens 2048

# 4. 평가 실행
python experiments\ax-interpretation\evaluate.py experiments\ax-interpretation\results\B2_holdout.json
```
