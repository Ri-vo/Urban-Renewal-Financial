# R3 → B1 / X1 / DEV2 · Alpha 인계

[r3_alpha_handoff.json](../../data/processed/r3_alpha_handoff.json)은 현행 B1 `services/data_adapter/schema.json#/$defs/field`로 검증된 field별 `{value,evidence}` 예시다. **전체 B1 API response나 승인된 X1 공유 스키마 변경은 아니다.** 기존 B1 vendor(0897c9b 기반)는 유지하며 새 거래 sample은 채택 전 별도 provenance/version 확인을 요구한다.

| 수신자 | 인계·조치 | 안전 경계 |
| --- | --- | --- |
| [B1](https://app.notion.com/p/40ffdcc06fc7815b8617ee34d285171b) | 현재 market302/296/6 및4페이지 manifest, 원천6개 Source Matrix, evidence field 예시 전달. 공급 adapter 채택은 B1 후속 | 기존 vendor/version 유지, 새 관찰을 과거 null fixture에 소급 덮어쓰기 금지; 운영 Gate 이전 공개 공급 금지 |
| [X1](https://app.notion.com/p/b31fdcc06fc7825dbc1d8117cfa38f3e) | observed/derived/assumed/unknown, null+reason, source/reference/retrieval/unit/CRS/hash/limitations 전달 | 새 global schema 승인 주장 금지. 시장4페이지 집계는 한 response hash를 발명하지 않고 manifest pointer 유지 |
| [DEV2](https://app.notion.com/p/67afdcc06fc78203987301c9236afacb) | 후보목록B·구월시장B·동건축B·반환필지/zone참고A, 미확정구역C/법규D 전달 | source/date/scope/결측·취소 표시. 전체고척4 경계·PNU·법적판정·PF매출로 전환 금지. 정답 없으면 unknown/미표시 |
| [G1](https://app.notion.com/p/40ffdcc06fc781bc9654f4030c94f6fa) | 기존 공식자료 URL/hash·3/9 진단·6개 unmatched 원인 가설 전달 | G1 현행 scope에 맞는 대표 검산. R3가202전수 복원을 요구하거나 G1 완료를 R3 선행조건으로 만들지 않음 |

오류 scenarios: 실제 과거 auth, 정상empty, malformed body, service timeout05, partial3/9를 보존. transport timeout은 synthetic-only. stale/source date unknown은 B1 정책과 구별하고 원천 update date를 발명하지 않는다. R3 값은 과거 관찰의 참고이며 법적 판단·인허가·상업 재배포 승인이 아니다.
