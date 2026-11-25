# 재현 및 P33-FS 인계

지정 원문 조사와 PR #187 인계 기준은 [P0 결과](TARGETED_P0_RESULTS.md), [P0 평가 계약](SHARED_EVALUATION_CONTRACT_P0.md), source_manifest_p0.json에 있다. 해당 연구 디렉터리에서 acquire_p0.py → acquire_p0_links.py → acquire_p0_attachments.py → extract_p0.py → make_p0_fixtures.py 순서로 실행한다. 기존 원문을 재생할 경우 extract_p0.py부터 실행한다. 새 원문은 기본 저장소 tmp/p33-targeted-p0에 저장된다. v1·고척4 v2의 해시는 기존 manifest를 따른다.

저장소 루트에서 Python 환경의 requests, python-dotenv, openpyxl, pypdf, BeautifulSoup/lxml, pytest를 사용한다. 원문 저장 경로는 저장소 추적 범위 밖의 새 디렉터리를 지정한다. `ENV`는 이미 구성된 로컬 환경 파일의 경로, `RAW`와 `FILES`는 서로 다른 새 경로다. 스크립트는 명시적으로 실행할 때만 공식 서비스에 연결한다.

```text
python experiments/p33-data-acquisition/acquire.py --env-file ENV --raw RAW --log experiments/p33-data-acquisition/acquisition_log.json
python experiments/p33-data-acquisition/followup.py --env-file ENV --raw RAW --log experiments/p33-data-acquisition/acquisition_log.json
python experiments/p33-data-acquisition/documents.py --env-file ENV --raw RAW
python experiments/p33-data-acquisition/followup.py --env-file ENV --raw RAW --log experiments/p33-data-acquisition/acquisition_log.json
python P32_CHECKOUT/experiments/p32-v-b/acquire.py --output FILES
python experiments/p33-data-acquisition/parse.py --raw RAW --files FILES
python experiments/p33-data-acquisition/cleanup_lists.py --raw RAW
python experiments/p33-data-acquisition/attachments.py --raw RAW
python experiments/p33-data-acquisition/parse.py --raw RAW --files FILES
python experiments/p33-data-acquisition/fixtures.py
python -m pytest -q experiments/p33-data-acquisition/test_forward.py
```

이 실행의 로컬 원문은 기본 저장소의 `tmp/p33-data-live-20261125`, `tmp/p33-data-p32-20261125`에 보존했다. 자료 이용 조건에 따라 기관 원문은 PR에 포함하지 않는다. 날짜와 공급자가 바뀐 재수집은 기존 v1 근거와 비교 검토하며 R5 PDF 잠금이 바뀌면 파서는 중단한다.

P33-FS는 공통 fixture 해시와 계약을 먼저 대조해 각각 같은 목표, 후보, 인접점을 재실행할 수 있다. PR #182 및 #183 최초 결과는 보존한다. 이후 실제 근거의 갱신에는 동일 승인판 사업비 부속표와 지급 일정, 조합원 수입, 서명된 PF 약정과 차입·상환 기록이 필요하다. 이 연구의 Draft는 실제 증빙 범위와 호환 실패를 기록하며 제품 출시 승인 경로와 분리된다.

연구 초안 [PR #186](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/186).
