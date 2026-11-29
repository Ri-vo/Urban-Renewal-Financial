# 혼자 일하기 보고 — 20261128-024613_urban_r10a

- 원본: `C:\Users\home\AppData\Local\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Local\CrossReview\urban_r10a` (건드리지 않음)
- 사본: `C:\Users\home\AppData\Local\SoloRun\runs\20261128-024613_urban_r10a\work`
- 돈 시간: 2026-11-28 02:46 ~ 04:02, 3회차, 완료 표시: 있음

## 바뀐 파일
- A `experiments/.gitattributes`
- A `experiments/offline_pf_followup.py`
- A `experiments/offline_pf_recheck.py`
- A `experiments/offline_source.py`
- A `experiments/r10-a/a_compare_dev_offline.py`
- M `experiments/r10-a/a_parse_v3.py`
- M `experiments/r10-a/handoff.md`
- A `experiments/r10-a/tests/test_offline_dev_holdout_boundary.py`
- A `experiments/r10-a/tests/test_offline_dev_inventory.py`
- A `experiments/r10-a/tests/test_v3_combined_borrower.py`
- A `experiments/r10-a/tests/test_v3_rate_precision.py`
- M `experiments/r10-a/v3_개발비교.md`
- M `experiments/r10-b/handoff.md`
- M `experiments/r10-b/rb_summary.py`
- A `experiments/r10-b/오프라인_후속.md`
- M `experiments/r10-b1/handoff.md`
- M `experiments/r10-b1/pipeline.py`
- M `experiments/r10-b2/b2_pipeline.py`
- M `experiments/r10-b2/handoff.md`
- M `experiments/r10-c/handoff.md`
- A `experiments/r10-c/오프라인_후속.md`
- M `experiments/r10-c1/handoff.md`
- M `experiments/r10-c2/handoff.md`
- M `experiments/r10-c3/handoff.md`
- M `experiments/r10-c4/handoff.md`
- M `experiments/r15/handoff.md`
- A `experiments/r15/오프라인_후속.md`
- A `experiments/test_offline_csv_reproducibility.py`
- A `experiments/test_offline_pf_followup.py`
- A `experiments/test_offline_pf_recheck.py`

## 시험 결과 (실행기가 직접 돌림)
종류: **사본 검사** — 사본 안 파일로 돌린 시험이라 AI가 고칠 수 있다. 통과가 곧 정식 통과는 아니다
명령: `py -3.14 -I -X utf8 -m pytest experiments/r10-a -q`
종료 코드: 0
```
....................................................................     [100%]
68 passed in 0.74s

```

## 자료 받기 도구(`_tools`)
그대로(해시 일치)

## AI가 스스로 정한 것 (가정) — 틀린 것이 있으면 여기만 보면 된다
# 가정

- 사본에는 이력 `826d65d (solo-base)`만 있고 main/원격이 없으므로 이 커밋에서 로컬 `experiment/r10-a-offline-followup`을 분기했다. 원본 기준점이 다르면 이 사본의 변경만 검토해서 적용한다.
- 개발 비교는 기존 dev 정답·manifest와 명시한 보충 원문으로 제한했다. `_data\r10a_raw`에 있어도 개발용으로 확인되지 않은 ZIP은 열지 않았다. 추가 원문을 포함하려면 먼저 개발/미사용 평가 경계를 확인한 후 비교 스크립트의 목록에 등록한다.
- 타 과제에 남아 있는 동결 CSV는 줄바꿈까지 수정하지 않는다. 연구의 재현성 작업은 실패를 분류하고 별도의 내용 대조를 통과하면 완료로 본다. 전체 시험의 녹색 결과가 필요하면 이력을 포함한 원본에서 줄바꿈 계약을 별도 수정한다.
- 금융비용·법적 효과는 원장·계약·승인 없이는 비워 둔다. 확보되면 관련 C/B/R15 담당자가 범위·기준일을 맞춰 새 근거로 별도 검증한다.
- 재확인: B/B1/B2의 동결 목록에 없는 표 생성기와 실험 폴더의 체크아웃 설정만 바꾸면 기존 시험·동결 파일을 건드리지 않고 바이트 계약을 일치시킬 수 있다고 보았다. 원본이 다른 개행을 요구하면 생성기와 `.gitattributes`를 함께 조정하고 동결 결과는 바꾸지 않는다.
- 재확인: 정답 없는 manifest 공시의 보고서명 `YYYY.MM`을 기준월 말일로 해석했다. 기준일이 다른 판본이 나오면 해당 manifest/입력의 기준일을 수정하되 점수 분모에는 넣지 않는다.
- 재확인: 사본에 원격·`main`이 없으므로 기존 작업 브랜치에 이어서 커밋했다. 작성자 미설정으로 1회 실패해 커밋 명령에만 Copilot 신원을 지정했다. 원본에는 검토를 거쳐 이 변경만 옮긴다.
- 추가 재확인: `_data\r10a_raw`는 개발·holdout 혼합 캐시로 간주하고 두 등록표의 DART 접수번호와 비교 입력이 겹치면 원문을 열지 않는다. 새 공시를 평가하려면 평가 담당이 별도 등록·독립 정답·실행 경계를 승인한 뒤 새 경로로 돌린다.
- 추가 재확인: R10-A holdout 열람 금지는 그대로 적용했고, R15가 제공된 B1 캐시의 기존 분양률 판본을 읽는 것은 기존 동결 시험 재실행으로만 처리했다. 해당 캐시가 배포 대상이 아니라면 환경 경로를 빼고 R15 시험을 미실행으로 분류한다.

