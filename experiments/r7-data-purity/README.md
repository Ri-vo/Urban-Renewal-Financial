# R7 · Data Purity · 3관할 제한적 연구 종료

Task: https://app.notion.com/p/410fdcc06fc781d2b9dcdff6c0d1b70d

**Disposition: CONDITIONAL_CLOSURE (연구 범위 완료, 데이터/법적 신뢰수준 제한).**
2026-11-06 공개 원천에 대한 날짜 있는 식별 대조 3/3, 운영 가능한 경계·전체
PNU 교차검증 0/3, 현행 정량 규칙 확정 0/3. 공식 고시의 존재·인용 법령을 확인한
것이지 개별 사업에 적용할 BCR/FAR·법적 적격을 검증한 결과가 아니다.
`geometry/pnu/legal_area_m2/bcr_limit/far_limit=null`, `legal_verdict=needs_expert`,
`rule_activation=false`, `product_activation=false`.

## 범위와 원문 재사용

[CONTRACT.md](CONTRACT.md)는 취득 전에 표본과 종료조건을 고정했다.
서울 강남구·경기 수원시·충북 청주시 3개 관할, 재건축 2/재개발 1의 목적표집이다.
고척4는 개발/회귀 사례로 재측정하지 않았다. R6 검토 후보를 재사용했으므로 R6와
통계적으로 독립인 holdout은 아니다. 이번 검토는 R6의 명칭 일치 판정을 물려받지
않고 공식 고시의 사업명·관할·유형과 판본을 다시 대조했다.
주거환경개선·소규모정비·서울 밖 다른 관할 및 단계별 일반화는 `untested`.

MOLIT CSV는 R6 PR #22 head `87561cf7dbebc865b361fb82c56c8fdc9ea639ae`의
**공개 원천 바이트만** 재사용했다. R6 코드/PR 패치는 포함하지 않는다.
[input_manifest.json](input_manifest.json)에 URL·as_of·원래 수집시각·SHA·재사용 커밋을
보존했다. 1,566행 중 3행을 본 것이며 전국 정확도·현행성·사업 참여가능성을 뜻하지 않는다.
행은 헤더 포함 물리 CSV line이다(첫 데이터=2). 데이터 인덱스와 혼동하면 다른
단지로 연결되며 테스트가 이를 차단한다.

## Source Matrix / Identity Crosswalk Review

| 관할·사업 / MOLIT line | 독립 공식 근거 / 공식 식별자 | 확인한 사용 범위 | 미확인 |
| --- | --- | --- | --- |
| 서울 강남구 개포주공5단지 / 762 | [서울시 제2023-310호, EUM seq573482](https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=573482) | 재건축, 개포동 187 일원이라는 날짜 있는 고시 식별; catalog 명칭과 대응 | 전국 공통 사업ID, 시행주체 승계·합병, 현재 단계, 현재 경계 |
| 경기 수원시 영통2구역(매탄주공4,5단지) / 26 | [수원시 제2026-24호, EUM seq628530](https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=628530) | 재건축, 매탄동 897 일원의 날짜 있는 고시 식별; 이름/별칭 수동 대조 | 전체 PNU, 법정 대지, 최신 사업시행인가 및 시행주체 |
| 충북 청주시 사직1 / 1558 | [청주시 제2016-12호, EUM seq353910](https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=353910) | 사직동 247-1 일원 재개발의 역사적 식별; 부산 동명 구역과 병합 금지 | 후속 판본·현재 단계·전체 필지·경계 |

고시 ID는 공식 문서 ID이며 영속적 사업 ID가 아니다. `identity_verified`는
`dated_document_only` 범위이다. 현재성/현재 운영주체 확인이나 타 기관 record의
자동 병합 허가가 아니다. Catalog 원천에는 주소·PNU가 없으므로 공식 주소를
CSV와 직접 일치 검증했다고 주장하지 않는다. 검토자/판정 근거/원문 locator와
raw row·SHA는 [reviews.json](reviews.json). 본문·판본 대조는 Codex의 문서 검토이며
관할기관 법적 승인 또는 독립 전문가의 의견은 미확보다.

## Notice & Legal Applicability / Version Matrix

