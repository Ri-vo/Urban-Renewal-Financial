# 배치 사업지 식별 결과 계약

`python -m services.source_geo.batch_identification --catalog-edition <snapshot-id> --output <result.json>`은 `SOURCE_GEO_POSTGRES_DSN`의 읽기 연결에서 반복 가능 읽기 트랜잭션으로 관측을 수집한다. 판본 ID는 명시적이며 하나 이상 지정할 수 있다. 기본적으로 R6 검토 패킷과 R8 패킷·참조 관측을 읽고 기존 해시와 계보를 검증한다. 일부 자료가 없는 환경에서는 `--without-r6` 또는 `--without-r8`을 명시해야 한다. 제외가 전체 자료 부재를 뜻하지 않는다. 명시된 카탈로그 판본이 없거나 비어 있으면 오류다. 신규 판본을 활성화하거나 DB에 쓰지 않는다.

결과는 원본 판본, 관측 키, 원문 상태, 원문 위치와 기존 PF 링크 및 사례 파일 해시를 보존한다. `verified`는 기존 `resolve_sites`의 검토된 링크를 통해서만 나온다. `supported`는 기존 R6 독립 신원 검토 또는 R8 검증 패킷의 정확한 카탈로그 참조다. `candidate`와 `ambiguous`는 조회 단서이며 `conflicting` 및 `missing`은 별도로 유지한다. R8의 지원된 사업지 참조도 필지의 공식 편입이나 경계 확정을 의미하지 않는다. PF의 `prior_links`는 원래 상태를 포함하고, 공시 위치가 여러 사업을 포함하는 경우 후보는 모호하게 남는다. PF 시설, 공식 정비구역 경계 및 Finance 채택은 각 소비처의 기존 계약을 통과해야 한다.

Package D는 저장된 결과를 `read_snapshot(path)`으로 무결성 검사 후 `for_catalog(result, catalog_id)` 또는 `for_official(result, authority, value)`로 조회한다. 인덱스는 스냅샷에 포함되어 재매칭이 필요 없다. `r8:official_registry`는 R8 패킷에서 식별한 발행기관 범위로만 해석한다. 반환 관측에는 원본 `observation`, `source_status`, `provenance`가 포함된다. 스냅샷 해시는 생성 시 데이터의 일관성과 파일 변조만 확인하며, 현재성·활성화·법적 정확성을 보증하지 않는다. 호출자는 허용된 원본 판본과 갱신 시점을 선택하고 접근 권한에 맞는 저장 위치를 사용한다. 저장 결과에는 PF 관측이 포함될 수 있으므로 공개 저장소에 커밋하지 않는다.

`summarize`의 시설·사례 수는 식별자가 있는 관측만 대상으로 한다. 한 시설/사례에서 다른 카탈로그 후보가 나타나거나 원본 링크가 복수 후보이면 해당 그룹을 `ambiguous`로 계산한다. `duplicate_observations`는 동일 관측 키로 반복 입력된 행이며, 원문 파서가 기록한 반복 위치는 별도 `duplicate_locations`로 보고한다. 이 값은 동일 시설 또는 사업의 중복 개수가 아니다.