## 사용자만 할 수 있는 일
# 2026-11-28 · 사용자 몫

- 원본으로 변경 적용 후 R5/R8/R9 세 과거 기준 blob이 있는 프로젝트 이력에서 전체 시험을 다시 돌린다. 원본 적용·게시·PR·승인·Notion 갱신은 이 사본에서 하지 않는다.
- R12·B·C 담당자가 새 미사용 회사/사업지와 계약 원문으로 전이·전환 실패·차환을 검증한다. 예탁원 API 권한 신청, 비공개 원장 취득과 계약 효력 검토는 권한 있는 사람이 맡는다.
- R15/금융 책임자가 확정 감독규정·대주단 정의와 실제 심사 계약을 확인하기 전 지표와 법적 판단은 활성화하지 않는다.
- 재확인: B 책임자는 양지7 상품명 상충과 전환 2/3 집계, 둔촌 연구 범위를 판단한다. 등록자는 B09~B11/B13~B15와 C08/C09/C14의 식별자를, 운영 담당자는 과거 수집 키·간격 승인 여부를 확인한다. 세부 근거·담당은 `남은일_전체.md`.
- 재확인: 원본에서 과거 Git 경로가 있는 상태로 R5·R8·R9와 실제 캐시가 필요한 R3·R15 시험을 재실행한다. 이 사본에서 원격 취득·게시·권한 신청·승인을 대신하지 않았다.
- 추가 재확인: R15 캐시 시험은 제공된 원문으로 통과해 위 인계에서 제외한다. 원본 이력이 필요한 R5·R8·R9와 미제공 R3 실응답 재생은 여전히 원본 소유자가 맡는다.
- 새 원문 취득 담당자는 공시목록만 확인된 이태원 SPC `20240430000715`, 에이리츠 `20250314000900`, 빌더스개발원 `20250407000428`, 송산 2019–2024(마지막 `20250408001151`), HL D&I 6월 신고서 `20250611000478`부터 확인한다. 사본은 실제 문서명·접수번호만 확인했으며 자료 확보와 발동·법적 판단을 하지 않았다.

## AI의 결과 요약
# 사본 오프라인 완료 재확인
- `_solo\남은일_전체.md`에 항목별 시험·파일·담당을 기록했다. R10-A 68통과, 개발 정답 469칸 422/422/429, 신규 `wrong_auto` 0.
- R10-A holdout 혼입을 원문 열기 전에 차단했고, R15는 제공 캐시로 기존 재생까지 23통과했다. 로컬 커밋 `16e3e15`.
- 격리 전체 470통과·5실패·1건너뜀. R5/R8/R9는 원본 Git 이력, R3는 미제공 실응답 캐시가 필요하다.
- 원문·도구·동결 파일은 불변. 새 표본·비공개 계약·승인·원본 반영은 `사용자몫.md`; 외부 요청·푸시 없음.

## 받아들이려면
`python -I -X utf8 "C:\Users\home\Documents\20_프로젝트\공용스크립트\solo_run\solo_run.py" apply 20261128-024613_urban_r10a`
버리려면 아무것도 하지 않는다. 전체 차이는 같은 폴더 `patch.diff`, AI 출력은 `agent.log`.