| 관할 / 직접 확보 판본 | 문서 종류 / 고시일 | 본문이 인용한 이전 판본(별도 미확보) | 법령·규칙의 확인 범위 |
| --- | --- | --- | --- |
| 서울 2023-310 | 정비계획 경미변경·지형도면 / 2023-07-27 | 2002-135(2002-04-23), 2017-319(2017-09-07) | 당시 도시정비법 15·16조/시행령13조, 서울 정비조례11조, 토지이용규제기본법8조를 인용 |
| 수원 2026-24 | 정비계획·정비구역 경미변경·지형도면 / 2026-01-26 | 2015-336(2015-12-16), 2019-103(2019-04-10), 2020-51(2020-02-20) | 도시정비법8조 및 토지이용규제기본법8조를 인용 |
| 청주 2016-12 | 정비계획 경미변경·지형도면승인 / 2016-01-15 | 2008-96(2008-09-19) | 당시 도시정비법4조/시행령12조, 국토계획법32조, 토지이용규제기본법8조/시행령7조를 인용 |

위는 **고시에 적힌 절차 근거**의 확인이다. 해당 날짜의 법령/조례 전문·부칙·예외·
특례·이후 개정과 현행 정량 적용은 미검증이다. 2016년 조문 번호를 현재 조문으로
대입하지 않는다. `rule_version`은 관할+고시+`cited-basis-only` 식별자이며 실행 규칙
버전이 아니다. 후속 문서가 없음을 보증하지 않으므로 모두 `latest_verified=false`,
`legal_effective_at=null`, `current_as_of=null`. 고시일·원천수집일·효력일은 구별한다.
관리처분인가·사업시행인가를 정비계획/경계 고시로 대체하는 반례도 테스트했다.

## Boundary & Parcel Matrix / 실제 접근실패

| 관할 | 경계·첨부 취득 관측 | PNU/CRS/면적 의미 | 연구/제품 처리 |
| --- | --- | --- | --- |
| 개포5 | 고시 PDF 공개 POST: HTTP500, 1,932B HTML. 고시 본문 메타데이터는 HTTP200 | 좌표·전체 편입조서·대지/획지·면적·CRS 미확보 | 원문 다운로드 실패를 기록; geometry=null / D |
| 영통2 | 고시 HWP·기정도 PDF: HTTP500. 변경도 23,596,655B PDF GET200 확보·1page 렌더 확인 | 1:1500의 raster 지도, 구역·기정/변경 삽도·용도지역·시설 범례 관측. 지오리퍼런스·CRS·PNU 모집단·법정 면적 미검증 | 도면 관측만 인정. 벡터 추출/지오코딩/면적 역산 안 함; 제품 geometry=null / D |
| 사직1 | 고시 PDF와 정비구역 변경도 JPG 공개 POST 각 HTTP500 | 첨부목록의 서로 다른 구역·지구단위·용도지역 도면을 하나의 경계로 섞지 않음. PNU/CRS/면적 미확보 | geometry=null / D; 본문과 후속판본은 청주시 적법 열람 경로 |

총 6개 첨부 요청 중 예상 파일 형식 확보 1/6, HTTP500 5/6.
[attachment_manifest.json](attachment_manifest.json)에 요청 방식/공개 파일 매개변수·
URL·상태·수집시각·바이트·SHA·형식을 보존했다. 공통 오류 HTML도 raw에 보존했다.
이 수치는 **선정한 요청의 결과**이며 기관의 전체 자료 부재·영구 접근불가 증명이 아니다.
재현 시 서버가 회복되거나 원문이 바뀔 수 있다. `source_error`는 ‘미편입’과 다르다.
대형 원본 PDF는 `local/`에만 두었으며 [map_inspection.json](map_inspection.json)의
SHA·페이지·렌더 명령으로 별도 재수집/확인할 수 있다. CI는 이 파일의 현재 원격
재다운로드나 사람이 수행한 시각 검토를 독립 검증하지 않는다.

