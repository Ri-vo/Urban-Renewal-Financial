# 따옴표 적용 후 재시도 · 2026-11-05 KST

**건축HUB의 고척동 표제부 10건 정상 확보. VWorld와 실거래는 키 오류 지속. R3 전체 완료·병합은 보류한다.** 기존 관찰을 변경하지 않고 별도 증거로 보존했다.

최신 `.env`의 두 키가 따옴표로 감싸져 있음을 확인했다. python-dotenv가 따옴표를 제거한 값과, 같은 값을 따옴표 없이 파싱한 결과를 메모리에서 비교했으며 두 키 모두 동일했다. 키 원문·키 해시는 보존하지 않았다. 따옴표 때문에 과거 인증이 실패했다거나 이번 정상 응답이 따옴표 덕분이라고 인과적으로 판단할 수 없다. 서비스 반영/백엔드 상태 변화 여부도 이번 관찰만으로 구별하지 못한다.

## 실제 요청 결과

2026-11-05 13:07 KST 관찰이다. 카탈로그6·XLSX2·API7로 총15요청. API 데이터 정상1/7, 오류6/7. 이 중 관할-only 건축HUB 요청과 필수 법정동을 넣은 요청은 서로 다른 쿼리다.

| 소스 | 결과 |
| --- | --- |
| VWorld WFS/WMS/Zone/Land-use | 4건 모두 HTTP200 / INCORRECT_KEY |
| 실거래 구로구11530·202606 | HTTP403 / 30 SERVICE_KEY_IS_NOT_REGISTERED_ERROR |
| 건축HUB 관할-only 진단 | HTTP200 / JSON00 NORMAL SERVICE, body={} → totalCount/items 없어 invalid_schema |
| 건축HUB 고척동11530/10600, 10건/1페이지 | **HTTP200 / XML00, 정상10건, totalCount2978** |

건축HUB의 필수 조건은 이전 공식 카탈로그와 코드 근거를 사용했고, 이번 재시도에서 바꾸지 않았다. 정상 데이터 응답은 건축HUB 해당 요청의 접근 가능성만 증명한다. 다른 API의 권한이나 상업 운영 승인을 증명하지 않는다.

## 표본 품질

모집단은 API가 이 요청에 보고한 고척동 표제부 2,978건이다. 사전 설정한 첫10건(1페이지)만 수집했다. 수집 비율10/2978=0.3358%는 페이지 수집률이고 고척제4구역의 필지 Coverage가 아니다. 표본을 고척4의 건물 목록으로 표시하지 않는다. 전체 페이지 수집은 이번 재시도 범위에 포함하지 않았다.

| Metric | 분자/분모 | 해석 |
| --- | --- | --- |
| provider PK / 주소 / 주용도 존재 | 각각10/10 | 새 mgmBldrgstPk 원문 보존; 구 PK 전환 검증 아님 |
| 도로명주소 존재 | 3/10 | blank→null |
| 건물명 존재 | 2/10 | optional 필드; 8건 미확인 |
| PK 중복 초과행 | 0/10 | 서로 다른 PK10개 |
| 원문 구성값 기반 PNU 문법 | 10/10 | 10개 건물에서9개 서로 다른 유도 PNU. 독립 PNU Match가 아님 |
| 대지/건축/연면적 수치 존재 | 각각10/10 | ㎡, finite·nonnegative 검사 |
| 대지면적이0인 행 | 7/10 | 결측과 구분하되 개발가능 대지0으로 확정 금지 |
| Geometry/PNU Match/Area Error/Site Coverage | null/null | 독립 필지/경계/같은 의미의 면적 원문 없음 |
| Freshness | 미산정 | crtnDay는 레코드 생성일이며 자료 기준일로 대체 금지 |

PNU는 원문 sigunguCd+bjdongCd+대지구분(0→일반1, 1→산2)+본번/부번을 명시적으로 변환한 **derived** 값이다. 블록구분2는 PNU 생성하지 않는다. 독립 지적도·공식 필지 목록과 대조한 것이 아니다. 복수 대장/주·부속건물/부속지번을 합산해 대지면적을 만들지 않는다. 사업구역 소속 여부와 geometry는 계속 unknown이다.

`data/processed/building_dong_observed_sample.json`에 실제10건의 원값·정규화값·원문 PK·조회일·응답SHA·derived PNU 상태를 저장했다. `data/samples/quoted-building-gocheok-dong.txt`는 소규모 실제 정상 응답이다. 나머지 오류와 본문 없는 정상코드 응답도 보존했다. `raw_manifest.json`, `building_quality_metrics.csv`, `summary.json`, `test_results.txt` 참조.

## 인계 / 상태

건축물은 **고척동 범위의 참고 표본 B(조건부)**로 개선된다. 고척제4구역 자동 속성 결합과 Screening 면적 입력은 계속 검증되지 않아 활성화하지 않는다. Atlas 통계 목록 B, 필지/용도/시장 제한은 유지한다. API 정상 응답과 법적 정확성·상업적 재배포는 별도다.

키는 재현 시 `run.py --env-file ../../.env --acquire --output runs/<새관찰>` 및 `validation/probe_building.py --env-file ../../.env --output runs/<새건축관찰>`로 읽는다. 최초 관찰과 이전 키 오류의 재현을 요구하지 않으며 각 응답 시각/해시를 독립적으로 보존한다. 이번 출력으로 `validation/export_quoted.py`를 실행하면 표본·지표를 재생성한다(해당 local raw 필요).

테스트 46개 통과·1개 skip(최초 raw는 Git 제외). 추가된 테스트는 따옴표/비따옴표 파싱 동등성, 원문 구성값 기반 PNU와 독립 Match 구분, 블록 PNU 거부, nonfinite/음수 면적, 실제 정상·오류 본문 해시·파싱을 검증한다. VWorld 키 활성/서비스·도메인 범위와 실거래 활용신청 승인, 독립 공식 구역 경계·PNU는 계속 확인해야 한다. Notion Done=false와 Draft PR 유지.