이번 표본에서 PNU를 공식 원문으로 확정한 건수 0, exact WFS join 0이다.
대표 주소에서 19자리 PNU를 합성하거나 고척 PNU를 전이하지 않았다.
경계가 없으므로 면적 오차·누락 필지수·공간 포괄률은 `not_measured`이며 0이 아니다.
조서·전체 필지·측량/좌표와 동일 판본 도형이 확보되면 관할기관 비치도서 대조,
유효 geometry/CRS 변환·면적 정의/오차·전체 편입조서 교차검증이 필요하다.
이를 이번 연구의 실행 완료 GIS 검증으로 보고하지 않는다.

## Temporal / Rights Matrix

| 원천 | as_of / collected_at | 사용권 확인 수준 / 제한 |
| --- | --- | --- |
| MOLIT CSV | 2026-05-18 / 원래 2026-11-06 05:14:32 UTC | R6가 보존한 공식 catalog 이용허락범위 제한 없음. 날짜 있는 후보만; 다른 GIS의 권리로 확장 불가 |
| 토지이음 고시 3개 | 위 고시일 / 2026-11-06 05:51 UTC (`source_manifest.json` 정확 시각) | 공개 메타데이터와 공공누리 출처표시 안내/로고 확인. 출처를 표기한 연구·사실 검토 범위. 첨부별 GIS 상업적 재배포·변형·API 운영허가 일괄 확인으로 해석 금지 |
| 영통 변경도 PDF | 도면 작성/고시 2026-01-26 / 2026-11-06 05:52 UTC | 원본 확보·시각 관측만; 첨부별 운영 사용권 미확정. 제품 참고 레이어도 미노출 |

실패 이유: `historical_notice_only`, `effective_date_unverified`,
`notice_chain_incomplete`, `latest_notice_unverified`, `crs_unverified`,
`pnu_population_unverified`, `area_basis_unverified`, `geometry_rights_unverified`,
`attachment_access_failed` 또는 `raster_not_georeferenced_polygon`.
알려진 최신 판본이 있는 경우의 stale와 최신성 미검증을 혼동하지 않는다.
법적 효력·현행성·rights의 unknown을 true로 채워넣어도 정량 판정은 활성화되지 않는다.

## 재현과 검증

저장소 root에서, Python 3.12 표준 라이브러리만으로:

```powershell
python -m unittest discover -s experiments/r7-data-purity/tests -v
python experiments/r7-data-purity/purity.py
python -m compileall -q experiments/r7-data-purity
git diff --exit-code -- experiments/r7-data-purity/reports/results.json
```

17 tests PASS; 최초 로컬 실행에서 sandbox 임시 디렉터리 권한 오류가 발생하여,
테스트 scratch를 workspace 안에 생성하도록 수정 후 모두 PASS.
[reports/test_results.txt](reports/test_results.txt), [reports/results.json](reports/results.json).
세 공식 고시 raw hash/바이트·authority와 source-bound 검토 locator,
MOLIT 전체 snapshot hash·물리행/identity drift를 검증한다.
독립 기대값은 직접 읽은 3개 고시의 관할·번호·일자와 catalog의 이름/행이다.
원문 SHA/locator 검사는 증거 바인딩이며 법률 해석의 독립 보증이 아니다.

### Purity Failure Fixtures

| 반례 / 성격 | 재현 위치 / 기대 출력 |
| --- | --- |
| 사직1 동명 부산으로 변경 / 합성 | same_name_other_jurisdiction → identity blocked, catalog 유지 |
| 다른 개포 단지·identity 충돌 / 합성 | neighboring_project, conflicting_identity → unverified |
| 지오코딩 이름을 공식 ID로 승격 / 합성 | name_geocoding → unverified |
| 1일 차이·미래·결측 날짜 / 합성 | source_date_mismatch → invalid/mismatch, 활성 false |
| 고시 판본·관리처분과 정비계획 혼동 / 합성 | wrong_notice_version, management_notice → 차단/needs_expert |
| 공식 영통 PDF를 vector로 해석 / 실제 취득 + 반례 | pdf_map_not_vector → geometry null |
| 고척 PNU·Point·면적·검증 플래그 주입 / 합성 | wrong_polygon_pnu_area → 전부 null, 활성 false |
| 서울 규칙→수원 복제 / 합성 | seoul_rule_not_copied → cross_jurisdiction_rule_rejected |
| 과거 조문·효력일 추정 / 실제 역사적 고시 + 합성 | historical_article 및 unreviewed date → needs_expert |
| 미확인·비상업/변경금지 권리 / 합성 | restricted_unknown_rights → display D, catalog 유지 |
| source hash/물리행/공식 host drift / 합성 | hash_line_locator_and_authority_drift → report 생성 전 오류 |
| 실제 HTTP500 HTML을 문서로 취급 / 실제 접근결과 | live_failure_manifest → 예상 파일 미취득 기록 |

합성 반례는 실제 GIS/법규 검증 성공 건수가 아니다. `tests/test_purity.py`에
변형 입력과 기대 결과를 함께 보존했다. CI `.github/workflows/r7-evidence.yml`은
이 오프라인 계약·보고서 replay만 실행하며 실수집은 수행하지 않는다.

명시적 live 재실행(별도 환경, 네트워크 필요):

```powershell
python -m pip install -r experiments/r7-data-purity/requirements-live.txt
python experiments/r7-data-purity/acquire.py
python experiments/r7-data-purity/probe_attachments.py
```

원천 HTML의 동적 항목 때문에 SHA가 달라질 수 있다. `reviews.json`의 binding을
자동 갱신하지 않고 원문/판본·의미를 다시 검토한다. `inspect_sources.py`는 R6 커밋이
있는 환경의 보조 검사이며 offline replay의 필수 단계가 아니다.

## Pass / 구현 인계 / 완료 기준

기계 전달 연구 packet은 `r7-purity-v1`, feature별 상태+reason+grade, source/as_of/
collected_at/SHA/문서ID·미확인·usage restrictions를 보존한다. 제품 schema 채택은 별도다.

| 수령 owner | 허용 claim / 적용할 제한 | 별도 검증 |
| --- | --- | --- |
| B1 | 기존 R6 Catalog-only(A 조건부 참고) 유지. 3건 날짜 있는 고시 링크는 C 공식 수동검토 자료 | SourceEvidence 변환·누락/에러/권리 guard; 자동 record merge 금지 |
| X1 | snapshot-scoped CSV ID와 공식 문서 ID 구별. source hash/date 변경은 재검토 | transport compatibility·ID/snapshot invalidation |
| B2 / RG1 / RG3 | 절차 법령 인용은 참고만, 판정 needs_expert/정량값 null/Rule OFF | 전문·부칙·정량값·관할·최신성·효력/승인 검토 후 별도 활성 계약 |
| DEV2 | Catalog A, 날짜 있는 수동 identity C, geometry D 미표시; source 날짜·unknown/권리 제한 표시 | 실제 UI·접근성·상태/버전 변화와 I1 browser E2E |
| I2 | 첨부별 이용권한 unknown, 운영/상업 재배포 미승인 | 권한 확인·release 승인 |

A=조건부 참고/B=행정집계/C=공식 수동검증/D=미표시이며 feature별 의미이다.
이 packet의 B 행정집계 기능은 제공하지 않는다. 검색의 A가 법규/공간의 C/D를
대체하지 않고, spatial blocked가 별개의 가정 기반 금융 시나리오를 자동 금지하지 않는다.
실제 전송 JSON path·서비스/UI 수정·수령자의 채택/E2E는 아직 미실행이다.

연구 완료 기준 대조: 3관할 공식 원문·고시버전/절차근거/시점·권한 matrix 확보,
실제 경계/필지 대조 불가 이유·기관별 추가 확인 경로 보존, 최소 식별 정답과
fail-closed 반례·재현 보고서, B1/B2/X1/DEV2 인계 packet을 제출했다.
정량 법적 확정·전체 geometry/PNU 복원·전국 대표성·상업적 사용 승인·UI/E2E는
미완료이며 별도 gate다. 이 한계가 명시된 R7의 stopping rule에 따라 제한적으로 종료한다.
PR은 사용자 요청으로 **병합하지 않고** open으로 둔다. 연구 종료·코드 병합·Rule 활성·
제품 release는 별도 판단이다. **R7 Due 11/13 및 11/17 Alpha 범위 변경 없음.**
