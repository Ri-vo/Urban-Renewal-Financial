# R8-A Error & Feedback Register

Updated: 2026-11-06T13:07:43.190911+00:00

NOT_TESTED = no real execution of that service/scenario; FAILED = an executed operation failed; BLOCKED = a claim or intended step lacks sufficient evidence/input; RESOLVED = a confirmed fix or classification was retested successfully. RESOLVED does not certify legal correctness.

**Current user action:** R8-C bounded research needs no new credential/user action. PR merge/auto-merge requires explicit user approval; product rights/activation remain separate.

Historical local failures without instrumented timestamps are explicitly marked. Recorded API events retain exact UTC timestamps; KST = UTC+09:00. Repeated occurrences are grouped without discarding their key-variable/request metadata.

## EF-01 — RESOLVED — Valid NED landUses JSON rejected by inherited R3 classifier

**service**

VWorld NED land

**endpoint**

https://api.vworld.kr/ned/data/getLandUseAttr

**operation**

getLandUseAttr JSON

**timestamp**

2026-11-06T09:13:04.074015+00:00

**env_variable**

all 3 named VWorld variables; see occurrences

**request_parameters**

```json
{
  "pnu": "1153010600101480001",
  "format": "json",
  "numOfRows": "10",
  "pageNo": "1",
  "domain": "http://localhost",
  "key": "[REDACTED]"
}
```

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

{"landUses" : {"field" : [{"cnflcAt" : "1", "ldCode" : "1153010600", "ldCodeNm" : "서울특별시 구로구 고척동", "mnnmSlno" : "148-1", "prposAreaDstrcCodeNm" : "대공방어협조구역", "cnflcAtNm" : "포함", "pnu" : "1153010600101480001", "lastUpdtDt" : "2026-10-06", "regstrSeCodeNm" : "토지

**reproducibility**

Observed for 3 variable-specific attempts. Original land bytes reproduce old parser failure; corrected bounded probes all succeed.

**confirmed_cause**

R3 classify lacks landUses response envelope; response is valid attributes, not authentication failure.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[
  {
    "action": "Offline replay of identical initial response bytes",
    "timestamp": "2026-11-06T09:37:55.737314+00:00",
    "results": [
      {
        "env_variable": "v_world_api",
        "old_R3_outcome": "invalid_schema",
        "R8_outcome": "success"
      },
      {
        "env_variable": "v_world_api_ground",
        "old_R3_outcome": "invalid_schema",
        "R8_outcome": "success"
      },
      {
        "env_variable": "v_world_api_legal",
        "old_R3_outcome": "invalid_schema",
        "R8_outcome": "success"
      }
    ]
  },
  {
    "action": "Use NED landUses envelope adapter",
    "retest": {
      "source": "land",
      "endpoint": "https://api.vworld.kr/ned/data/getLandUseAttr",
      "params": {
        "pnu": "1153010600101480001",
        "format": "json",
        "numOfRows": "100",
        "pageNo": "1",
        "domain": "http://localhost",
        "key": "[REDACTED]"
      },
      "env_variable": "v_world_api",
      "kind": "land_attributes",
      "requested_at": "2026-11-06T09:25:24.668334+00:00",
      "retry": 0,
      "http_status": 200,
      "content_type": "application/json;charset=UTF-8",
      "response_sha256": "9b60cb2d506d4cbb1dbacd4ab77e6038579d1fa215993562af70f33ed4a5ec10",
      "response_bytes": 4746,
      "saved_sha256": "9b60cb2d506d4cbb1dbacd4ab77e6038579d1fa215993562af70f33ed4a5ec10",
      "saved_path": "v_world_api-land.txt",
      "outcome": "success",
      "service_code": "",
      "record_count": 11,
      "total_count": 11,
      "truncated": false,
      "retrieved_at": "2026-11-06T09:25:24.748860+00:00"
    }
  },
  {
    "action": "Use NED landUses envelope adapter",
    "retest": {
      "source": "land",
      "endpoint": "https://api.vworld.kr/ned/data/getLandUseAttr",
      "params": {
        "pnu": "1153010600101480001",
        "format": "json",
        "numOfRows": "100",
        "pageNo": "1",
        "domain": "http://localhost",
        "key": "[REDACTED]"
      },
      "env_variable": "v_world_api_ground",
      "kind": "land_attributes",
      "requested_at": "2026-11-06T09:25:24.927406+00:00",
      "retry": 0,
      "http_status": 200,
      "content_type": "application/json;charset=UTF-8",
      "response_sha256": "9b60cb2d506d4cbb1dbacd4ab77e6038579d1fa215993562af70f33ed4a5ec10",
      "response_bytes": 4746,
      "saved_sha256": "9b60cb2d506d4cbb1dbacd4ab77e6038579d1fa215993562af70f33ed4a5ec10",
      "saved_path": "v_world_api_ground-land.txt",
      "outcome": "success",
      "service_code": "",
      "record_count": 11,
      "total_count": 11,
      "truncated": false,
      "retrieved_at": "2026-11-06T09:25:25.006037+00:00"
    }
  },
  {
    "action": "Use NED landUses envelope adapter",
    "retest": {
      "source": "land",
      "endpoint": "https://api.vworld.kr/ned/data/getLandUseAttr",
      "params": {
        "pnu": "1153010600101480001",
        "format": "json",
        "numOfRows": "100",
        "pageNo": "1",
        "domain": "http://localhost",
        "key": "[REDACTED]"
      },
      "env_variable": "v_world_api_legal",
      "kind": "land_attributes",
      "requested_at": "2026-11-06T09:25:25.174231+00:00",
      "retry": 0,
      "http_status": 200,
      "content_type": "application/json;charset=UTF-8",
      "response_sha256": "9b60cb2d506d4cbb1dbacd4ab77e6038579d1fa215993562af70f33ed4a5ec10",
      "response_bytes": 4746,
      "saved_sha256": "9b60cb2d506d4cbb1dbacd4ab77e6038579d1fa215993562af70f33ed4a5ec10",
      "saved_path": "v_world_api_legal-land.txt",
      "outcome": "success",
      "service_code": "",
      "record_count": 11,
      "total_count": 11,
      "truncated": false,
      "retrieved_at": "2026-11-06T09:25:25.305132+00:00"
    }
  }
]
```

**next_action**

Keep service-specific adapter and explicit key mapping; retain regression fixtures.

**fallback**

B1 recorded reference mode with limits; never reinterpret unsupported envelope as empty.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing to provide or approve for R8-A."
}
```

**evidence**

```json
[
  "reports/service_mapping.json",
  "reports/source_documents.json"
]
```

**occurrences**

```json
[
  {
    "source": "land",
    "endpoint": "https://api.vworld.kr/ned/data/getLandUseAttr",
    "params": {
      "pnu": "1153010600101480001",
      "format": "json",
      "numOfRows": "10",
      "pageNo": "1",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "requested_at": "2026-11-06T09:13:04.074015+00:00",
    "kind": "rest",
    "retry": 0,
    "authentication": "provided",
    "http_status": 200,
    "record_count": null,
    "content_type": "application/json;charset=UTF-8",
    "response_bytes": 4333,
    "response_sha256": "a393503d045edf27c3548c3525f09b4d1ec8562ab238def59dbe69aec0b62216",
    "outcome": "invalid_schema",
    "service_code": null,
    "saved_path": "v_world_api-land.txt",
    "saved_sha256": "a393503d045edf27c3548c3525f09b4d1ec8562ab238def59dbe69aec0b62216",
    "body_redacted": false,
    "retrieved_at": "2026-11-06T09:13:04.130090+00:00",
    "env_variable": "v_world_api",
    "response_excerpt": "{\"landUses\" : {\"field\" : [{\"cnflcAt\" : \"1\", \"ldCode\" : \"1153010600\", \"ldCodeNm\" : \"서울특별시 구로구 고척동\", \"mnnmSlno\" : \"148-1\", \"prposAreaDstrcCodeNm\" : \"대공방어협조구역\", \"cnflcAtNm\" : \"포함\", \"pnu\" : \"1153010600101480001\", \"lastUpdtDt\" : \"2026-10-06\", \"regstrSeCodeNm\" : \"토지"
  },
  {
    "source": "land",
    "endpoint": "https://api.vworld.kr/ned/data/getLandUseAttr",
    "params": {
      "pnu": "1153010600101480001",
      "format": "json",
      "numOfRows": "10",
      "pageNo": "1",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "requested_at": "2026-11-06T09:13:05.234435+00:00",
    "kind": "rest",
    "retry": 0,
    "authentication": "provided",
    "http_status": 200,
    "record_count": null,
    "content_type": "application/json;charset=UTF-8",
    "response_bytes": 4333,
    "response_sha256": "a393503d045edf27c3548c3525f09b4d1ec8562ab238def59dbe69aec0b62216",
    "outcome": "invalid_schema",
    "service_code": null,
    "saved_path": "v_world_api_ground-land.txt",
    "saved_sha256": "a393503d045edf27c3548c3525f09b4d1ec8562ab238def59dbe69aec0b62216",
    "body_redacted": false,
    "retrieved_at": "2026-11-06T09:13:05.299458+00:00",
    "env_variable": "v_world_api_ground",
    "response_excerpt": "{\"landUses\" : {\"field\" : [{\"cnflcAt\" : \"1\", \"ldCode\" : \"1153010600\", \"ldCodeNm\" : \"서울특별시 구로구 고척동\", \"mnnmSlno\" : \"148-1\", \"prposAreaDstrcCodeNm\" : \"대공방어협조구역\", \"cnflcAtNm\" : \"포함\", \"pnu\" : \"1153010600101480001\", \"lastUpdtDt\" : \"2026-10-06\", \"regstrSeCodeNm\" : \"토지"
  },
  {
    "source": "land",
    "endpoint": "https://api.vworld.kr/ned/data/getLandUseAttr",
    "params": {
      "pnu": "1153010600101480001",
      "format": "json",
      "numOfRows": "10",
      "pageNo": "1",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "requested_at": "2026-11-06T09:13:06.203644+00:00",
    "kind": "rest",
    "retry": 0,
    "authentication": "provided",
    "http_status": 200,
    "record_count": null,
    "content_type": "application/json;charset=UTF-8",
    "response_bytes": 4333,
    "response_sha256": "a393503d045edf27c3548c3525f09b4d1ec8562ab238def59dbe69aec0b62216",
    "outcome": "invalid_schema",
    "service_code": null,
    "saved_path": "v_world_api_legal-land.txt",
    "saved_sha256": "a393503d045edf27c3548c3525f09b4d1ec8562ab238def59dbe69aec0b62216",
    "body_redacted": false,
    "retrieved_at": "2026-11-06T09:13:06.266277+00:00",
    "env_variable": "v_world_api_legal",
    "response_excerpt": "{\"landUses\" : {\"field\" : [{\"cnflcAt\" : \"1\", \"ldCode\" : \"1153010600\", \"ldCodeNm\" : \"서울특별시 구로구 고척동\", \"mnnmSlno\" : \"148-1\", \"prposAreaDstrcCodeNm\" : \"대공방어협조구역\", \"cnflcAtNm\" : \"포함\", \"pnu\" : \"1153010600101480001\", \"lastUpdtDt\" : \"2026-10-06\", \"regstrSeCodeNm\" : \"토지"
  }
]
```

## EF-02 — RESOLVED — Generic GetCapabilities does not describe the NED urban endpoint

**service**

VWorld NED city

**endpoint**

https://api.vworld.kr/ned/wfs/getCtySpceWFS

**operation**

GetCapabilities discovery request (not supported by this operation)

**timestamp**

2026-11-06T09:13:04.131091+00:00

**env_variable**

all 3 named VWorld variables; see occurrences

**request_parameters**

```json
{
  "service": "WFS",
  "request": "GetCapabilities",
  "version": "1.1.0",
  "domain": "http://localhost",
  "key": "[REDACTED]"
}
```

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

<?xml version="1.0"?><wfs:FeatureCollection ...> [geometry and feature bodies omitted]

**reproducibility**

Observed for 3 variable-specific attempts. Original land bytes reproduce old parser failure; corrected bounded probes all succeed.

**confirmed_cause**

NED endpoint returned FeatureCollection to generic parameters. Official spec defines getCtySpceWFS with typename/bbox/output rather than GetCapabilities.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[
  {
    "action": "Inspect official API 106 and use typename/bbox/output/resultType/maxFeatures; no generic capabilities operation",
    "retest": {
      "source": "city",
      "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
      "params": {
        "typename": "dt_d027,dt_d028,dt_d029",
        "bbox": "37.50357252,126.8581109,37.50367211,126.85817168,EPSG:4326",
        "maxFeatures": "100",
        "resultType": "results",
        "srsName": "EPSG:4326",
        "output": "application/json",
        "domain": "http://localhost",
        "key": "[REDACTED]"
      },
      "env_variable": "v_world_api",
      "kind": "features",
      "requested_at": "2026-11-06T09:25:24.749864+00:00",
      "retry": 0,
      "http_status": 200,
      "content_type": "application/json;charset=UTF-8",
      "response_sha256": "1f1a490d708f9d7873bb8565b92bee5fddb5b5a9c9e01bc4a1bbed9b77988bd9",
      "response_bytes": 3301,
      "saved_sha256": "1f1a490d708f9d7873bb8565b92bee5fddb5b5a9c9e01bc4a1bbed9b77988bd9",
      "saved_path": "v_world_api-city.txt",
      "outcome": "success",
      "service_code": null,
      "record_count": 1,
      "total_count": 1,
      "retrieved_at": "2026-11-06T09:25:24.834387+00:00"
    }
  },
  {
    "action": "Inspect official API 106 and use typename/bbox/output/resultType/maxFeatures; no generic capabilities operation",
    "retest": {
      "source": "city",
      "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
      "params": {
        "typename": "dt_d027,dt_d028,dt_d029",
        "bbox": "37.50357252,126.8581109,37.50367211,126.85817168,EPSG:4326",
        "maxFeatures": "100",
        "resultType": "results",
        "srsName": "EPSG:4326",
        "output": "application/json",
        "domain": "http://localhost",
        "key": "[REDACTED]"
      },
      "env_variable": "v_world_api_ground",
      "kind": "features",
      "requested_at": "2026-11-06T09:25:25.008146+00:00",
      "retry": 0,
      "http_status": 200,
      "content_type": "application/json;charset=UTF-8",
      "response_sha256": "28404e0e9e9c9a3cdfd8fc50fb5fca2c9cb9fc7d861712ebd28f896f6cfe1f6a",
      "response_bytes": 3301,
      "saved_sha256": "28404e0e9e9c9a3cdfd8fc50fb5fca2c9cb9fc7d861712ebd28f896f6cfe1f6a",
      "saved_path": "v_world_api_ground-city.txt",
      "outcome": "success",
      "service_code": null,
      "record_count": 1,
      "total_count": 1,
      "retrieved_at": "2026-11-06T09:25:25.082168+00:00"
    }
  },
  {
    "action": "Inspect official API 106 and use typename/bbox/output/resultType/maxFeatures; no generic capabilities operation",
    "retest": {
      "source": "city",
      "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
      "params": {
        "typename": "dt_d027,dt_d028,dt_d029",
        "bbox": "37.50357252,126.8581109,37.50367211,126.85817168,EPSG:4326",
        "maxFeatures": "100",
        "resultType": "results",
        "srsName": "EPSG:4326",
        "output": "application/json",
        "domain": "http://localhost",
        "key": "[REDACTED]"
      },
      "env_variable": "v_world_api_legal",
      "kind": "features",
      "requested_at": "2026-11-06T09:25:25.307131+00:00",
      "retry": 0,
      "http_status": 200,
      "content_type": "application/json;charset=UTF-8",
      "response_sha256": "b65e93dfcfb281cf9f71c1b8b1f6e7656e006539aca9f7d4bd26c4f8c9e5ba36",
      "response_bytes": 3301,
      "saved_sha256": "b65e93dfcfb281cf9f71c1b8b1f6e7656e006539aca9f7d4bd26c4f8c9e5ba36",
      "saved_path": "v_world_api_legal-city.txt",
      "outcome": "success",
      "service_code": null,
      "record_count": 1,
      "total_count": 1,
      "retrieved_at": "2026-11-06T09:25:25.379239+00:00"
    }
  }
]
```

**next_action**

Keep service-specific adapter and explicit key mapping; retain regression fixtures.

**fallback**

B1 recorded reference mode with limits; never reinterpret unsupported envelope as empty.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing to provide or approve for R8-A."
}
```

**evidence**

```json
[
  "reports/service_mapping.json",
  "reports/source_documents.json"
]
```

**occurrences**

```json
[
  {
    "source": "city",
    "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
    "params": {
      "service": "WFS",
      "request": "GetCapabilities",
      "version": "1.1.0",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "requested_at": "2026-11-06T09:13:04.131091+00:00",
    "kind": "capabilities",
    "retry": 0,
    "authentication": "provided",
    "http_status": 200,
    "record_count": null,
    "content_type": "text/xml; subtype=gml/2.1.2",
    "response_bytes": 3751754,
    "response_sha256": "36a35243859670ce58334b4586f7cb4aaacbd806af3bc9ad52bb0ad1750d6afb",
    "outcome": "invalid_schema",
    "service_code": null,
    "saved_path": "v_world_api-city.txt",
    "saved_sha256": "f51a8c18601bb2732a30e9ed312a45f1742982b811bf04b7ba087760ab17c6d1",
    "body_redacted": true,
    "retrieved_at": "2026-11-06T09:13:05.134387+00:00",
    "env_variable": "v_world_api",
    "response_excerpt": "<?xml version=\"1.0\"?><wfs:FeatureCollection ...> [geometry and feature bodies omitted]"
  },
  {
    "source": "city",
    "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
    "params": {
      "service": "WFS",
      "request": "GetCapabilities",
      "version": "1.1.0",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "requested_at": "2026-11-06T09:13:05.300458+00:00",
    "kind": "capabilities",
    "retry": 0,
    "authentication": "provided",
    "http_status": 200,
    "record_count": null,
    "content_type": "text/xml; subtype=gml/2.1.2",
    "response_bytes": 3751754,
    "response_sha256": "7fc1f28381f365f23c36afd2285fc504f8781b02d31a70b0f5235e110433f8af",
    "outcome": "invalid_schema",
    "service_code": null,
    "saved_path": "v_world_api_ground-city.txt",
    "saved_sha256": "53f44a9611bcd4ff751fa4d8e70527a15efba579c8fe4a5e6f3af3260455fb29",
    "body_redacted": true,
    "retrieved_at": "2026-11-06T09:13:06.128447+00:00",
    "env_variable": "v_world_api_ground",
    "response_excerpt": "<?xml version=\"1.0\"?><wfs:FeatureCollection ...> [geometry and feature bodies omitted]"
  },
  {
    "source": "city",
    "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
    "params": {
      "service": "WFS",
      "request": "GetCapabilities",
      "version": "1.1.0",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "requested_at": "2026-11-06T09:13:06.267278+00:00",
    "kind": "capabilities",
    "retry": 0,
    "authentication": "provided",
    "http_status": 200,
    "record_count": null,
    "content_type": "text/xml; subtype=gml/2.1.2",
    "response_bytes": 3751754,
    "response_sha256": "7084f46c9bb9d9d46c691aee35cae1f33faf2c23338b2b287e3f43b5da1d9054",
    "outcome": "invalid_schema",
    "service_code": null,
    "saved_path": "v_world_api_legal-city.txt",
    "saved_sha256": "621e7ea7b0aa70ee4ee77661496a396b5366d411ae48b951292a52620fff67e8",
    "body_redacted": true,
    "retrieved_at": "2026-11-06T09:13:06.729080+00:00",
    "env_variable": "v_world_api_legal",
    "response_excerpt": "<?xml version=\"1.0\"?><wfs:FeatureCollection ...> [geometry and feature bodies omitted]"
  }
]
```

## EF-03 — FAILED — Daeheung2 official notice PDF and boundary JPG download failures

**service**

Eum public notice attachments

**endpoint**

https://www.eum.go.kr/web/FileDownload.do

**operation**

POST FileDownload.do (public form; no API key)

**timestamp**

2026-11-06T09:24:00.825939+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{
  "file": "/2019/12/31/395000/395228/1.정비구역(변경)지정및지형도면고시도(변경없음).jpg",
  "gosi": "Y",
  "seq": "395228",
  "mobile_yn": ""
}
```

**http_status**

500

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

시스템 에러 안내 시스템 에러 안내 요청하신 페이지가 없거나 처리 중에 오류가 발생했습니다. 서비스 이용에 불편을 드려 죄송합니다. 입력하신 주소가 정확한지 확인 후 다시 시도해 주시기 바랍니다. 도움이 필요하신 경우, 02-838-4405 로 전화주시거나 luris@korea.kr 로 메일주시기 바랍니다.

**reproducibility**

YES. Each of 2 exact file POSTs returned HTTP500/1932 bytes initially and on one independent retest.

**confirmed_cause**

Server returned an HTML system-error page instead of each requested PDF/JPG. Exact backend cause is not exposed.

**hypotheses**

```json
[
  "Missing backend attachment, provider processing failure, or attachment routing problem; none confirmed. Not evidence that the official source never exists."
]
```

**fixes_and_retests**

```json
[
  {
    "action": "Use the exact POST fields from the official HTML form; no guessed GET link",
    "result": [
      {
        "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
        "method": "POST",
        "params": {
          "file": "/2019/12/31/395000/395228/1.정비구역(변경)지정및지형도면고시도(변경없음).jpg",
          "gosi": "Y",
          "seq": "395228",
          "mobile_yn": ""
        },
        "retrieved_at": "2026-11-06T09:24:00.825939+00:00",
        "http_status": 500,
        "bytes": 1932,
        "content_type": "text/html; charset=euc-kr",
        "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
        "interpretation": "not yet interpreted"
      },
      {
        "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
        "method": "POST",
        "params": {
          "file": "/2019/12/31/395000/395228/0.고시문(대전광역시 고시 제2019-150호)(대흥2구역).pdf",
          "gosi": "Y",
          "seq": "395228",
          "mobile_yn": ""
        },
        "retrieved_at": "2026-11-06T09:24:00.975868+00:00",
        "http_status": 500,
        "bytes": 1932,
        "content_type": "text/html; charset=euc-kr",
        "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
        "interpretation": "not yet interpreted"
      }
    ]
  },
  {
    "action": "Repeat each public POST once without redirects",
    "result": [
      {
        "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
        "method": "POST",
        "params": {
          "file": "/2019/12/31/395000/395228/1.정비구역(변경)지정및지형도면고시도(변경없음).jpg",
          "gosi": "Y",
          "seq": "395228",
          "mobile_yn": ""
        },
        "retrieved_at": "2026-11-06T09:34:24.296100+00:00",
        "http_status": 500,
        "bytes": 1932,
        "content_type": "text/html; charset=euc-kr",
        "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
        "interpretation": "retest of previously observed failure",
        "requested_at": "2026-11-06T09:34:24.142918+00:00",
        "response_excerpt": "시스템 에러 안내 시스템 에러 안내 요청하신 페이지가 없거나 처리 중에 오류가 발생했습니다. 서비스 이용에 불편을 드려 죄송합니다. 입력하신 주소가 정확한지 확인 후 다시 시도해 주시기 바랍니다. 도움이 필요하신 경우, 02-838-4405 로 전화주시거나 luris@korea.kr 로 메일주시기 바랍니다.",
        "provider_error_code": null,
        "env_variable": null,
        "operation": "POST public attachment download; no API key"
      },
      {
        "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
        "method": "POST",
        "params": {
          "file": "/2019/12/31/395000/395228/0.고시문(대전광역시 고시 제2019-150호)(대흥2구역).pdf",
          "gosi": "Y",
          "seq": "395228",
          "mobile_yn": ""
        },
        "retrieved_at": "2026-11-06T09:34:24.446813+00:00",
        "http_status": 500,
        "bytes": 1932,
        "content_type": "text/html; charset=euc-kr",
        "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
        "interpretation": "retest of previously observed failure",
        "requested_at": "2026-11-06T09:34:24.296100+00:00",
        "response_excerpt": "시스템 에러 안내 시스템 에러 안내 요청하신 페이지가 없거나 처리 중에 오류가 발생했습니다. 서비스 이용에 불편을 드려 죄송합니다. 입력하신 주소가 정확한지 확인 후 다시 시도해 주시기 바랍니다. 도움이 필요하신 경우, 02-838-4405 로 전화주시거나 luris@korea.kr 로 메일주시기 바랍니다.",
        "provider_error_code": null,
        "env_variable": null,
        "operation": "POST public attachment download; no API key"
      }
    ]
  }
]
```

**next_action**

Seek an alternate municipal official archive or dated boundary coordinates/CRS and a complete nonpersonal schedule. Do not keep retrying the same failing attachment.

**fallback**

Retrieved urban thematic geometry supports reference comparison only; keep authoritative boundary/full membership null.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None for R8-A. For a later formal information-disclosure request, approve sending it first; alternatively provide a dated official boundary vector/CRS and full nonpersonal parcel schedule, if already available."
}
```

**evidence**

```json
[
  "reports/attachment_attempts.json",
  "reports/attachment_retests.json",
  "reports/source_documents.json"
]
```

**occurrences**

```json
[
  {
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/2019/12/31/395000/395228/1.정비구역(변경)지정및지형도면고시도(변경없음).jpg",
      "gosi": "Y",
      "seq": "395228",
      "mobile_yn": ""
    },
    "retrieved_at": "2026-11-06T09:24:00.825939+00:00",
    "http_status": 500,
    "bytes": 1932,
    "content_type": "text/html; charset=euc-kr",
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "interpretation": "not yet interpreted"
  },
  {
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/2019/12/31/395000/395228/0.고시문(대전광역시 고시 제2019-150호)(대흥2구역).pdf",
      "gosi": "Y",
      "seq": "395228",
      "mobile_yn": ""
    },
    "retrieved_at": "2026-11-06T09:24:00.975868+00:00",
    "http_status": 500,
    "bytes": 1932,
    "content_type": "text/html; charset=euc-kr",
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "interpretation": "not yet interpreted"
  }
]
```

## EF-04 — BLOCKED — Daeheung2 exact parcel is disjoint from retrieved redevelopment thematic polygon

**service**

VWorld cadastral WFS + NED urban thematic

**endpoint**

```json
[
  "https://api.vworld.kr/req/wfs",
  "https://api.vworld.kr/ned/wfs/getCtySpceWFS"
]
```

**operation**

exact-PNU GetFeature → observed-parcel BBOX → EPSG:5179 intersection

**timestamp**

2026-11-06T09:18:49.778986+00:00

**env_variable**

```json
{
  "parcel": "v_world_api",
  "city": "v_world_api_legal"
}
```

**request_parameters**

```json
{
  "parcel": {
    "service": "WFS",
    "request": "GetFeature",
    "version": "1.1.0",
    "typeName": "lp_pa_cbnd_bubun",
    "outputFormat": "application/json",
    "srsName": "EPSG:4326",
    "maxFeatures": "10",
    "filter": "<Filter><PropertyIsEqualTo><PropertyName>pnu</PropertyName><Literal>3014010500103850015</Literal></PropertyIsEqualTo></Filter>",
    "domain": "http://localhost",
    "key": "[REDACTED]"
  },
  "city": {
    "typename": "dt_d027,dt_d028,dt_d029",
    "bbox": "36.32052683,127.42702861,36.32057992,127.42715554,EPSG:4326",
    "maxFeatures": "100",
    "resultType": "results",
    "srsName": "EPSG:4326",
    "output": "application/json",
    "domain": "http://localhost",
    "key": "[REDACTED]"
  }
}
```

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

```json
{
  "parcel_pnu": "3014010500103850015",
  "parcel_id": [
    "lp_pa_cbnd_bubun.9444672"
  ],
  "urban_properties": [
    {
      "id": "dt_d029.fid-5a327ab4_1a1b01825f4_-3d2d",
      "src_objectid": 2415,
      "manage_no": "63000003014020060002UDT1000001001",
      "last_updt_dt": "2026-10-05Z",
      "src_signgu_code": "30140",
      "spfc_dstrc_code": "UDT100",
      "spfc_dstrc_code_nm": "정비구역",
      "ntfc_de": null,
      "job_refrn_cn": "대흥2구역주택재개발"
    }
  ],
  "intersection_area_m2": 0,
  "relation": "disjoint",
  "raw_geometry": "omitted"
}
```

**reproducibility**

YES for hash-pinned private replay. Both exact responses have valid CRS/polygons. No second live source snapshot claimed.

**confirmed_cause**

The returned polygons have zero positive-area intersection; a BBOX result is not proof of polygon overlap or membership.

**hypotheses**

```json
[
  "Historical vicinity address vs current parcel, partial inclusion, dataset vintage, or provider geometry discrepancy; no independent source identifies which."
]
```

**fixes_and_retests**

```json
[
  {
    "action": "Check exact returned PNU/address, response EPSG:4326, polygon validity; project both into EPSG:5179. Repeat private hash-pinned replay.",
    "result": "Same disjoint result, no repair/buffer/nearby parcel substitution."
  }
]
```

**next_action**

Compare a dated official parcel schedule and same-version legal boundary before diagnosing or claiming membership.

**fallback**

Retain candidate identity and separately retrieved datasets; expose discrepancy; official boundary/full-PNU remain null.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing to provide or approve for R8-A."
}
```

**evidence**

```json
[
  "reports/transfer.json",
  "reports/request_manifest.json"
]
```

## EF-05 — BLOCKED — 199 local history rows have no source parcel identifier

**service**

Local CH_D157 land-movement archive

**endpoint**

C:/Users/sunny/Downloads/CH_D157_00_20261104.zip

**operation**

ZIP member/schema/CP949/PNU inspection

**timestamp**

2026-11-06T09:35:03.933750+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{
  "archive_sha256": "123f0476fb1ecca7d7fa69574d680e3cec58db2206ed0263a6c3382e14eb866f",
  "member": "CH_D157_00_20261104.csv",
  "member_sha256": "efe33096a8c181cc0ad154eebbf8800b15a86f44a74283f82c70987cd3269c0e"
}
```

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

```json
{
  "rows": 6762,
  "blank_identifiers": 199,
  "malformed_csv_rows": 0
}
```

**reproducibility**

YES on identical archive/member SHA. CSV is readable; these identifier fields are empty.

**confirmed_cause**

Source values are blank; no evidence of a ZIP/decoding failure.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[
  {
    "action": "Strict CP949 decode, 20-column schema, no dropped rows; count blank IDs separately.",
    "result": "6762 parsed, 199 blank identifiers retained as unresolved."
  }
]
```

**next_action**

Keep rows outside exact PNU matching; request a documented fuller export only if historical lineage becomes necessary.

**fallback**

Use current explicit cadastral queries; archive remains supplementary.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "No file is required to finish R8-A. If you need these 199 rows resolved later, provide the original export filter/request metadata or a corrected official export; no invented IDs will be inserted."
}
```

**evidence**

```json
[
  "reports/local_inventory.json"
]
```

## EF-06 — RESOLVED — 1649 history identifiers use closed-register flags 8/9

**service**

Local CH_D157 + existing B1 PNU syntax contract

**endpoint**

C:/Users/sunny/Downloads/CH_D157_00_20261104.zip

**operation**

Compare identifier character 11 with source register code/name

**timestamp**

2026-11-06T09:37:55.737314+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{
  "archive_sha256": "123f0476fb1ecca7d7fa69574d680e3cec58db2206ed0263a6c3382e14eb866f"
}
```

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

```json
{
  "flag8": "1634 rows / 대장구분코드=8 / 토지대장(폐쇄)",
  "flag9": "15 rows / 대장구분코드=9 / 임야대장(폐쇄)",
  "B1_current_PNU_syntax_accepted": 4914
}
```

**reproducibility**

YES for fixed archive SHA. All 1649 noncurrent flags agree with source closed-register labels.

**confirmed_cause**

Historical closed-register identifiers are outside B1 current parcel flag 1/2 contract; not proof of corrupt ZIP or an invalid official historical record.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[
  {
    "action": "Inspect register codes/names, split closed identifiers from blank fields; preserve raw history identifier.",
    "result": "1634+15 closed-register rows; no 8→1 or 9→2 auto-conversion."
  }
]
```

**next_action**

Keep current-PNU and historical identifier semantics separate. Independent lineage evidence is required before mapping a closed record to a current parcel.

**fallback**

Use direct current cadastral lookup; do not alter B1 contract.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing to provide or approve for R8-A."
}
```

**evidence**

```json
[
  "reports/local_inventory.json",
  "inventory.py"
]
```

## EF-07 — BLOCKED — No history events for any of the three queried sample PNUs

**service**

Local CH_D157 subset lookup (not an API error)

**endpoint**

C:/Users/sunny/Downloads/CH_D157_00_20261104.zip

**operation**

Exact raw-identifier lookup for 3 fixed sample PNUs

**timestamp**

2026-11-06T09:35:03.933750+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{
  "sample_pnus": {
    "1153010600101480001": 0,
    "3014010500103850015": 0,
    "2650010500101480004": 0
  }
}
```

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

```json
{
  "1153010600101480001": 0,
  "3014010500103850015": 0,
  "2650010500101480004": 0
}
```

**reproducibility**

YES on this file. Zero rows is a successful lookup, but it cannot validate sample split/merge lineage.

**confirmed_cause**

This local export contains no exact raw-ID matches for the selected sample PNUs.

**hypotheses**

```json
[
  "Date/region/export filters or no events in this subset; full historical coverage and original export filters are unavailable."
]
```

**fixes_and_retests**

```json
[
  {
    "action": "Retain all samples in denominator; check fixed archive exactly.",
    "result": "0/3 with history rows, no sample replacement."
  }
]
```

**next_action**

Only if lineage is required, obtain a source export covering the relevant dates/regions/current and closed IDs.

**fallback**

Current cadastral responses and explicit unknown lineage; absence of events is not asserted.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing to provide or approve for R8-A."
}
```

**evidence**

```json
[
  "reports/local_inventory.json"
]
```

## EF-08 — RESOLVED — Restricted Git writes, public HTTP access and loopback sockets

**service**

Local execution permissions

**endpoint**

workspace .git; public provider hosts; 127.0.0.1 test servers

**operation**

git fetch/worktree; public documentation/API GET; root HTTP integration tests

**timestamp**

Not applicable / unavailable as explained in this entry.

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{
  "branch": "experiment/r8-a-api-transfer",
  "worktree": ".worktrees/r8-a"
}
```

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

cannot open .git/FETCH_HEAD: Permission denied; ConnectionError on restricted public HTTP; WinError 10013 for loopback tests

**reproducibility**

Failures occurred within restricted execution. Authorized execution succeeded; no provider permission/auth failure inferred.

**confirmed_cause**

Local execution permission boundary, not bad API keys or provider denial.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[
  {
    "action": "Use approved Git/public HTTP/loopback execution permissions.",
    "result": "Dedicated worktree created; all final API calls succeed; root tests 138 passed +8 subtests."
  },
  {
    "action": "Timestamped final R8 regression including feedback-state and archive handling tests",
    "started_at": "2026-11-06T09:39:21.412365+00:00",
    "finished_at": "2026-11-06T09:39:23.139111+00:00",
    "result": "23 PASS; this is offline/synthetic guard verification, not a provider failure test"
  }
]
```

**next_action**

Use the same explicit execution permissions for required local network tests; do not change credentials or weaken service guards.

**fallback**

Offline tests/private replay; no claim of live success without network.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing to provide or approve for R8-A."
}
```

**evidence**

```json
[
  "reports/service_mapping.json",
  "reports/request_manifest.json",
  "README.md"
]
```

**timestamp_limitation**

Original local tool errors did not emit an exact UTC timestamp; do not infer one from later file mtimes. API retests have exact timestamps in manifests. Root rerun succeeded before this register update.

## EF-09 — RESOLVED — Windows checkout newline conversion broke existing byte-pinned fixtures

**service**

Existing R2/B2/V1 provenance validation

**endpoint**

```json
[
  "experiments/r2-screening-rules/screening.py",
  "experiments/r2-screening-rules/fixtures/gocheok4.json",
  "services/screening_adapter/fixtures/gocheok4.json",
  "urban-renewal-data/fixtures/dev1/synthetic_financed.json"
]
```

**operation**

Root regression import/provenance/hash checks

**timestamp**

Not applicable / unavailable as explained in this entry.

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{}
```

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

RuntimeError r2_upstream_digest_mismatch; AssertionError fixture SHA mismatch; ValueError fixture_version_changed

**reproducibility**

YES with Windows CRLF checkout; LF-normalized bytes equal exact HEAD blobs.

**confirmed_cause**

core.autocrlf=true changed checkout bytes. Independent expected hashes match Git HEAD blobs; no source logic or oracle values changed.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[
  {
    "action": "In this dedicated worktree only, restore identical HEAD blob bytes for four pinned files; keep constants/tests unchanged.",
    "result": "Root 138 tests +8 subtests pass with local sockets enabled."
  },
  {
    "action": "Timestamped final R8 regression including feedback-state and archive handling tests",
    "started_at": "2026-11-06T09:39:21.412365+00:00",
    "finished_at": "2026-11-06T09:39:23.139111+00:00",
    "result": "23 PASS; this is offline/synthetic guard verification, not a provider failure test"
  }
]
```

**next_action**

Keep these unrelated files out of the PR; restore original checkout form after local tests. Linux CI will validate canonical LF blobs.

**fallback**

Validate in canonical LF checkout; never update provenance hashes to hide a mismatch.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing to provide or approve for R8-A."
}
```

**evidence**

```json
[
  "README.md",
  "reports/upstream_evidence.json"
]
```

**timestamp_limitation**

Exact first-failure timestamp was not instrumented. Retest outcomes are preserved from tool execution; future test runs use timestamped validation records.

## EF-10 — RESOLVED — Synthetic missing geometry initially raised AttributeError

**service**

R8 geometry_check negative test; synthetic, not a live dataset failure

**endpoint**

pipeline.py::geometry_check

**operation**

Pass None geometry to independent negative fixture

**timestamp**

Not applicable / unavailable as explained in this entry.

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{
  "geometry": null,
  "crs": "EPSG:4326"
}
```

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

AttributeError: 'NoneType' object has no attribute 'get'

**reproducibility**

Original guard defect was reproduced in a synthetic test. Corrected code returns valid=false/reason=missing_geometry.

**confirmed_cause**

shape(None) was called before checking the geometry envelope.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[
  {
    "action": "Reject non-dict geometry before Shapely parsing. Add unknown CRS/axis/NaN/invalid polygon negative cases.",
    "result": "R8-A suite passes; all 3 live parcel/thematic CRS checks pass."
  },
  {
    "action": "Timestamped final R8 regression including feedback-state and archive handling tests",
    "started_at": "2026-11-06T09:39:21.412365+00:00",
    "finished_at": "2026-11-06T09:39:23.139111+00:00",
    "result": "23 PASS; this is offline/synthetic guard verification, not a provider failure test"
  }
]
```

**next_action**

Retain negative regression. Do not label real CRS/geometry failures when none occurred.

**fallback**

Null geometry + reason; no automatic polygon repair.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing to provide or approve for R8-A."
}
```

**evidence**

```json
[
  "tests/test_transfer.py",
  "pipeline.py"
]
```

**timestamp_limitation**

Original unittest run lacked exact timestamps. Subsequent timestamped validation will record final guard retest.

## EF-11 — NOT_TESTED — Live authentication/permission/empty/CRS failure scenarios not observed

**service**

VWorld real failure scenarios (not the successful services)

**endpoint**

Not applicable / unavailable as explained in this entry.

**operation**

No deliberate invalid-key/provider-permission/outage/empty/CRS-corruption live tests

**timestamp**

2026-11-06T09:37:55.737314+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{}
```

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

No failed live authentication, provider permission denial, successful-empty API response, or bad-CRS provider response occurred in final probes.

**reproducibility**

NOT_TESTED live; synthetic error-classification and CRS guard fixtures passed.

**confirmed_cause**

No observed live failure to diagnose.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[
  {
    "action": "Use synthetic INVALID_KEY/INCORRECT_KEY/PARAM_REQUIRED/OVER_REQUEST_LIMIT/SYSTEM_ERROR/403/503/empty/CRS fixtures.",
    "result": "Expected distinct categories; not evidence these providers failed."
  },
  {
    "action": "Timestamped final R8 regression including feedback-state and archive handling tests",
    "started_at": "2026-11-06T09:39:21.412365+00:00",
    "finished_at": "2026-11-06T09:39:23.139111+00:00",
    "result": "23 PASS; this is offline/synthetic guard verification, not a provider failure test"
  }
]
```

**next_action**

If an actual failure occurs, append timestamped sanitized request/response and retest; never fabricate a provider outage.

**fallback**

Existing per-service mapping and offline safety guards.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing to provide or approve for R8-A."
}
```

**evidence**

```json
[
  "tests/test_transfer.py",
  "reports/service_mapping.json"
]
```

## EF-12 — NOT_TESTED — National law API and optional historical thematic service are outside this run

**service**

National Law Information Open API (R8-B); historical thematic service

**endpoint**

Not applicable / unavailable as explained in this entry.

**operation**

No requests issued; not connected / unnecessary for current transfer comparison

**timestamp**

2026-11-06T09:37:55.737314+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{}
```

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

No response exists. Service untested, not failed.

**reproducibility**

NOT_TESTED

**confirmed_cause**

User explicitly excludes law API from R8-A; historical comparison was unnecessary.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[]
```

**next_action**

R8-B separately handles official law API approval/credential/spec/text validation. Historical theme only when a dated comparison requires it.

**fallback**

Current spatial attributes with no statutory applicability assertion.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing for R8-A. When starting R8-B, obtain official service approval and configure its credential privately; do not paste it into chat. No credential has been requested now."
}
```

**evidence**

```json
[
  "README.md",
  "https://app.notion.com/p/410fdcc06fc7813d96e4c3e1a8c0c862"
]
```

## EF-13 — BLOCKED — No independently verified current boundary version or complete parcel schedule

**service**

Official spatial-evidence validation across 3 cases

**endpoint**

reports/transfer.json

**operation**

Compare retrieved theme provenance against same-version authoritative boundary + full schedule

**timestamp**

2026-11-06T09:18:49.849903+00:00

**env_variable**

v_world_api_legal for urban layer; official schedule has no API key in this run

**request_parameters**

```json
{
  "cases": [
    "gocheok-control",
    "daeheung2",
    "namcheon2"
  ]
}
```

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

```json
{
  "Gocheok_ntfc_de": "20140313",
  "Daeheung_ntfc_de": null,
  "Namcheon_ntfc_de": null,
  "verified_holdout_boundaries": "0/2",
  "complete_holdout_membership": "0/2"
}
```

**reproducibility**

YES: missing independent materials remain absent in the inspected evidence. This is not a claim all official routes are exhausted.

**confirmed_cause**

Returned thematic vectors do not independently establish current legal object/version or full-PNU population; required schedules not acquired.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[
  {
    "action": "Inspect manage_no/ntfc_de/update fields; attempt official Daeheung attachments and retry.",
    "result": "Reference vectors retrieved; legal boundary/full-membership remain null."
  }
]
```

**next_action**

Acquire same-version legal vector/CRS and complete nonpersonal schedule before upgrading claims; R8-A method may close with this measured gap.

**fallback**

Reference-only geometry diagnostics; candidate identity and attributes remain separately available.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing to provide or approve for R8-A."
}
```

**evidence**

```json
[
  "reports/transfer.json",
  "reports/attachment_retests.json"
]
```

## EF-14 — BLOCKED — Commercial caching/display and redistribution rights not confirmed

**service**

Spatial source usage-rights gate

**endpoint**

```json
[
  "https://www.data.go.kr/data/15123973/openapi.do",
  "https://www.data.go.kr/data/259114/linkedData.do"
]
```

**operation**

Inspect published dataset license and provider operational terms

**timestamp**

2026-11-06T09:37:55.737314+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{}
```

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

15123973: 이용허락범위 제한 없음; operational stage separately reviewed. Urban linked metadata license field blank. Account operational authorization not inspected.

**reproducibility**

Published metadata captured with source SHA. No account-level production approval was tested.

**confirmed_cause**

Public dataset metadata is insufficient to establish all serving/caching/commercial terms for these combined services.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[
  {
    "action": "Keep source polygons private; publish scalar diagnostics and provenance only.",
    "result": "No product geometry activation or raw polygon publication."
  }
]
```

**next_action**

I2/production owner confirms exact service/account/redistribution terms before serving data.

**fallback**

Catalog/evidence references and limited internal research; G1 restricted SHP remains unused for product serving.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "Nothing for R8-A. Before commercial serving, provide existing provider operational approval/terms if available, or approve a separate permission inquiry; no inquiry has been sent."
}
```

**evidence**

```json
[
  "reports/source_documents.json",
  "README.md"
]
```

## EF-15 — RESOLVED — Notion free-block limit grace notice while writes succeeded

**service**

Notion connected workspace

**endpoint**

Notion create_pages/update_page

**operation**

Create R8-A/R8-B pages and update existing R8/R8-A content

**timestamp**

2026-11-06T09:21:44.872Z

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{}
```

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

block_limit_grace; grace_period_ends_at=2026-11-07T09:21:44.872Z. Creation returned both page IDs; subsequent content updates succeeded.

**reproducibility**

Notice was returned on creation; writes have succeeded. Future post-grace write behavior is NOT_TESTED.

**confirmed_cause**

Workspace free-block allowance exhausted, with temporary write grace; current task pages were saved.

**hypotheses**

```json
[]
```

**fixes_and_retests**

```json
[
  {
    "action": "Preserve returned IDs and continue editing the same pages; do not create replacements.",
    "result": "R8-A/R8-B and progress updates saved."
  }
]
```

**next_action**

Keep register in Git as well; report any actual later write rejection. Workspace owner may need to address its plan for work after grace ends.

**fallback**

Version-controlled report and PR link; no content duplication or automatic upgrade.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "No action required for current successful writes. If Notion stops accepting content after 2026-11-07 18:21 KST, the workspace owner must address the plan/block allowance; no purchase/upgrade is requested or authorized here."
}
```

**evidence**

```json
[
  "https://app.notion.com/p/410fdcc06fc781f4abe6c3c99f08e293"
]
```

## R8C-01 — RESOLVED — Local network denial recovered; not provider outage

**service**

city

**endpoint**

https://api.vworld.kr/ned/wfs/getCtySpceWFS

**operation**

Evidence audit

**timestamp**

2026-11-06T10:21:37.837119+00:00

**env_variable**

v_world_api_legal

**request_parameters**

```json
{
  "typename": "dt_d027,dt_d028,dt_d029",
  "bbox": "32,124,39.5,132,EPSG:4326",
  "maxFeatures": "1000",
  "resultType": "results",
  "srsName": "EPSG:4326",
  "output": "application/json",
  "domain": "http://localhost",
  "key": "[REDACTED]"
}
```

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 2,
  "details": "One actual corrective retry; first event transport_error, second HTTP200 with 1000/2680 objects. Both retained."
}
```

**confirmed_cause**

Initial restricted execution could not connect; the identical request succeeded under permitted execution.

**hypotheses**

```json
[
  "Provider-wide outage is not supported."
]
```

**fixes_and_retests**

One actual corrective retry; first event transport_error, second HTTP200 with 1000/2680 objects. Both retained.

**next_action**

No action.

**fallback**

Resume hash-pinned checkpoint, never repeat successful requests.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[
  {
    "source": "city",
    "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
    "params": {
      "typename": "dt_d027,dt_d028,dt_d029",
      "bbox": "32,124,39.5,132,EPSG:4326",
      "maxFeatures": "1000",
      "resultType": "results",
      "srsName": "EPSG:4326",
      "output": "application/json",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api_legal",
    "kind": "features",
    "requested_at": "2026-11-06T10:21:37.837119+00:00",
    "retry": 0,
    "outcome": "transport_error",
    "failure_category": "transport_error",
    "error_type": "ConnectionError",
    "retrieved_at": "2026-11-06T10:21:37.847125+00:00"
  },
  {
    "source": "city",
    "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
    "params": {
      "typename": "dt_d027,dt_d028,dt_d029",
      "bbox": "32,124,39.5,132,EPSG:4326",
      "maxFeatures": "1000",
      "resultType": "results",
      "srsName": "EPSG:4326",
      "output": "application/json",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api_legal",
    "kind": "features",
    "requested_at": "2026-11-06T10:21:51.856273+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "80bcfe5a73e6365fe2af552b8166807b830ecb292a7563194121a926576cc17a",
    "response_bytes": 3681906,
    "saved_sha256": "80bcfe5a73e6365fe2af552b8166807b830ecb292a7563194121a926576cc17a",
    "saved_path": "2c79e7fe91763192136c85fa-1.json",
    "outcome": "success",
    "service_code": null,
    "record_count": 1000,
    "total_count": 2680,
    "retrieved_at": "2026-11-06T10:21:52.669782+00:00"
  }
]
```

## R8C-02 — RESOLVED — Documented 1000-object cap resolved by spatial subdivision

**service**

city

**endpoint**

https://api.vworld.kr/ned/wfs/getCtySpceWFS

**operation**

Evidence audit

**timestamp**

2026-11-06T10:21:51.856273+00:00

**env_variable**

v_world_api_legal

**request_parameters**

```json
{
  "typename": "dt_d027,dt_d028,dt_d029",
  "bbox": "32,124,39.5,132,EPSG:4326",
  "maxFeatures": "1000",
  "resultType": "results",
  "srsName": "EPSG:4326",
  "output": "application/json",
  "domain": "http://localhost",
  "key": "[REDACTED]"
}
```

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 5,
  "details": "Longest-axis bisection finished 6 leaves; 2680 unique objects; source root total=2680; no source-ID content conflicts."
}
```

**confirmed_cause**

Root response returned 1000 while total_count=2680; truncation is observed, not empty coverage.

**hypotheses**

```json
[]
```

**fixes_and_retests**

Longest-axis bisection finished 6 leaves; 2680 unique objects; source root total=2680; no source-ID content conflicts.

**next_action**

Retain scope: bbox/source snapshot only, not national catalog completeness.

**fallback**

Partition bbox; no undocumented pagination, concurrency=1, request ceiling=80.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[
  {
    "source": "city",
    "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
    "params": {
      "typename": "dt_d027,dt_d028,dt_d029",
      "bbox": "32,124,39.5,132,EPSG:4326",
      "maxFeatures": "1000",
      "resultType": "results",
      "srsName": "EPSG:4326",
      "output": "application/json",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api_legal",
    "kind": "features",
    "requested_at": "2026-11-06T10:21:51.856273+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "80bcfe5a73e6365fe2af552b8166807b830ecb292a7563194121a926576cc17a",
    "response_bytes": 3681906,
    "saved_sha256": "80bcfe5a73e6365fe2af552b8166807b830ecb292a7563194121a926576cc17a",
    "saved_path": "2c79e7fe91763192136c85fa-1.json",
    "outcome": "success",
    "service_code": null,
    "record_count": 1000,
    "total_count": 2680,
    "retrieved_at": "2026-11-06T10:21:52.669782+00:00"
  },
  {
    "source": "city",
    "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
    "params": {
      "typename": "dt_d027,dt_d028,dt_d029",
      "bbox": "32,124,39.5,128.0,EPSG:4326",
      "maxFeatures": "1000",
      "resultType": "results",
      "srsName": "EPSG:4326",
      "output": "application/json",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api_legal",
    "kind": "features",
    "requested_at": "2026-11-06T10:21:53.761703+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "6e7c9dbe25ae07f68adc2dfef4dd5c4ee8babd9d925b0074eb695ea5e7a6c9e0",
    "response_bytes": 3546319,
    "saved_sha256": "6e7c9dbe25ae07f68adc2dfef4dd5c4ee8babd9d925b0074eb695ea5e7a6c9e0",
    "saved_path": "2e1558cddce5fdb1069921c8-0.json",
    "outcome": "success",
    "service_code": null,
    "record_count": 1000,
    "total_count": 1906,
    "retrieved_at": "2026-11-06T10:21:54.286250+00:00"
  },
  {
    "source": "city",
    "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
    "params": {
      "typename": "dt_d027,dt_d028,dt_d029",
      "bbox": "35.75,124,39.5,128.0,EPSG:4326",
      "maxFeatures": "1000",
      "resultType": "results",
      "srsName": "EPSG:4326",
      "output": "application/json",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api_legal",
    "kind": "features",
    "requested_at": "2026-11-06T10:22:01.034893+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "e4d2053bd8ce3b8530d02d6192e2e418d69f3e8e47994bc6b1d2cbaa87d9b142",
    "response_bytes": 3493840,
    "saved_sha256": "e4d2053bd8ce3b8530d02d6192e2e418d69f3e8e47994bc6b1d2cbaa87d9b142",
    "saved_path": "adcdc6ccb3fe2dbb02c77274-0.json",
    "outcome": "success",
    "service_code": null,
    "record_count": 1000,
    "total_count": 1690,
    "retrieved_at": "2026-11-06T10:22:01.539582+00:00"
  },
  {
    "source": "city",
    "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
    "params": {
      "typename": "dt_d027,dt_d028,dt_d029",
      "bbox": "35.75,126.0,39.5,128.0,EPSG:4326",
      "maxFeatures": "1000",
      "resultType": "results",
      "srsName": "EPSG:4326",
      "output": "application/json",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api_legal",
    "kind": "features",
    "requested_at": "2026-11-06T10:22:39.033991+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "91f71b2be0ac57827e4505c450151e55772a69a0682c86258ee1aaba9aa262de",
    "response_bytes": 3493840,
    "saved_sha256": "91f71b2be0ac57827e4505c450151e55772a69a0682c86258ee1aaba9aa262de",
    "saved_path": "1a54675f91946e432681e098-0.json",
    "outcome": "success",
    "service_code": null,
    "record_count": 1000,
    "total_count": 1690,
    "retrieved_at": "2026-11-06T10:22:39.574496+00:00"
  },
  {
    "source": "city",
    "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
    "params": {
      "typename": "dt_d027,dt_d028,dt_d029",
      "bbox": "35.75,126.0,37.625,128.0,EPSG:4326",
      "maxFeatures": "1000",
      "resultType": "results",
      "srsName": "EPSG:4326",
      "output": "application/json",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api_legal",
    "kind": "features",
    "requested_at": "2026-11-06T10:22:40.676803+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "5270de5964422e8e88127c29a4fa91a125655589f6cb78d90e789dda2325025e",
    "response_bytes": 3516933,
    "saved_sha256": "5270de5964422e8e88127c29a4fa91a125655589f6cb78d90e789dda2325025e",
    "saved_path": "00ca76ab6f0c0fc976b0df82-0.json",
    "outcome": "success",
    "service_code": null,
    "record_count": 1000,
    "total_count": 1571,
    "retrieved_at": "2026-11-06T10:22:41.171270+00:00"
  }
]
```

## R8C-03 — RESOLVED — Empty GeoJSON CRS null handled without geometry inference

**service**

city

**endpoint**

https://api.vworld.kr/ned/wfs/getCtySpceWFS

**operation**

Evidence audit

**timestamp**

Not applicable / unavailable as explained in this entry.

**env_variable**

v_world_api_legal

**request_parameters**

```json
{
  "typename": "dt_d027,dt_d028,dt_d029",
  "bbox": "35.75,124,39.5,126.0,EPSG:4326",
  "maxFeatures": "1000",
  "resultType": "results",
  "srsName": "EPSG:4326",
  "output": "application/json",
  "domain": "http://localhost",
  "key": "[REDACTED]"
}
```

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 1,
  "details": "Initial local AttributeError interrupted orchestration; fixed empty branch and resumed cached responses without duplicate calls. Nonempty null/conflicting CRS remains rejected."
}
```

**confirmed_cause**

A normal empty sea tile has crs=null. R8-A response_crs assumes a CRS object for nonempty geometry.

**hypotheses**

```json
[]
```

**fixes_and_retests**

Initial local AttributeError interrupted orchestration; fixed empty branch and resumed cached responses without duplicate calls. Nonempty null/conflicting CRS remains rejected.

**next_action**

No action.

**fallback**

No parcel/geometry inference from empty features.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**timestamp_limitation**

Local exception time was not separately instrumented. Exact API request times are preserved in the linked manifest; no invented exception timestamp.

**occurrences**

```json
[
  {
    "source": "city",
    "endpoint": "https://api.vworld.kr/ned/wfs/getCtySpceWFS",
    "params": {
      "typename": "dt_d027,dt_d028,dt_d029",
      "bbox": "35.75,124,39.5,126.0,EPSG:4326",
      "maxFeatures": "1000",
      "resultType": "results",
      "srsName": "EPSG:4326",
      "output": "application/json",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api_legal",
    "kind": "features",
    "requested_at": "2026-11-06T10:22:02.623834+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "3f74f00cd5e96334602ce6ca6f49e64b99401546b6e574be106c49dad7ecd313",
    "response_bytes": 148,
    "saved_sha256": "3f74f00cd5e96334602ce6ca6f49e64b99401546b6e574be106c49dad7ecd313",
    "saved_path": "40b72e58b6867cd704f9e36e-0.json",
    "outcome": "empty",
    "service_code": null,
    "record_count": 0,
    "total_count": 0,
    "retrieved_at": "2026-11-06T10:22:02.680832+00:00"
  }
]
```

## R8C-04 — RESOLVED — Request-specific FIDs are not stable source identities

**service**

R8-C measurement

**endpoint**

Not applicable / unavailable as explained in this entry.

**operation**

Evidence audit

**timestamp**

2026-11-06T10:36:53.003531+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 0,
  "details": "Replayed existing bytes: 2711 leaf occurrences -> 2680 unique layer+manage_no+src_objectid objects, matching root total. Canonical properties+geometry hashes exclude transient FID."
}
```

**confirmed_cause**

Boundary tiles repeat objects with different GeoServer FIDs. src_objectid alone also collides across jurisdictions.

**hypotheses**

```json
[]
```

**fixes_and_retests**

Replayed existing bytes: 2711 leaf occurrences -> 2680 unique layer+manage_no+src_objectid objects, matching root total. Canonical properties+geometry hashes exclude transient FID.

**next_action**

Do not persist FID as a product project ID.

**fallback**

Missing source identifiers fall back to content hash, retained conflicts block claims.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[]
```

## R8C-05 — FAILED — Six source polygons are invalid; no auto-repair

**service**

R8-C measurement

**endpoint**

https://api.vworld.kr/ned/wfs/getCtySpceWFS

**operation**

Evidence audit

**timestamp**

2026-11-06T10:21:55.381421+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 6,
  "details": "Offline replay reproduced six invalid objects; no buffer(0), tracing, replacements or geometry repairs."
}
```

**confirmed_cause**

Six acquired geometries fail Shapely validity with self-intersection/ring self-intersection.

**hypotheses**

```json
[
  "Authoritative survey correctness and geometry vintage cannot be inferred from source validity."
]
```

**fixes_and_retests**

Offline replay reproduced six invalid objects; no buffer(0), tracing, replacements or geometry repairs.

**next_action**

B1 source-quality remediation; I1/I2 validate any adopted layer.

**fallback**

Keep invalid objects out of usable reference claims; obtain corrected source or dated official geometry.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[
  {
    "object_id": "dt_d029|62600002641020250301UDT1000001001|1365",
    "reason": "invalid_geometry:Ring Self-intersection[coordinates withheld]",
    "source_request": "31017800615467e2473424a21aecd87964b9f6378e20b69f9f2587c13ea3ea71",
    "requested_at": "2026-11-06T10:21:55.381421+00:00"
  },
  {
    "object_id": "dt_d029|15000001215020040003UDT1000000003|417",
    "reason": "invalid_geometry:Ring Self-intersection[coordinates withheld]",
    "source_request": "1c7ea461adfb734594d81b169733e5260a7a079321e5175946cdf8752fdff0ca",
    "requested_at": "2026-11-06T10:21:59.192814+00:00"
  },
  {
    "object_id": "dt_d027|15000001144000000000UDR1000016016|474",
    "reason": "invalid_geometry:Ring Self-intersection[coordinates withheld]",
    "source_request": "e4cb838fb5af553fb733d5e76a4f820cb2e5ad7cdb72b7b430dff5eb300dd1d6",
    "requested_at": "2026-11-06T10:22:43.932413+00:00"
  },
  {
    "object_id": "dt_d029|62800002820020220389UDT1000001001|2408",
    "reason": "invalid_geometry:Self-intersection[coordinates withheld]",
    "source_request": "e4cb838fb5af553fb733d5e76a4f820cb2e5ad7cdb72b7b430dff5eb300dd1d6",
    "requested_at": "2026-11-06T10:22:43.932413+00:00"
  },
  {
    "object_id": "dt_d029|61100001159020150213UDT1000001001|1507",
    "reason": "invalid_geometry:Self-intersection[coordinates withheld]",
    "source_request": "e4cb838fb5af553fb733d5e76a4f820cb2e5ad7cdb72b7b430dff5eb300dd1d6",
    "requested_at": "2026-11-06T10:22:43.932413+00:00"
  },
  {
    "object_id": "dt_d029|63000003011020060109UDT1000001001|12",
    "reason": "invalid_geometry:Ring Self-intersection[coordinates withheld]",
    "source_request": "b3c1efd041f9a0153a64d15ded84cc0ba877a0a642deb45a9af342688dc189a0",
    "requested_at": "2026-11-06T10:22:48.314972+00:00"
  }
]
```

## R8C-06 — BLOCKED — Catalog lacks official IDs/addresses/PNUs

**service**

R8-C measurement

**endpoint**

Not applicable / unavailable as explained in this entry.

**operation**

Evidence audit

**timestamp**

2026-11-06T10:25:09.376981+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 0,
  "details": "All 1566 rows audited. Existing R6 exact crosswalk reused; 3 inherited reviewed IDs plus 2 frozen-holdout official IDs, no fuzzy auto-link."
}
```

**confirmed_cause**

Pinned CSV has seven fields, none an official project ID/address/PNU. Five reviewed dated source IDs supported; five row-level identity conflicts retained.

**hypotheses**

```json
[
  "Unreviewed matching names may refer to the same project, but are not confirmed."
]
```

**fixes_and_retests**

All 1566 rows audited. Existing R6 exact crosswalk reused; 3 inherited reviewed IDs plus 2 frozen-holdout official IDs, no fuzzy auto-link.

**next_action**

B1/X1: add independently reviewed source-scoped identity crosswalk and explicit versions before parcel onboarding.

**fallback**

Candidate-only catalog with stable snapshot/row identity.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[]
```

## R8C-07 — BLOCKED — Exact-name/province matching is a low-recall candidate diagnostic

**service**

R8-C measurement

**endpoint**

Not applicable / unavailable as explained in this entry.

**operation**

Evidence audit

**timestamp**

2026-11-06T10:25:09.376981+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 0,
  "details": "Exhaustive 1566-row matching against 2680 objects; 1767 objects lack object_cn. No candidate is promoted by fuzzy match."
}
```

**confirmed_cause**

28 catalog rows have exact whitespace-normalized names and province-code matches. With two reviewed aliases, 30 rows have candidates; only three district/name/geometry object claims are independently reviewed.

**hypotheses**

```json
[
  "Name differences, blank labels, stale codes, source coverage and vintage can each explain unmatched rows; proportions are not separately identified."
]
```

**fixes_and_retests**

Exhaustive 1566-row matching against 2680 objects; 1767 objects lack object_cn. No candidate is promoted by fuzzy match.

**next_action**

Do not label matcher no-hit as API outage, national nonexistence or measured false-negative ground truth.

**fallback**

Official regional project registers and source IDs; unlinked remains candidate-only.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[]
```

## R8C-08 — RESOLVED — Five official original-file blockers retrieval-resolved; original POST500s preserved

**service**

R8-C measurement

**endpoint**

https://www.eum.go.kr/web/FileDownload.do

**operation**

POST original attachment + one retry

**timestamp**

2026-11-06T10:27:50.980961+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

```json
{
  "file": "/20250908/webcommon/mapboard/WcBdMapForm.jsp/고시문(송도영남_관리처분변경).pdf",
  "gosi": "Y",
  "seq": "617384",
  "mobile_yn": ""
}
```

**http_status**

500

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 10,
  "details": "10 actual POST attempts: identical form path each retry, all preserved with status/hash/time. Official notice HTML succeeds for all five sampled cases."
}
```

**confirmed_cause**

Eum FileDownload POST returned HTTP500 HTML for each of five selected PDF/JPG files, twice each.

**hypotheses**

```json
[
  "Provider storage/session/path/back-end fault is unverified. Shared response bytes alone do not establish root cause."
]
```

**fixes_and_retests**

Five alternative official GETs succeeded and source bytes/formats were verified. R8 official follow-up reconciles all five per-file access blockers as retrieval-resolved. The ten original POST500 observations and unknown handler cause remain unchanged; document access is not official-boundary verification.

**next_action**

Do not repeat the resolved downloads. Resolve the case-specific official identity/version/full-schedule evidence in official_case_resolution.json.

**fallback**

R8-C source-format follow-up retrieved all five originals via R7-observed DownloadBig GET. See R8C-14. Original POST failures remain path-specific observations; urban vectors and acquired map images remain reference-only.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "No immediate user action. Five files are now acquired through the alternate route; same-version independently verified geometry and nonpersonal complete schedules remain missing. No external contact was sent."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json",
  "official_case_resolution.json#retrieval_blockers"
]
```

**occurrences**

```json
[
  {
    "source_row": 1443,
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/20250908/webcommon/mapboard/WcBdMapForm.jsp/고시문(송도영남_관리처분변경).pdf",
      "gosi": "Y",
      "seq": "617384",
      "mobile_yn": ""
    },
    "attempt": 0,
    "requested_at": "2026-11-06T10:27:50.980961+00:00",
    "http_status": 500,
    "bytes": 1932,
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "attachment-2848fdd0b36424931877-0",
    "outcome": "http_failure",
    "retrieved_at": "2026-11-06T10:27:51.099500+00:00"
  },
  {
    "source_row": 1443,
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/20250908/webcommon/mapboard/WcBdMapForm.jsp/고시문(송도영남_관리처분변경).pdf",
      "gosi": "Y",
      "seq": "617384",
      "mobile_yn": ""
    },
    "attempt": 1,
    "requested_at": "2026-11-06T10:27:52.101747+00:00",
    "http_status": 500,
    "bytes": 1932,
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "attachment-2848fdd0b36424931877-1",
    "outcome": "http_failure",
    "retrieved_at": "2026-11-06T10:27:52.239788+00:00"
  },
  {
    "source_row": 691,
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/2021120/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2021-457호_2021-11-17_고시문.pdf",
      "gosi": "Y",
      "seq": "517790",
      "mobile_yn": ""
    },
    "attempt": 0,
    "requested_at": "2026-11-06T10:27:53.242062+00:00",
    "http_status": 500,
    "bytes": 1932,
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "attachment-6f23605fc8d492a1ae18-0",
    "outcome": "http_failure",
    "retrieved_at": "2026-11-06T10:27:53.405649+00:00"
  },
  {
    "source_row": 691,
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/2021120/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2021-457호_2021-11-17_고시문.pdf",
      "gosi": "Y",
      "seq": "517790",
      "mobile_yn": ""
    },
    "attempt": 1,
    "requested_at": "2026-11-06T10:27:54.408184+00:00",
    "http_status": 500,
    "bytes": 1932,
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "attachment-6f23605fc8d492a1ae18-1",
    "outcome": "http_failure",
    "retrieved_at": "2026-11-06T10:27:54.574188+00:00"
  },
  {
    "source_row": 691,
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/2021120/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_정비구역 및 용도지역 결정도.jpg",
      "gosi": "Y",
      "seq": "517790",
      "mobile_yn": ""
    },
    "attempt": 0,
    "requested_at": "2026-11-06T10:27:55.576459+00:00",
    "http_status": 500,
    "bytes": 1932,
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "attachment-9dc925b8288d9b778000-0",
    "outcome": "http_failure",
    "retrieved_at": "2026-11-06T10:27:55.706031+00:00"
  },
  {
    "source_row": 691,
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/2021120/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_정비구역 및 용도지역 결정도.jpg",
      "gosi": "Y",
      "seq": "517790",
      "mobile_yn": ""
    },
    "attempt": 1,
    "requested_at": "2026-11-06T10:27:56.708559+00:00",
    "http_status": 500,
    "bytes": 1932,
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "attachment-9dc925b8288d9b778000-1",
    "outcome": "http_failure",
    "retrieved_at": "2026-11-06T10:27:56.844616+00:00"
  },
  {
    "source_row": 1317,
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_제2025-385호_고시.pdf",
      "gosi": "Y",
      "seq": "618059",
      "mobile_yn": ""
    },
    "attempt": 0,
    "requested_at": "2026-11-06T10:27:57.847579+00:00",
    "http_status": 500,
    "bytes": 1932,
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "attachment-87148d3151cdc4f89e38-0",
    "outcome": "http_failure",
    "retrieved_at": "2026-11-06T10:27:57.997185+00:00"
  },
  {
    "source_row": 1317,
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_제2025-385호_고시.pdf",
      "gosi": "Y",
      "seq": "618059",
      "mobile_yn": ""
    },
    "attempt": 1,
    "requested_at": "2026-11-06T10:27:58.999580+00:00",
    "http_status": 500,
    "bytes": 1932,
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "attachment-87148d3151cdc4f89e38-1",
    "outcome": "http_failure",
    "retrieved_at": "2026-11-06T10:27:59.153132+00:00"
  },
  {
    "source_row": 1317,
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_2025-395_01_정비구역 결정도.jpg",
      "gosi": "Y",
      "seq": "618059",
      "mobile_yn": ""
    },
    "attempt": 0,
    "requested_at": "2026-11-06T10:28:00.155831+00:00",
    "http_status": 500,
    "bytes": 1932,
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "attachment-d58cc78df6304859dbdf-0",
    "outcome": "http_failure",
    "retrieved_at": "2026-11-06T10:28:00.386528+00:00"
  },
  {
    "source_row": 1317,
    "endpoint": "https://www.eum.go.kr/web/FileDownload.do",
    "method": "POST",
    "params": {
      "file": "/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_2025-395_01_정비구역 결정도.jpg",
      "gosi": "Y",
      "seq": "618059",
      "mobile_yn": ""
    },
    "attempt": 1,
    "requested_at": "2026-11-06T10:28:01.389251+00:00",
    "http_status": 500,
    "bytes": 1932,
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "attachment-d58cc78df6304859dbdf-1",
    "outcome": "http_failure",
    "retrieved_at": "2026-11-06T10:28:01.523036+00:00"
  }
]
```

## R8C-09 — BLOCKED — Holdout identity and publication conflicts remain unresolved

**service**

R8-C measurement

**endpoint**

Not applicable / unavailable as explained in this entry.

**operation**

Evidence audit

**timestamp**

2026-11-06T10:25:09.376981+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 0,
  "details": "Official HTML inspected and attachment retrieval attempted; no current version or full parcel equality established."
}
```

**confirmed_cause**

원대2 housing-environment record cannot be identified with 원대2가 redevelopment notice. 임광3차 HTML/PDF says 2025-385, JPG names say 2025-395. 괴정7 reference is 2021-457 while an official 2025-48 amendment was located.

**hypotheses**

```json
[
  "Filename typo versus unrelated drawing version is unverified; no automatic fix. Historical parcel transition is not diagnosed."
]
```

**fixes_and_retests**

Official HTML inspected and attachment retrieval attempted; no current version or full parcel equality established.

**next_action**

Resolve through original same-version publication package and municipality archive before any official-boundary claim.

**fallback**

Preserve raw names/types/stages, source versions and null effective dates.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[]
```

## R8C-10 — BLOCKED — Complete boundary/same-version PNU evidence absent

**service**

R8-C measurement

**endpoint**

Not applicable / unavailable as explained in this entry.

**operation**

Evidence audit

**timestamp**

2026-11-06T10:25:09.376981+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 0,
  "details": "0/5 official-boundary and 0/5 full-PNU evidence established; 1561 rows outside expensive sample remain untested. Three exact vicinity parcels have successful geometry/attributes, not complete project membership."
}
```

**confirmed_cause**

No frozen holdout has an independently verified current boundary and same-version complete incorporation schedule.

**hypotheses**

```json
[]
```

**fixes_and_retests**

0/5 official-boundary and 0/5 full-PNU evidence established; 1561 rows outside expensive sample remain untested. Three exact vicinity parcels have successful geometry/attributes, not complete project membership.

**next_action**

B1/X1 preserve nulls and reasons; DEV2 display reference dates/limits; I1/I2 require adoption, rights and E2E.

**fallback**

Reference-spatial evidence only where reviewed; needs_expert, product geometry/parcel_ids/legal area null, rules OFF.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[]
```

## R8C-11 — RESOLVED — Busan municipal original retrieved; historical transport failure retained

**service**

R8-C measurement

**endpoint**

https://www.busan.go.kr/news/gosiboard/view?dataNo=107464

**operation**

Evidence audit

**timestamp**

2026-11-06T10:25:05.770532+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 1,
  "details": "Official search located the amendment; Eum 2021-457 HTML succeeded as a historical alternative. No amendment bytes were obtained."
}
```

**confirmed_cause**

Historical archive GET transport failure retained; current official archive and municipal PDF GETs succeed. The historical server/proxy/certificate cause remains unknown.

**hypotheses**

```json
[
  "Certificate/proxy/server cause is unverified. Not evidence of absence of the 2025-48 amendment."
]
```

**fixes_and_retests**

Official Busan archive and linked municipal PDF now HTTP200. Its2025-48 PDF is byte-identical to the acquired Eum copy; source hashes are in official_resolution_sources.json. Historical transport cause is unknown, not diagnosed as provider-wide absence.

**next_action**

Bind the2025-48 spatial amendment and complete schedule; a2021 GIS reference is not current-version verification.

**fallback**

Official Busan alternate archive or Eum same amendment lookup; retain currentness unresolved.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json",
  "official_resolution_sources.json"
]
```

**occurrences**

```json
[
  {
    "source_row": 691,
    "url": "https://www.busan.go.kr/news/gosiboard/view?dataNo=107464",
    "endpoint": "https://www.busan.go.kr/news/gosiboard/view?dataNo=107464",
    "method": "GET",
    "requested_at": "2026-11-06T10:25:05.770532+00:00",
    "outcome": "transport_error",
    "error_type": "ConnectionError",
    "retrieved_at": "2026-11-06T10:25:05.840189+00:00"
  }
]
```

## R8C-12 — NOT_TESTED — Authentication/quota/commercial rights are separate unmeasured gates

**service**

R8-C measurement

**endpoint**

Not applicable / unavailable as explained in this entry.

**operation**

Evidence audit

**timestamp**

2026-11-06T10:25:09.376981+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 0,
  "details": "Existing service keys reused by name. Serial 11 successful/empty national calls and 9 sample calls plus bounded official documents. Synthetic negative tests distinguish auth/quota/HTTP/empty; these are not live failures."
}
```

**confirmed_cause**

Mapped spatial calls succeeded; no live credential rejection, permission rejection or quota exhaustion was observed. Portal documentation traffic is not measured account entitlement; urban commercial rights remain unverified.

**hypotheses**

```json
[]
```

**fixes_and_retests**

Existing service keys reused by name. Serial 11 successful/empty national calls and 9 sample calls plus bounded official documents. Synthetic negative tests distinguish auth/quota/HTTP/empty; these are not live failures.

**next_action**

I2 obtains written/display/caching/redistribution terms and actual approved account quota before product operation.

**fallback**

Retain conservative budget and stop on 401/403/429/provider quota. No paid quota purchase or commercial activation.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None needed for research. Product activation requires the account owner to provide approved per-service quota/domain and caching/display/commercial terms to I2; do not paste keys into Notion or PR."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[]
```

## R8C-13 — NOT_TESTED — Unknown jurisdiction-code lineage and parcel transitions

**service**

R8-C measurement

**endpoint**

Not applicable / unavailable as explained in this entry.

**operation**

Evidence audit

**timestamp**

2026-11-06T10:25:09.376981+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 0,
  "details": "Raw source codes retained; no remapping or inferred nationwide province coverage. Existing R8-A movement register/closed-register warnings reused."
}
```

**confirmed_cause**

Some source src_signgu_code values start with 12 rather than current catalog province prefixes; full official code-vintage crosswalk is absent. Only current-feed sample PNUs were queried.

**hypotheses**

```json
[
  "Legacy jurisdiction coding may explain apparent missing provinces, but must not be assumed. Parcel split/merge linkage remains unmeasured."
]
```

**fixes_and_retests**

Raw source codes retained; no remapping or inferred nationwide province coverage. Existing R8-A movement register/closed-register warnings reused.

**next_action**

B1/X1 preserve source code and date; do not change 8/9 closed-register flags or construct current PNU membership.

**fallback**

Obtain dated official code and parcel-lineage crosswalks before temporal joins.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[]
```

## R8C-14 — RESOLVED — Format discovery recovered five official originals via alternate route

**service**

R8-C measurement

**endpoint**

https://www.eum.go.kr/web/ac/DownloadBig.jsp

**operation**

Evidence audit

**timestamp**

2026-11-06T11:59:12.470797+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 5,
  "details": "Five actual alternative GETs all HTTP200, magic verified: 3 PDFs and 2 JPGs. MIME is generic application/download; actual bytes/structure determine the format. Hashes and original failed POSTs are retained."
}
```

**confirmed_cause**

The five exact official PDF/JPG attachments are available via the R7-observed EUC-KR DownloadBig GET route, although the FileDownload POST route returned HTTP500.

**hypotheses**

```json
[
  "Underlying POST-handler/storage/session cause remains unverified; download success does not settle legal effect or a conflicting filename version."
]
```

**fixes_and_retests**

Five actual alternative GETs all HTTP200, magic verified: 3 PDFs and 2 JPGs. MIME is generic application/download; actual bytes/structure determine the format. Hashes and original failed POSTs are retained.

**next_action**

No new production format adapter. Native GeoJSON remains the reusable reference path; complete official versions/schedules still missing.

**fallback**

Prefer independently notice-bound authoritative native vectors; inspect original image/PDF only as reference where CRS and independent controls are absent.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[
  {
    "id": "alternate-1443-2848fdd0b3",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%B0%ED%BD%C3%B9%AE%28%BC%DB%B5%B5%BF%B5%B3%B2_%B0%FC%B8%AE%C3%B3%BA%D0%BA%AF%B0%E6%29.pdf&filepath=%2F20250908%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T11:59:12.470797+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 1443,
    "declared_filename": "고시문(송도영남_관리처분변경).pdf",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 70002,
    "sha256": "115ff27470e94d74f29fc5a484fdde2b1039cd9af306938d21352492d6929725",
    "saved_path": "alternate-1443-2848fdd0b3.bin",
    "retrieved_at": "2026-11-06T11:59:12.667521+00:00"
  },
  {
    "id": "alternate-691-6f23605fc8",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BA%CE%BB%EA%B1%A4%BF%AA%BD%C3%B0%ED%BD%C3_%C1%A62021-457%C8%A3_2021-11-17_%B0%ED%BD%C3%B9%AE.pdf&filepath=%2F2021120%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T11:59:13.670657+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 691,
    "declared_filename": "부산광역시고시_제2021-457호_2021-11-17_고시문.pdf",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 5128112,
    "sha256": "6d2bc4751f24c6b33ce7384192915e3c159cf3cc8c5fc674aca6a8d4a11821e3",
    "saved_path": "alternate-691-6f23605fc8.bin",
    "retrieved_at": "2026-11-06T11:59:17.799874+00:00"
  },
  {
    "id": "alternate-691-9dc925b828",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BA%CE%BB%EA%B1%A4%BF%AA%BD%C3%B0%ED%BD%C3_%C1%A62021-457%C8%A3_2021-11-17_%B1%AB%C1%A47+%C0%E7%B0%B3%C0%DF+%C1%A4%BA%F1%B0%E8%C8%B9_%B0%E1%C1%A4_%C1%A4%BA%F1%B1%B8%BF%AA+%B9%D7+%BF%EB%B5%B5%C1%F6%BF%AA+%B0%E1%C1%A4%B5%B5.jpg&filepath=%2F2021120%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T11:59:18.802264+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 691,
    "declared_filename": "부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_정비구역 및 용도지역 결정도.jpg",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 412856,
    "sha256": "427e8ae4fb212567f64d35f0729fba4ccd4b482ce36b7685272d54fc5d2a0d7c",
    "saved_path": "alternate-691-9dc925b828.bin",
    "retrieved_at": "2026-11-06T11:59:19.240104+00:00"
  },
  {
    "id": "alternate-1317-87148d3151",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BC%AD%BF%EF%C6%AF%BA%B0%BD%C3_%C1%A62025-385%C8%A3_%B0%ED%BD%C3.pdf&filepath=%2F20250916%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T11:59:20.244074+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 1317,
    "declared_filename": "서울특별시_제2025-385호_고시.pdf",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 1068750,
    "sha256": "abb71406be5a304b1361b08b5eb18fec6fe771f2eed1f4615ce187f08ddade28",
    "saved_path": "alternate-1317-87148d3151.bin",
    "retrieved_at": "2026-11-06T11:59:21.173283+00:00"
  },
  {
    "id": "alternate-1317-d58cc78df6",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BC%AD%BF%EF%C6%AF%BA%B0%BD%C3_2025-395_01_%C1%A4%BA%F1%B1%B8%BF%AA+%B0%E1%C1%A4%B5%B5.jpg&filepath=%2F20250916%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T11:59:22.176462+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 1317,
    "declared_filename": "서울특별시_2025-395_01_정비구역 결정도.jpg",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 345045,
    "sha256": "ea8599e1a182d696804923243883338c745ccc3da5a54a3d06f887c8f3ef5dee",
    "saved_path": "alternate-1317-d58cc78df6.bin",
    "retrieved_at": "2026-11-06T11:59:22.606250+00:00"
  }
]
```

## R8C-15 — BLOCKED — PDF path availability does not supply georeferenced boundary geometry

**service**

R8-C measurement

**endpoint**

Not applicable / unavailable as explained in this entry.

**operation**

Evidence audit

**timestamp**

2026-11-06T10:25:09.376981+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

Not applicable / unavailable as explained in this entry.

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 0,
  "details": "22 real sources inspected; actual PDF pages and JPG/raster originals reviewed. Independent control/checkpoint count=0/0; positional RMSE/max error and parcel-alignment accuracy remain null, not zero. No geometry traced or repaired."
}
```

**confirmed_cause**

Inspected PDF vector paths include glyph outlines/table frames; raster maps/JPGs have no independently verified georeferencing. G1 SHP control lacks notice/drawing IDs. Default GML is non-target planning geometry in EPSG900913, not capabilities or redevelopment proof; an explicit target GML probe is separately recorded.

**hypotheses**

```json
[
  "Georeferencing and parcel alignment may be feasible with independent same-version control and check points, which are unavailable."
]
```

**fixes_and_retests**

22 real sources inspected; actual PDF pages and JPG/raster originals reviewed. Independent control/checkpoint count=0/0; positional RMSE/max error and parcel-alignment accuracy remain null, not zero. No geometry traced or repaired.

**next_action**

B1/X1: obtain native same-version vectors or independently surveyed GCPs/checkpoints and full parcel schedule; I1/I2 retain rights and activation gates.

**fallback**

Source-format/jurisdiction matrix and vector-first strategy; any later derived boundary remains reference until independently verified.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[]
```

## R8C-16 — FAILED — Two discovery routes returned 404; not a source-absence finding

**service**

R8-C measurement

**endpoint**

https://www.eum.go.kr/web/op/sv/svList.jsp

**operation**

Evidence audit

**timestamp**

2026-11-06T11:59:10.223323+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

404

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 2,
  "details": "Official Eum svItemDet SHP metadata and existing Incheon listing succeed; national native vectors already acquired. The SHP directory inspected is land-use zoning, so it is not substituted as a redevelopment boundary."
}
```

**confirmed_cause**

The requested Eum directory and Incheon map URLs returned HTTP404. These routes, not all jurisdiction sources, failed.

**hypotheses**

```json
[
  "Unsupported or changed URL is possible; not independently diagnosed."
]
```

**fixes_and_retests**

Official Eum svItemDet SHP metadata and existing Incheon listing succeed; national native vectors already acquired. The SHP directory inspected is land-use zoning, so it is not substituted as a redevelopment boundary.

**next_action**

No user action required. Confirm absence only after authoritative scope-specific evidence, never from unsuccessful search or guessed URL.

**fallback**

Use actual observed official links and existing native vector source; leave WMS/GPKG/other regional SHP access untested.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "../r8-c-coverage/reports/failure_matrix.json",
  "../r8-c-coverage/reports/request_manifest.json",
  "../r8-c-coverage/reports/official_source_manifest.json"
]
```

**occurrences**

```json
[
  {
    "id": "eum_directory",
    "endpoint": "https://www.eum.go.kr/web/op/sv/svList.jsp",
    "params": null,
    "requested_at": "2026-11-06T11:59:10.223323+00:00",
    "method": "GET",
    "source_family": "official_format_directory",
    "jurisdiction": "national",
    "http_status": 404,
    "content_type": "text/html; charset=euc-kr",
    "bytes": 1932,
    "sha256": "ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f",
    "saved_path": "eum_directory.bin",
    "retrieved_at": "2026-11-06T11:59:10.351243+00:00"
  },
  {
    "id": "incheon_map",
    "endpoint": "https://renewal.incheon.go.kr/ires/html/pop/pop_map.do",
    "params": null,
    "requested_at": "2026-11-06T11:59:11.362451+00:00",
    "method": "GET",
    "source_family": "official_format_directory",
    "jurisdiction": "인천광역시",
    "http_status": 404,
    "content_type": "text/html;charset=UTF-8",
    "bytes": 1660,
    "sha256": "40a7e9ca1f7ca72db38aab186123d11b6bcb6f0662dc3a27a70a1f1d8b27b14a",
    "saved_path": "incheon_map.bin",
    "retrieved_at": "2026-11-06T11:59:11.466834+00:00"
  }
]
```

## R8E-01 — BLOCKED — 구월3동주거환경개선사업 — official boundary/full PNU evidence gap

**service**

R8-C measurement

**endpoint**

https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=621275

**operation**

Current official boundary + complete same-version PNU evidence validation; other resolved claims are independent.

**timestamp**

2026-11-06T12:37:25.793814+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 12,
  "details": [
    "Notice2025-309 linked to municipal original/gazette; printed date2025-10-27 overrides Eum index as date provenance, not legal effect.",
    "Municipal and Eum original normalized text equal across all10 pages, though raw PDF bytes differ.",
    "37 residential parcel addresses retrieved37/37; valid geometries37/37 and positive reference intersections37/37."
  ]
}
```

**confirmed_cause**

Original pages8/9 list residential blocks56/57 only:7155.9m2; whole zone13998.5m2 leaves6842.6m2 outside the partial list.; Reference theme14030.525358m2 differs by+32.025358m2; no independent legal accuracy/tolerance inferred.; Original page10 explicitly omits related drawings and names municipal document inspection locations.

**hypotheses**

```json
[
  "No confirmed jurisdiction-wide absence; unacquired official full plan/parcel transitions and legal effective date remain unknown."
]
```

**fixes_and_retests**

```json
[
  "Notice2025-309 linked to municipal original/gazette; printed date2025-10-27 overrides Eum index as date provenance, not legal effect.",
  "Municipal and Eum original normalized text equal across all10 pages, though raw PDF bytes differ.",
  "37 residential parcel addresses retrieved37/37; valid geometries37/37 and positive reference intersections37/37."
]
```

**next_action**

Obtain notice2025-309 full official plan, same-version native boundary/CRS and nonpersonal complete road/park/residential incorporation schedule, including partial lots; rerun existing R8-A set/geometry validators.

**fallback**

Preserve source-scoped identity, dated reference geometry and explicit nulls; no product activation.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "official_case_resolution.json#1481",
  "official_notice_lineage.csv",
  "official_resolution_sources.json"
]
```

**occurrences**

```json
[
  {
    "source_row": 1481,
    "url": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=621275",
    "endpoint": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=621275",
    "method": "GET",
    "requested_at": "2026-11-06T12:37:25.793814+00:00",
    "http_status": 200,
    "bytes": 25251,
    "sha256": "7277771986311b8fa2d516a20b37838cd952d496922abd8570c40703f6786494",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "90e4a4586667543c45f7.html",
    "attachment_locators": [
      "document.frm.target = \"fileDownFrame\";",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20251030/webcommon/mapboard/WcBdMapForm.jsp/고시문(구월3동 주거환경개선사업 정비계획 결정 및 정비구역 지정).pdf')\"",
      "div id=\"fileDownFrame\" style=\"width:0px;height:0px;\"",
      "고시문(구월3동 주거환경개선사업 정비계획 결정 및 정비구역 지정).pdf (213&nbsp;KByte)"
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:37:26.047638+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S001"
  },
  {
    "source_row": 1481,
    "url": "https://www.incheon.go.kr/IC010307/view?sno=62748&gosigbn=N",
    "endpoint": "https://www.incheon.go.kr/IC010307/view?sno=62748&gosigbn=N",
    "method": "GET",
    "requested_at": "2026-11-06T12:37:27.050865+00:00",
    "http_status": 200,
    "bytes": 202170,
    "sha256": "d69a12dcb67975f9aff84ac8a669bbff47ad79c61dc10ee4a34cb5880355324e",
    "content_type": "text/html;charset=UTF-8",
    "private_path": "568c01812a30836d4bf7.html",
    "attachment_locators": [
      "怨����臾�(援ъ��3��� 二쇨굅���寃쎄�������ъ�� ���鍮�怨���� 寃곗�� 諛� ���鍮�援ъ�� 吏����).pdf"
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:37:27.508057+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S002"
  },
  {
    "source_row": 1481,
    "url": "https://www.incheon.go.kr/IC010303/3041753",
    "endpoint": "https://www.incheon.go.kr/IC010303/3041753",
    "method": "GET",
    "requested_at": "2026-11-06T12:37:28.510966+00:00",
    "http_status": 200,
    "bytes": 207554,
    "sha256": "c39c88302f202255848342b2359c81214e5559f8c73fdecde1b650e43ea10b90",
    "content_type": "text/html;charset=UTF-8",
    "private_path": "c8056bd3e3af9cf87954.html",
    "attachment_locators": [
      "��몄��愿�������蹂� ���2387���(2025.10.27.).pdf"
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:37:29.073440+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S003"
  },
  {
    "source_row": 1481,
    "url": "https://www.incheon.go.kr/comm/getFile?srvcId=IR_004&upperNo=10062748&fileTy=file&fileNo=2",
    "endpoint": "https://www.incheon.go.kr/comm/getFile?srvcId=IR_004&upperNo=10062748&fileTy=file&fileNo=2",
    "method": "GET",
    "requested_at": "2026-11-06T12:40:45.217299+00:00",
    "http_status": 200,
    "bytes": 218167,
    "sha256": "7fb68e1b970f9b0c6aab5cda8a7680f480a6480d9716ce266f0a55a847c3ef2c",
    "content_type": "application/octet-stream",
    "private_path": "4a922c2057b806f4f37e.html",
    "attachment_locators": [],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:40:45.720294+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S011"
  },
  {
    "source_row": 1481,
    "url": "https://www.incheon.go.kr/comm/getFile?srvcId=BBSTY1&upperNo=3041753&fileTy=ATTACH&fileNo=1",
    "endpoint": "https://www.incheon.go.kr/comm/getFile?srvcId=BBSTY1&upperNo=3041753&fileTy=ATTACH&fileNo=1",
    "method": "GET",
    "requested_at": "2026-11-06T12:40:46.723123+00:00",
    "http_status": 200,
    "bytes": 1653285,
    "sha256": "bf3259aea93e8b4fea4eb4304c8b0fca55f99637cb8e38e4d2c8df5bed2e64ef",
    "content_type": "application/octet-stream",
    "private_path": "c0af003563ac72be4d42.html",
    "attachment_locators": [],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:40:51.311550+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S012"
  },
  {
    "id": "alternate-1481-b0aaafc7f2",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%B0%ED%BD%C3%B9%AE%28%B1%B8%BF%F93%B5%BF+%C1%D6%B0%C5%C8%AF%B0%E6%B0%B3%BC%B1%BB%E7%BE%F7+%C1%A4%BA%F1%B0%E8%C8%B9+%B0%E1%C1%A4+%B9%D7+%C1%A4%BA%F1%B1%B8%BF%AA+%C1%F6%C1%A4%29.pdf&filepath=%2F20251030%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T12:39:14.194747+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 1481,
    "declared_filename": "고시문(구월3동 주거환경개선사업 정비계획 결정 및 정비구역 지정).pdf",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 218168,
    "sha256": "9b01459f8f7d5aeb64e0951ac88118829bc17c04e928d4d83a5cbfd743d13706",
    "saved_path": "alternate-1481-b0aaafc7f2.bin",
    "retrieved_at": "2026-11-06T12:39:14.599962+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_alternative_original",
    "event_id": "R8E-S022"
  },
  {
    "source": "wfs",
    "endpoint": "https://api.vworld.kr/req/wfs",
    "params": {
      "service": "WFS",
      "request": "GetFeature",
      "version": "1.1.0",
      "typeName": "lp_pa_cbnd_bubun",
      "outputFormat": "application/json",
      "srsName": "EPSG:4326",
      "maxFeatures": "100",
      "filter": "<Filter><Or><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-1</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-2</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-3</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-4</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-5</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-6</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-7</Literal></PropertyIsEqualTo></Or></Filter>",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api",
    "kind": "features",
    "requested_at": "2026-11-06T12:44:39.605231+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "24bac2bde26633c740d4045986b8baee4b53b5fb7340a26dad34df3e6632a927",
    "response_bytes": 5665,
    "saved_sha256": "24bac2bde26633c740d4045986b8baee4b53b5fb7340a26dad34df3e6632a927",
    "saved_path": "partial-0.json",
    "outcome": "success",
    "service_code": null,
    "record_count": 8,
    "total_count": 8,
    "retrieved_at": "2026-11-06T12:45:07.179796+00:00",
    "chunk_index": 0,
    "expected_addresses": [
      "인천광역시 남동구 구월동 1349",
      "인천광역시 남동구 구월동 1349-1",
      "인천광역시 남동구 구월동 1349-2",
      "인천광역시 남동구 구월동 1349-3",
      "인천광역시 남동구 구월동 1349-4",
      "인천광역시 남동구 구월동 1349-5",
      "인천광역시 남동구 구월동 1349-6",
      "인천광역시 남동구 구월동 1349-7"
    ],
    "source_row": 1481,
    "acquisition_scope": "new",
    "source_kind": "partial_parcel_WFS",
    "event_id": "R8E-S028"
  },
  {
    "source": "wfs",
    "endpoint": "https://api.vworld.kr/req/wfs",
    "params": {
      "service": "WFS",
      "request": "GetFeature",
      "version": "1.1.0",
      "typeName": "lp_pa_cbnd_bubun",
      "outputFormat": "application/json",
      "srsName": "EPSG:4326",
      "maxFeatures": "100",
      "filter": "<Filter><Or><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-8</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-9</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-10</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-11</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-12</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-13</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-14</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-15</Literal></PropertyIsEqualTo></Or></Filter>",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api",
    "kind": "features",
    "requested_at": "2026-11-06T12:45:08.182814+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "2c75fc2f8acbb89d777d406c86b25ddbf6118afbd0093cf53ce96ead6e068fbb",
    "response_bytes": 5757,
    "saved_sha256": "2c75fc2f8acbb89d777d406c86b25ddbf6118afbd0093cf53ce96ead6e068fbb",
    "saved_path": "partial-8.json",
    "outcome": "success",
    "service_code": null,
    "record_count": 8,
    "total_count": 8,
    "retrieved_at": "2026-11-06T12:45:35.253836+00:00",
    "chunk_index": 8,
    "expected_addresses": [
      "인천광역시 남동구 구월동 1349-8",
      "인천광역시 남동구 구월동 1349-9",
      "인천광역시 남동구 구월동 1349-10",
      "인천광역시 남동구 구월동 1349-11",
      "인천광역시 남동구 구월동 1349-12",
      "인천광역시 남동구 구월동 1349-13",
      "인천광역시 남동구 구월동 1349-14",
      "인천광역시 남동구 구월동 1349-15"
    ],
    "source_row": 1481,
    "acquisition_scope": "new",
    "source_kind": "partial_parcel_WFS",
    "event_id": "R8E-S029"
  },
  {
    "source": "wfs",
    "endpoint": "https://api.vworld.kr/req/wfs",
    "params": {
      "service": "WFS",
      "request": "GetFeature",
      "version": "1.1.0",
      "typeName": "lp_pa_cbnd_bubun",
      "outputFormat": "application/json",
      "srsName": "EPSG:4326",
      "maxFeatures": "100",
      "filter": "<Filter><Or><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1349-16</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-1</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-2</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-3</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-4</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-5</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-6</Literal></PropertyIsEqualTo></Or></Filter>",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api",
    "kind": "features",
    "requested_at": "2026-11-06T12:45:36.257282+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "0069a55bcc087e7b62e411b86e8c68fc07002224f6115f052d2ed1e065bbd80a",
    "response_bytes": 5584,
    "saved_sha256": "0069a55bcc087e7b62e411b86e8c68fc07002224f6115f052d2ed1e065bbd80a",
    "saved_path": "partial-16.json",
    "outcome": "success",
    "service_code": null,
    "record_count": 8,
    "total_count": 8,
    "retrieved_at": "2026-11-06T12:46:03.197475+00:00",
    "chunk_index": 16,
    "expected_addresses": [
      "인천광역시 남동구 구월동 1349-16",
      "인천광역시 남동구 구월동 1351",
      "인천광역시 남동구 구월동 1351-1",
      "인천광역시 남동구 구월동 1351-2",
      "인천광역시 남동구 구월동 1351-3",
      "인천광역시 남동구 구월동 1351-4",
      "인천광역시 남동구 구월동 1351-5",
      "인천광역시 남동구 구월동 1351-6"
    ],
    "source_row": 1481,
    "acquisition_scope": "new",
    "source_kind": "partial_parcel_WFS",
    "event_id": "R8E-S030"
  },
  {
    "source": "wfs",
    "endpoint": "https://api.vworld.kr/req/wfs",
    "params": {
      "service": "WFS",
      "request": "GetFeature",
      "version": "1.1.0",
      "typeName": "lp_pa_cbnd_bubun",
      "outputFormat": "application/json",
      "srsName": "EPSG:4326",
      "maxFeatures": "100",
      "filter": "<Filter><Or><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-7</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-8</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-9</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-10</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-11</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-12</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-13</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-14</Literal></PropertyIsEqualTo></Or></Filter>",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api",
    "kind": "features",
    "requested_at": "2026-11-06T12:46:04.200587+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "cbd363d2e83dbb65ed1b1c8a78309c9ffa0151a6d8d590d6661b8756098727cb",
    "response_bytes": 5700,
    "saved_sha256": "cbd363d2e83dbb65ed1b1c8a78309c9ffa0151a6d8d590d6661b8756098727cb",
    "saved_path": "partial-24.json",
    "outcome": "success",
    "service_code": null,
    "record_count": 8,
    "total_count": 8,
    "retrieved_at": "2026-11-06T12:46:31.315470+00:00",
    "chunk_index": 24,
    "expected_addresses": [
      "인천광역시 남동구 구월동 1351-7",
      "인천광역시 남동구 구월동 1351-8",
      "인천광역시 남동구 구월동 1351-9",
      "인천광역시 남동구 구월동 1351-10",
      "인천광역시 남동구 구월동 1351-11",
      "인천광역시 남동구 구월동 1351-12",
      "인천광역시 남동구 구월동 1351-13",
      "인천광역시 남동구 구월동 1351-14"
    ],
    "source_row": 1481,
    "acquisition_scope": "new",
    "source_kind": "partial_parcel_WFS",
    "event_id": "R8E-S031"
  },
  {
    "source": "wfs",
    "endpoint": "https://api.vworld.kr/req/wfs",
    "params": {
      "service": "WFS",
      "request": "GetFeature",
      "version": "1.1.0",
      "typeName": "lp_pa_cbnd_bubun",
      "outputFormat": "application/json",
      "srsName": "EPSG:4326",
      "maxFeatures": "100",
      "filter": "<Filter><Or><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-15</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-16</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-17</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-18</Literal></PropertyIsEqualTo><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>인천광역시 남동구 구월동 1351-19</Literal></PropertyIsEqualTo></Or></Filter>",
      "domain": "http://localhost",
      "key": "[REDACTED]"
    },
    "env_variable": "v_world_api",
    "kind": "features",
    "requested_at": "2026-11-06T12:46:32.318764+00:00",
    "retry": 0,
    "http_status": 200,
    "content_type": "application/json;charset=UTF-8",
    "response_sha256": "a241a8d65955f419f0731b1a05cb5cbe23750cf0ab9635ee15f1b9e99f039787",
    "response_bytes": 3544,
    "saved_sha256": "a241a8d65955f419f0731b1a05cb5cbe23750cf0ab9635ee15f1b9e99f039787",
    "saved_path": "partial-32.json",
    "outcome": "success",
    "service_code": null,
    "record_count": 5,
    "total_count": 5,
    "retrieved_at": "2026-11-06T12:46:56.597250+00:00",
    "chunk_index": 32,
    "expected_addresses": [
      "인천광역시 남동구 구월동 1351-15",
      "인천광역시 남동구 구월동 1351-16",
      "인천광역시 남동구 구월동 1351-17",
      "인천광역시 남동구 구월동 1351-18",
      "인천광역시 남동구 구월동 1351-19"
    ],
    "source_row": 1481,
    "acquisition_scope": "new",
    "source_kind": "partial_parcel_WFS",
    "event_id": "R8E-S032"
  },
  {
    "source_row": 1481,
    "url": "https://renewal.incheon.go.kr/ires/program/0000-0011-0025/program/business/search.do?page=3",
    "endpoint": "https://renewal.incheon.go.kr/ires/program/0000-0011-0025/program/business/search.do?page=3",
    "method": "GET",
    "requested_at": "2026-11-06T10:24:59.410275+00:00",
    "http_status": 200,
    "bytes": 47916,
    "sha256": "f7e27fde562d947f233c5006bb832c381328e44910ca3ad73df52c3ca2e3bbfc",
    "content_type": "text/html;charset=UTF-8",
    "private_path": "b94e304b61364e30da6f.html",
    "attachment_locators": [
      "window.open(\"/cmm/fms/FileDown.do?atchFileId=\"+atchFileId+\"&fileSn=\"+fileSn);"
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T10:24:59.668133+00:00",
    "acquisition_scope": "inherited",
    "source_kind": "R8C_official_page",
    "event_id": "R8E-S033"
  }
]
```

## R8E-02 — BLOCKED — 원대2 — official boundary/full PNU evidence gap

**service**

R8-C measurement

**endpoint**

https://clik.nanet.go.kr/minutes/viewer.do?DOCID=CLIKC1180703927188818&collection=minutes

**operation**

Current official boundary + complete same-version PNU evidence validation; other resolved claims are independent.

**timestamp**

2026-11-06T12:37:31.311125+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 2,
  "details": [
    "False join to Wondae2-ga redevelopment rejected by independent official1993 council evidence for Wondae2 improvement district, different legal dong/location.",
    "Catalog separately contains redevelopment Wondae-dong2ga row396; no alias repair or type relabeling of frozen row447."
  ]
}
```

**confirmed_cause**

Official council18th temporary session plenary3,1993-03-26, Wondae2 improvement proposal around Wondae3ga1300,119224m2.; Eum2023-215 concerns Wondae2ga98 redevelopment; no named Wondae object in the existing thematic inventory.; No parcel/PNU was constructed or queried from an unresolved identity; no API outage is inferred.

**hypotheses**

```json
[
  "No confirmed jurisdiction-wide absence; unacquired official full plan/parcel transitions and legal effective date remain unknown."
]
```

**fixes_and_retests**

```json
[
  "False join to Wondae2-ga redevelopment rejected by independent official1993 council evidence for Wondae2 improvement district, different legal dong/location.",
  "Catalog separately contains redevelopment Wondae-dong2ga row396; no alias repair or type relabeling of frozen row447."
]
```

**next_action**

Trace the final designation notice following the1993 council motion through Daegu/Seo-gu historical records, then establish a source-scoped current identity and same-version plan/schedule before any parcel query.

**fallback**

Preserve source-scoped identity, dated reference geometry and explicit nulls; no product activation.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "official_case_resolution.json#447",
  "official_notice_lineage.csv",
  "official_resolution_sources.json"
]
```

**occurrences**

```json
[
  {
    "source_row": 447,
    "url": "https://clik.nanet.go.kr/minutes/viewer.do?DOCID=CLIKC1180703927188818&collection=minutes",
    "endpoint": "https://clik.nanet.go.kr/minutes/viewer.do?DOCID=CLIKC1180703927188818&collection=minutes",
    "method": "GET",
    "requested_at": "2026-11-06T12:37:31.311125+00:00",
    "http_status": 200,
    "bytes": 173097,
    "sha256": "87a94a8dedab08684eb172aa725a55f93e87acc376c20f8fdae9610a40765e6e",
    "content_type": "text/html; charset=UTF-8",
    "private_path": "d40e3442bcb69b5a37b9.html",
    "attachment_locators": [],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:37:31.997722+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S005"
  },
  {
    "source_row": 447,
    "url": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=584672",
    "endpoint": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=584672",
    "method": "GET",
    "requested_at": "2026-11-06T10:25:00.670199+00:00",
    "http_status": 200,
    "bytes": 25337,
    "sha256": "da1f272e27fc7952f133f839e70cd1e829e2bb3f5dc8e9b0c43a97b5697e6c95",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "2ba43abc1e1696d63a58.html",
    "attachment_locators": [
      "document.frm.target = \"fileDownFrame\";",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/2024/03/14/580000/584672/★고시문(원대2가 재개발)_지정.hwp')\"",
      "div id=\"fileDownFrame\" style=\"width:0px;height:0px;\""
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T10:25:00.998200+00:00",
    "acquisition_scope": "inherited",
    "source_kind": "R8C_official_page",
    "event_id": "R8E-S034"
  }
]
```

## R8E-03 — BLOCKED — 송도영남아파트 — official boundary/full PNU evidence gap

**service**

R8-C measurement

**endpoint**

https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=517450

**operation**

Current official boundary + complete same-version PNU evidence validation; other resolved claims are independent.

**timestamp**

2026-11-06T12:38:29.072417+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 9,
  "details": [
    "Registry source ID and official detail root route independently located; failed /ires/html prefix corrected using observed JavaScript root path.",
    "2021-89 original and PNG acquired;2021-109 original independently follows it and changes26979.1→26984.1m2. Municipal registry confirms26984.1m2."
  ]
}
```

**confirmed_cause**

Existing native object links2021-89/2021-09-28, not acquired later2021-109; reference area27134.571981m2 is not the published latest-observed26984.1m2.; 2025-26 inherited one-page PDF is management-plan amendment, not a substitute boundary notice.; Both acquired spatial notices omit related drawings/plan records beyond the published packet; no complete schedule or parcel transition chain verified.

**hypotheses**

```json
[
  "No confirmed jurisdiction-wide absence; unacquired official full plan/parcel transitions and legal effective date remain unknown."
]
```

**fixes_and_retests**

```json
[
  "Registry source ID and official detail root route independently located; failed /ires/html prefix corrected using observed JavaScript root path.",
  "2021-89 original and PNG acquired;2021-109 original independently follows it and changes26979.1→26984.1m2. Municipal registry confirms26984.1m2."
]
```

**next_action**

Obtain2021-109 or later applicable native boundary and full incorporation schedule from Yeonsu plan records; confirm later spatial amendments separately from management-plan approvals.

**fallback**

Preserve source-scoped identity, dated reference geometry and explicit nulls; no product activation.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "official_case_resolution.json#1443",
  "official_notice_lineage.csv",
  "official_resolution_sources.json"
]
```

**occurrences**

```json
[
  {
    "source_row": 1443,
    "url": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=517450",
    "endpoint": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=517450",
    "method": "GET",
    "requested_at": "2026-11-06T12:38:29.072417+00:00",
    "http_status": 200,
    "bytes": 25764,
    "sha256": "312f69411fa4cc2bb95ea080c243c5c95a9548667ec234b117a6ea3266b88255",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "c04c6d8572fd9e8b4733.html",
    "attachment_locators": [
      "document.frm.target = \"fileDownFrame\";",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/2021112/webcommon/mapboard/WcBdMapForm.jsp/연수구 고시 제2021-89호.pdf')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/2021112/webcommon/mapboard/WcBdMapForm.jsp/인천광역시_연수구_제2021-89호_지형도면고시도(변경).PNG')\"",
      "div id=\"fileDownFrame\" style=\"width:0px;height:0px;\"",
      "연수구 고시 제2021-89호.pdf (233&nbsp;KByte)"
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:38:29.293918+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S006"
  },
  {
    "source_row": 1443,
    "url": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=518895",
    "endpoint": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=518895",
    "method": "GET",
    "requested_at": "2026-11-06T12:38:30.297112+00:00",
    "http_status": 200,
    "bytes": 24909,
    "sha256": "777bae39d67c7926f683b6befd6140b51dc3447d4684cb6d2f5d3d733aaaa974",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "eed6b971c14ca220ab32.html",
    "attachment_locators": [
      "document.frm.target = \"fileDownFrame\";",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/2022011/webcommon/mapboard/WcBdMapForm.jsp/연수구 고시 제2021-109호.pdf')\"",
      "div id=\"fileDownFrame\" style=\"width:0px;height:0px;\"",
      "연수구 고시 제2021-109호.pdf (211&nbsp;KByte)"
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:38:30.527933+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S007"
  },
  {
    "source_row": 1443,
    "url": "https://renewal.incheon.go.kr/ires/program/0000-0011-0025/program/business/search.do?searchCondition=1&searchKeyword=%EC%86%A1%EB%8F%84%EC%98%81%EB%82%A8",
    "endpoint": "https://renewal.incheon.go.kr/ires/program/0000-0011-0025/program/business/search.do?searchCondition=1&searchKeyword=%EC%86%A1%EB%8F%84%EC%98%81%EB%82%A8",
    "method": "GET",
    "requested_at": "2026-11-06T12:43:08.783044+00:00",
    "http_status": 200,
    "bytes": 42244,
    "sha256": "a733a8d01491085da79f9f35a8b14b65a7b5d41d720329345e111394eafe33d3",
    "content_type": "text/html;charset=UTF-8",
    "private_path": "a2149a5d079ac434b25d.html",
    "attachment_locators": [
      "window.open(\"/cmm/fms/FileDown.do?atchFileId=\"+atchFileId+\"&fileSn=\"+fileSn);"
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:43:09.017304+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S013"
  },
  {
    "source_row": 1443,
    "url": "https://renewal.incheon.go.kr/html/pop/pop_overview.do?busi_ara_id=BARA_0000000000083",
    "endpoint": "https://renewal.incheon.go.kr/html/pop/pop_overview.do?busi_ara_id=BARA_0000000000083",
    "method": "GET",
    "requested_at": "2026-11-06T12:47:23.310262+00:00",
    "http_status": 200,
    "bytes": 15657,
    "sha256": "83753519b7440cea843c6d226b3addecf6bf3497fb700d73ee2992cf7b6a61de",
    "content_type": "text/html;charset=UTF-8",
    "private_path": "b8e0ddd9430dc7ebd482.html",
    "attachment_locators": [
      "img src=\"../renewal_img/popup/example.jpg\" alt=\"이미지 준비중입니다.\""
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:47:23.472614+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S019"
  },
  {
    "id": "alternate-1443-043943c1fd",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BF%AC%BC%F6%B1%B8+%B0%ED%BD%C3+%C1%A62021-89%C8%A3.pdf&filepath=%2F2021112%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T12:39:22.254764+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 1443,
    "declared_filename": "연수구 고시 제2021-89호.pdf",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 238582,
    "sha256": "31f9b25eeb10bbf364d1a69c93aabba8a488d65a9cd360a8095401da589ffcf2",
    "saved_path": "alternate-1443-043943c1fd.bin",
    "retrieved_at": "2026-11-06T12:39:22.588958+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_alternative_original",
    "event_id": "R8E-S025"
  },
  {
    "id": "alternate-1443-90ff5c2611",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%C0%CE%C3%B5%B1%A4%BF%AA%BD%C3_%BF%AC%BC%F6%B1%B8_%C1%A62021-89%C8%A3_%C1%F6%C7%FC%B5%B5%B8%E9%B0%ED%BD%C3%B5%B5%28%BA%AF%B0%E6%29.PNG&filepath=%2F2021112%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T12:39:23.592425+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 1443,
    "declared_filename": "인천광역시_연수구_제2021-89호_지형도면고시도(변경).PNG",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 259618,
    "sha256": "408eab8605e956b616d52b458fe245f74f69f9a6000fd56c351e5b2a5d967839",
    "saved_path": "alternate-1443-90ff5c2611.bin",
    "retrieved_at": "2026-11-06T12:39:23.995227+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_alternative_original",
    "event_id": "R8E-S026"
  },
  {
    "id": "alternate-1443-c8fd694b5a",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BF%AC%BC%F6%B1%B8+%B0%ED%BD%C3+%C1%A62021-109%C8%A3.pdf&filepath=%2F2022011%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T12:39:24.999447+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 1443,
    "declared_filename": "연수구 고시 제2021-109호.pdf",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 216476,
    "sha256": "06563acb08c8fa8b0e579ba04c6577c9d63b81ad549ef7a4edf4eaf99a62a62a",
    "saved_path": "alternate-1443-c8fd694b5a.bin",
    "retrieved_at": "2026-11-06T12:39:25.305090+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_alternative_original",
    "event_id": "R8E-S027"
  },
  {
    "source_row": 1443,
    "url": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=617384",
    "endpoint": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=617384",
    "method": "GET",
    "requested_at": "2026-11-06T10:25:02.000558+00:00",
    "http_status": 200,
    "bytes": 24815,
    "sha256": "e35a665e4bfeaab3d584f8bf319a7b0f56713401cb352615705928b69da9050d",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "00ca5c7586d172c9da5d.html",
    "attachment_locators": [
      "document.frm.target = \"fileDownFrame\";",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250908/webcommon/mapboard/WcBdMapForm.jsp/고시문(송도영남_관리처분변경).pdf')\"",
      "div id=\"fileDownFrame\" style=\"width:0px;height:0px;\"",
      "고시문(송도영남_관리처분변경).pdf (68&nbsp;KByte)"
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T10:25:02.239756+00:00",
    "acquisition_scope": "inherited",
    "source_kind": "R8C_official_page",
    "event_id": "R8E-S035"
  },
  {
    "id": "alternate-1443-2848fdd0b3",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%B0%ED%BD%C3%B9%AE%28%BC%DB%B5%B5%BF%B5%B3%B2_%B0%FC%B8%AE%C3%B3%BA%D0%BA%AF%B0%E6%29.pdf&filepath=%2F20250908%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T11:59:12.470797+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 1443,
    "declared_filename": "고시문(송도영남_관리처분변경).pdf",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 70002,
    "sha256": "115ff27470e94d74f29fc5a484fdde2b1039cd9af306938d21352492d6929725",
    "saved_path": "alternate-1443-2848fdd0b3.bin",
    "retrieved_at": "2026-11-06T11:59:12.667521+00:00",
    "acquisition_scope": "inherited",
    "source_kind": "R8C_recovered_original",
    "event_id": "R8E-S040"
  }
]
```

## R8E-04 — BLOCKED — 괴정7(재개발) — official boundary/full PNU evidence gap

**service**

R8-C measurement

**endpoint**

https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=604994

**operation**

Current official boundary + complete same-version PNU evidence validation; other resolved claims are independent.

**timestamp**

2026-11-06T12:37:30.076259+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 11,
  "details": [
    "New official project ID linked to designation2021-457; amended2025-48 PDF and boundary JPG acquired.",
    "Municipal Busan attachment and Eum2025-48 PDF are byte-identical, SHA256d55a28ee2c8f0f961b53e6fac2d10d74356877ae22ba5b160360ef8d6ec3a6b2.",
    "Previously failed municipal archive route now succeeds; unknown historical transport cause remains unclaimed."
  ]
}
```

**confirmed_cause**

2025-48 original page1/2 changes zone95890→96036.4m2, a146.4m2 survey-result adjustment; page12 states related drawings/records held municipally and map is reference-only.; All23 pages triaged visually; selected pages1/2/12 reviewed at readable resolution. Block/plot tables and reference maps are not complete per-parcel incorporation schedule.; Existing GIS object still identifies2021-457 with area95871.089414m2. Later2025-333 deadline extension is retained separately, not assumed to change geometry.

**hypotheses**

```json
[
  "No confirmed jurisdiction-wide absence; unacquired official full plan/parcel transitions and legal effective date remain unknown."
]
```

**fixes_and_retests**

```json
[
  "New official project ID linked to designation2021-457; amended2025-48 PDF and boundary JPG acquired.",
  "Municipal Busan attachment and Eum2025-48 PDF are byte-identical, SHA256d55a28ee2c8f0f961b53e6fac2d10d74356877ae22ba5b160360ef8d6ec3a6b2.",
  "Previously failed municipal archive route now succeeds; unknown historical transport cause remains unclaimed."
]
```

**next_action**

Bind2025-48 native boundary or certified coordinates to municipal plan records and complete nonpersonal parcel/partial-incorporation schedule; inspect2025-333 attachment only for relevant temporal effect.

**fallback**

Preserve source-scoped identity, dated reference geometry and explicit nulls; no product activation.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "official_case_resolution.json#691",
  "official_notice_lineage.csv",
  "official_resolution_sources.json"
]
```

**occurrences**

```json
[
  {
    "source_row": 691,
    "url": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=604994",
    "endpoint": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=604994",
    "method": "GET",
    "requested_at": "2026-11-06T12:37:30.076259+00:00",
    "http_status": 200,
    "bytes": 30710,
    "sha256": "b45a965e7bf7993d456b029e9de1ff0633a4016d1858fac0f2fa52f4f58592c5",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "2a7563af786c00d2a721.html",
    "attachment_locators": [
      "document.frm.target = \"fileDownFrame\";",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_고시문.pdf')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 정비구역_가구 및 획지.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 정비구역_시설.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 정비구역_용도지역.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 정비구역_지형도면고시도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 정비구역_토지이용계획도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_가구 및 획지.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_결정도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_기타사항.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_시설.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_용도지역.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250218/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_용적률, 건폐율, 높이.jpg')\"",
      "div id=\"fileDownFrame\" style=\"width:0px;height:0px;\"",
      "부산광역시고시_제2025-48호_2025-02-12_고시문.pdf (6,449&nbsp;KByte)",
      "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 정비구역_가구 및 획지.jpg (550&nbsp;KByte)",
      "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 정비구역_시설.jpg (532&nbsp;KByte)",
      "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 정비구역_용도지역.jpg (516&nbsp;KByte)",
      "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 정비구역_지형도면고시도.jpg (555&nbsp;KByte)",
      "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 정비구역_토지이용계획도.jpg (523&nbsp;KByte)",
      "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_가구 및 획지.jpg (537&nbsp;KByte)",
      "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_결정도.jpg (502&nbsp;KByte)",
      "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_기타사항.jpg (541&nbsp;KByte)",
      "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_시설.jpg (539&nbsp;KByte)",
      "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_용도지역.jpg (516&nbsp;KByte)",
      "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 지구단위계획구역_용적률, 건폐율, 높이.jpg (551&nbsp;KByte)"
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:37:30.308562+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S004"
  },
  {
    "source_row": 691,
    "url": "https://dynamice.busan.go.kr/home/BARA_0000000030069/main.do",
    "endpoint": "https://dynamice.busan.go.kr/home/BARA_0000000030069/main.do",
    "method": "GET",
    "requested_at": "2026-11-06T12:38:31.529890+00:00",
    "http_status": 200,
    "bytes": 37199,
    "sha256": "d1023584eeb917ce24392ce26333dbf548f1da1660057753414afc8e64472fe5",
    "content_type": "text/html;charset=UTF-8",
    "private_path": "9699fb6cd3731a444316.html",
    "attachment_locators": [
      "a href=\"#n\" class=\"sec05_sditems\" data-bg=\"/home/img/main/img_no-data.jpg\"   data-title=\"議곌�����\"",
      "a href=\"#n\" class=\"sec05_sditems\" data-bg=\"/home/img/main/img_no-data.jpg\"   data-title=\"���移����\"",
      "a href=\"#n\" class=\"sec05_sditems\" data-bg=\"/home/img/main/img_no-data.jpg\"  data-title=\"諛곗�����\"",
      "img src=\"/data/banner/IMGR_202112210337274690.jpg\" height=\"45\" alt=\"������誘쇨뎅 踰���� ��명�곕�룸�깃린���\"",
      "img src=\"/data/banner/IMGR_202112210337434080.jpg\" height=\"45\" alt=\"BMC 遺���곕�����怨듭��\"",
      "img src=\"/data/banner/IMGR_202204270258108420.jpg\" height=\"45\" alt=\"LH ���援����吏�二쇳��怨듭�� ���鍮���ъ��吏����湲곌뎄\"",
      "img src=\"/est/img/layout/f-banner01.jpg\" alt=\"遺���곌�������� 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner02.jpg\" alt=\"援����援���듬�� 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner03.jpg\" alt=\"LH ���援����吏�二쇳��怨듭�� 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner04.jpg\" alt=\"LX ���援�援�������蹂닿났��� 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner05.jpg\" alt=\"HUG 二쇳��������蹂댁��怨듭�� 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner06.jpg\" alt=\"援���몄껌 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner07.jpg\" alt=\"踰����泥� 濡�怨�\""
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:38:32.191624+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S008"
  },
  {
    "source_row": 691,
    "url": "https://dynamice.busan.go.kr/home/BARA_0000000030069/view.do?no=329",
    "endpoint": "https://dynamice.busan.go.kr/home/BARA_0000000030069/view.do?no=329",
    "method": "GET",
    "requested_at": "2026-11-06T12:38:33.194194+00:00",
    "http_status": 200,
    "bytes": 49204,
    "sha256": "8b44838774c2928c496a7dad63781436d8968d2f8e35f3d4065b91f21ff944b4",
    "content_type": "text/html;charset=UTF-8",
    "private_path": "57ce189e95491efe4a5f.html",
    "attachment_locators": [
      "img src=\"/data/banner/IMGR_202112210337274690.jpg\" height=\"45\" alt=\"������誘쇨뎅 踰���� ��명�곕�룸�깃린���\"",
      "img src=\"/data/banner/IMGR_202112210337434080.jpg\" height=\"45\" alt=\"BMC 遺���곕�����怨듭��\"",
      "img src=\"/data/banner/IMGR_202204270258108420.jpg\" height=\"45\" alt=\"LH ���援����吏�二쇳��怨듭�� ���鍮���ъ��吏����湲곌뎄\"",
      "img src=\"/est/img/layout/f-banner01.jpg\" alt=\"遺���곌�������� 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner02.jpg\" alt=\"援����援���듬�� 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner03.jpg\" alt=\"LH ���援����吏�二쇳��怨듭�� 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner04.jpg\" alt=\"LX ���援�援�������蹂닿났��� 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner05.jpg\" alt=\"HUG 二쇳��������蹂댁��怨듭�� 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner06.jpg\" alt=\"援���몄껌 濡�怨�\"",
      "img src=\"/est/img/layout/f-banner07.jpg\" alt=\"踰����泥� 濡�怨�\"",
      "img src=\"/home/img/sub/ico-sheare-ct.jpg\" alt=\"移댁뭅��ㅼ�ㅽ��由� �����댁��\"",
      "img src=\"/home/img/sub/ico-sheare-fb.jpg\" alt=\"�����댁�ㅻ�� �����댁��\"",
      "img src=\"/home/img/sub/ico-sheare-tw.jpg\" alt=\"��몄����� �����댁��\"",
      "img src=\"/home/img/sub/ico-viewer-down01.jpg\" alt=\"���湲�怨� 而댄�⑦�� �����댁��\"",
      "img src=\"/home/img/sub/ico-viewer-down02.jpg\" alt=\"Adobe �����댁��\"",
      "img src=\"/home/img/sub/ico-viewer-down03.jpg\" alt=\"Microsoft ������ �����댁��\"",
      "img src=\"/home/img/sub/ico-viewer-down04.jpg\" alt=\"Microsoft ������ �����댁��\"",
      "img src=\"/home/img/sub/ico-viewer-down05.jpg\" alt=\"Microsoft PPT �����댁��\""
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:38:33.784432+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S009"
  },
  {
    "source_row": 691,
    "url": "https://www.busan.go.kr/news/gosiboard/view?dataNo=107464&articlNo=2",
    "endpoint": "https://www.busan.go.kr/news/gosiboard/view?dataNo=107464&articlNo=2",
    "method": "GET",
    "requested_at": "2026-11-06T12:46:29.002914+00:00",
    "http_status": 200,
    "bytes": 25275,
    "sha256": "37b822b091ac2bae8a8c8a88fe00d467e988157b42e557e5fdcd100b6f59060a",
    "content_type": "text/html; charset=UTF-8",
    "private_path": "92264fd2d8951e37252a.html",
    "attachment_locators": [
      "06 遺���곌�������� 怨���� ���2025-48���.pdf (��⑸�� : 6 MB)",
      "a href=\"/comm/getFile?srvcId=PDF_ARTICLE&amp;upperNo=107464&amp;fileTy=ATTACH&amp;fileNo=1\" title=\"06 遺���곌�������� 怨���� ���2025-48���.pdf\""
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:46:29.239152+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S018"
  },
  {
    "source_row": 691,
    "url": "https://www.busan.go.kr/nbgosi/view?curPage=72&gosiGbn=N&sno=73695",
    "endpoint": "https://www.busan.go.kr/nbgosi/view?curPage=72&gosiGbn=N&sno=73695",
    "method": "GET",
    "requested_at": "2026-11-06T12:47:24.476106+00:00",
    "http_status": 200,
    "bytes": 55475,
    "sha256": "1db699375957a8e858acc642befdf9c83d22bf49ac5254c95fb12376b8992922",
    "content_type": "text/html; charset=UTF-8",
    "private_path": "d1ea7f2944a92c0f2f64.html",
    "attachment_locators": [
      "meta property=\"og:image\" content=\"/humanframe/theme/busan22/assets/img/main/thumb_v2.jpg\""
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:47:25.096418+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S020"
  },
  {
    "source_row": 691,
    "url": "https://www.busan.go.kr/comm/getFile?srvcId=PDF_ARTICLE&upperNo=107464&fileTy=ATTACH&fileNo=1",
    "endpoint": "https://www.busan.go.kr/comm/getFile?srvcId=PDF_ARTICLE&upperNo=107464&fileTy=ATTACH&fileNo=1",
    "method": "GET",
    "requested_at": "2026-11-06T12:52:15.665458+00:00",
    "http_status": 200,
    "bytes": 6603583,
    "sha256": "d55a28ee2c8f0f961b53e6fac2d10d74356877ae22ba5b160360ef8d6ec3a6b2",
    "content_type": "application/octet-stream;charset=UTF-8",
    "private_path": "c7fcab6268a868bd4e8f.html",
    "attachment_locators": [],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:52:23.695029+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S021"
  },
  {
    "id": "alternate-691-ba58434ea9",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BA%CE%BB%EA%B1%A4%BF%AA%BD%C3%B0%ED%BD%C3_%C1%A62025-48%C8%A3_2025-02-12_%B1%AB%C1%A47+%C0%E7%B0%B3%B9%DF%BB%E7%BE%F7+%C1%A4%BA%F1%B1%B8%BF%AA_%C1%F6%C7%FC%B5%B5%B8%E9%B0%ED%BD%C3%B5%B5.jpg&filepath=%2F20250218%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T12:39:15.603064+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 691,
    "declared_filename": "부산광역시고시_제2025-48호_2025-02-12_괴정7 재개발사업 정비구역_지형도면고시도.jpg",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 568801,
    "sha256": "cb46ab88ac1f9eccaefcaa50e25254afaf6798d72f1d317ed884d2e3d757ce55",
    "saved_path": "alternate-691-ba58434ea9.bin",
    "retrieved_at": "2026-11-06T12:39:16.223324+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_alternative_original",
    "event_id": "R8E-S023"
  },
  {
    "id": "alternate-691-c0cd054dd1",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BA%CE%BB%EA%B1%A4%BF%AA%BD%C3%B0%ED%BD%C3_%C1%A62025-48%C8%A3_2025-02-12_%B0%ED%BD%C3%B9%AE.pdf&filepath=%2F20250218%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T12:39:17.227532+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 691,
    "declared_filename": "부산광역시고시_제2025-48호_2025-02-12_고시문.pdf",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 6603583,
    "sha256": "d55a28ee2c8f0f961b53e6fac2d10d74356877ae22ba5b160360ef8d6ec3a6b2",
    "saved_path": "alternate-691-c0cd054dd1.bin",
    "retrieved_at": "2026-11-06T12:39:21.252047+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_alternative_original",
    "event_id": "R8E-S024"
  },
  {
    "source_row": 691,
    "url": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=517790",
    "endpoint": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=517790",
    "method": "GET",
    "requested_at": "2026-11-06T10:25:03.242578+00:00",
    "http_status": 200,
    "bytes": 27666,
    "sha256": "0751dff66cd299e085df67cecac5db27057d9eb9f783fd0bd57a6e347aede9b4",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "a7271c0f0a86cab2fa9d.html",
    "attachment_locators": [
      "document.frm.target = \"fileDownFrame\";",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/2021120/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2021-457호_2021-11-17_고시문.pdf')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/2021120/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_가구 및 획지, 건축물계획 결정도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/2021120/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_기반시설 결정도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/2021120/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_정비구역 및 용도지역 결정도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/2021120/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_지형도면고시도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/2021120/webcommon/mapboard/WcBdMapForm.jsp/부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_토지이용계획도.jpg')\"",
      "div id=\"fileDownFrame\" style=\"width:0px;height:0px;\"",
      "부산광역시고시_제2021-457호_2021-11-17_고시문.pdf (5,008&nbsp;KByte)",
      "부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_가구 및 획지, 건축물계획 결정도.jpg (486&nbsp;KByte)",
      "부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_기반시설 결정도.jpg (472&nbsp;KByte)",
      "부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_정비구역 및 용도지역 결정도.jpg (403&nbsp;KByte)",
      "부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_지형도면고시도.jpg (470&nbsp;KByte)",
      "부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_토지이용계획도.jpg (464&nbsp;KByte)"
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T10:25:03.513426+00:00",
    "acquisition_scope": "inherited",
    "source_kind": "R8C_official_page",
    "event_id": "R8E-S036"
  },
  {
    "id": "alternate-691-6f23605fc8",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BA%CE%BB%EA%B1%A4%BF%AA%BD%C3%B0%ED%BD%C3_%C1%A62021-457%C8%A3_2021-11-17_%B0%ED%BD%C3%B9%AE.pdf&filepath=%2F2021120%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T11:59:13.670657+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 691,
    "declared_filename": "부산광역시고시_제2021-457호_2021-11-17_고시문.pdf",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 5128112,
    "sha256": "6d2bc4751f24c6b33ce7384192915e3c159cf3cc8c5fc674aca6a8d4a11821e3",
    "saved_path": "alternate-691-6f23605fc8.bin",
    "retrieved_at": "2026-11-06T11:59:17.799874+00:00",
    "acquisition_scope": "inherited",
    "source_kind": "R8C_recovered_original",
    "event_id": "R8E-S041"
  },
  {
    "id": "alternate-691-9dc925b828",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BA%CE%BB%EA%B1%A4%BF%AA%BD%C3%B0%ED%BD%C3_%C1%A62021-457%C8%A3_2021-11-17_%B1%AB%C1%A47+%C0%E7%B0%B3%C0%DF+%C1%A4%BA%F1%B0%E8%C8%B9_%B0%E1%C1%A4_%C1%A4%BA%F1%B1%B8%BF%AA+%B9%D7+%BF%EB%B5%B5%C1%F6%BF%AA+%B0%E1%C1%A4%B5%B5.jpg&filepath=%2F2021120%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T11:59:18.802264+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 691,
    "declared_filename": "부산광역시고시_제2021-457호_2021-11-17_괴정7 재개잘 정비계획_결정_정비구역 및 용도지역 결정도.jpg",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 412856,
    "sha256": "427e8ae4fb212567f64d35f0729fba4ccd4b482ce36b7685272d54fc5d2a0d7c",
    "saved_path": "alternate-691-9dc925b828.bin",
    "retrieved_at": "2026-11-06T11:59:19.240104+00:00",
    "acquisition_scope": "inherited",
    "source_kind": "R8C_recovered_original",
    "event_id": "R8E-S042"
  }
]
```

## R8E-05 — BLOCKED — 방배임광3차 — official boundary/full PNU evidence gap

**service**

R8-C measurement

**endpoint**

https://cleanup.seoul.go.kr/cleanup/view/publicIntgrPlanSttn2.do

**operation**

Current official boundary + complete same-version PNU evidence validation; other resolved claims are independent.

**timestamp**

2026-11-06T12:38:34.796224+00:00

**env_variable**

Not applicable / unavailable as explained in this entry.

**request_parameters**

Not applicable / unavailable as explained in this entry.

**http_status**

200

**provider_error_code**

Not applicable / unavailable as explained in this entry.

**response_excerpt**

Not applicable / unavailable as explained in this entry.

**reproducibility**

```json
{
  "observed_occurrences": 7,
  "details": [
    "Public project summary confirms redevelopment type reconstruction, Bangbae1011-1 and12271.1m2; independent municipal planning list gives designation2025-07-17.",
    "Official notice385/Seoul gazette4079 is acquired; native object drawing identifier contains20250385, but this code alone is not independent boundary-version proof."
  ]
}
```

**confirmed_cause**

Original page15 explicitly omits full plan documents and limits attached drawings to reference use; plot/block plan is not a complete incorporation schedule.; JPG filenames2025-395 conflict with notice/PDF2025-385; no independent official correction or certified same-version vector obtained.; Apartment ID A13785001, nearby1010-1 and316 owner count are not project ID, full parcel schedule or parcel count.

**hypotheses**

```json
[
  "No confirmed jurisdiction-wide absence; unacquired official full plan/parcel transitions and legal effective date remain unknown."
]
```

**fixes_and_retests**

```json
[
  "Public project summary confirms redevelopment type reconstruction, Bangbae1011-1 and12271.1m2; independent municipal planning list gives designation2025-07-17.",
  "Official notice385/Seoul gazette4079 is acquired; native object drawing identifier contains20250385, but this code alone is not independent boundary-version proof."
]
```

**next_action**

Obtain Seoul/Seocho official drawing-version confirmation or correction and complete notice385 plan/parcel schedule; resolve filename395 before any official-boundary claim.

**fallback**

Preserve source-scoped identity, dated reference geometry and explicit nulls; no product activation.

**user_intervention**

```json
{
  "required_now": false,
  "exact_request": "None required to close this bounded research. Do not approve production from research results."
}
```

**evidence**

```json
[
  "official_case_resolution.json#1317",
  "official_notice_lineage.csv",
  "official_resolution_sources.json"
]
```

**occurrences**

```json
[
  {
    "source_row": 1317,
    "url": "https://cleanup.seoul.go.kr/cleanup/view/publicIntgrPlanSttn2.do",
    "endpoint": "https://cleanup.seoul.go.kr/cleanup/view/publicIntgrPlanSttn2.do",
    "method": "GET",
    "requested_at": "2026-11-06T12:38:34.796224+00:00",
    "http_status": 200,
    "bytes": 142601,
    "sha256": "cce9d574262efb36ff66021deea374bdef780b449f08d76bdc264cf60a82fd3f",
    "content_type": "text/html; charset=UTF-8",
    "private_path": "cda376b07a957ee14fa5.html",
    "attachment_locators": [],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:38:34.940521+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S010"
  },
  {
    "source_row": 1317,
    "url": "https://cleanup.seoul.go.kr/cafe/mastr-cleanup-bsnsSumry/execute.do?cafeId=650900001379Z39&stepSeCode=101&div=sumry",
    "endpoint": "https://cleanup.seoul.go.kr/cafe/mastr-cleanup-bsnsSumry/execute.do?cafeId=650900001379Z39&stepSeCode=101&div=sumry",
    "method": "GET",
    "requested_at": "2026-11-06T12:43:10.021000+00:00",
    "http_status": 200,
    "bytes": 36309,
    "sha256": "3b1bbf78a0dca324afffeba5f6f1063f289e73117009ab8f4016e76dea54b496",
    "content_type": "text/html; charset=UTF-8",
    "private_path": "b293d2b9b06d1457515d.html",
    "attachment_locators": [],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:43:10.133711+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S014"
  },
  {
    "source_row": 1317,
    "url": "https://www.seocho.go.kr/site/seocho/ex/bbs/View.do?bcIdx=389927&cbIdx=56",
    "endpoint": "https://www.seocho.go.kr/site/seocho/ex/bbs/View.do?bcIdx=389927&cbIdx=56",
    "method": "GET",
    "requested_at": "2026-11-06T12:43:11.137582+00:00",
    "http_status": 200,
    "bytes": 193376,
    "sha256": "3ec655c18e2679e7da1bbdcb4546c212386c0bc8cc270de6283017e80c5413ca",
    "content_type": "text/html; charset=utf-8",
    "private_path": "fde01a647e43058c09e6.html",
    "attachment_locators": [
      "援щ낫_���3056���_20240516(紐�).pdf [5.53 MB]",
      "function doFileDown(bcIdx, cbIdx, streFileNm) {",
      "a href=\"/common/board/Download.do?bcIdx=389927&amp;cbIdx=56&amp;streFileNm=20240516171307_inqwd9nsvr051l9f6d9fcbxrwgmapipp.pdf\" class=\"file\" title=\"援щ낫_���3056���_20240516(紐�).pdf ������ ��ㅼ�대�����\"",
      "a href=\"/common/docuzen/preImageFromDoc.do?filePath=/upload/board/56/20240516171307_inqwd9nsvr051l9f6d9fcbxrwgmapipp.pdf&amp;filename=20240516171307_inqwd9nsvr051l9f6d9fcbxrwgmapipp.pdf\" target=\"_blank\" rel=\"noopener noreferrer\" title=\"援щ낫_���3056���_20240516(紐�).pdf 諛�濡�蹂닿린 ���李�\" class=\"view-direct\"",
      "a href=\"/common/docuzen/preImageFromDoc.do?filePath=/upload/board/56/20240516171307_inqwd9nsvr051l9f6d9fcbxrwgmapipp.pdf&amp;filename=20240516171307_inqwd9nsvr051l9f6d9fcbxrwgmapipp.pdf&initTTS=true\" target=\"_blank\" rel=\"noopener noreferrer\" title=\"援щ낫_���3056���_20240516(紐�).pdf 諛�濡���ｊ린 ���李�\" class=\"view-direct\""
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T12:43:11.524298+00:00",
    "acquisition_scope": "new",
    "source_kind": "official_page_or_direct_municipal_original",
    "event_id": "R8E-S015"
  },
  {
    "source_row": 1317,
    "url": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=618059",
    "endpoint": "https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=618059",
    "method": "GET",
    "requested_at": "2026-11-06T10:25:04.515697+00:00",
    "http_status": 200,
    "bytes": 28772,
    "sha256": "86886637da8268dc5f40a15dcb182ecde254b9edd4a16dc8eff83ee0d62cbe42",
    "content_type": "text/html; charset=euc-kr",
    "private_path": "d8a04265590bba27c584.html",
    "attachment_locators": [
      "document.frm.target = \"fileDownFrame\";",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_2025-395_01_정비구역 결정도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_2025-395_02_정비계획 결정도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_2025-395_03_도시계획시설 결정도(기정).jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_2025-395_04_도시계획시설 결정도(변경).jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_2025-395_05_용도지역 결정도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_2025-395_06_지구단위계획구역 결정도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_2025-395_07_지구단위계획 결정도.jpg')\"",
      "a class=\"link font_blue04\" href=\"javascript:download('/web/FileDownload.do', '/20250916/webcommon/mapboard/WcBdMapForm.jsp/서울특별시_제2025-385호_고시.pdf')\"",
      "div id=\"fileDownFrame\" style=\"width:0px;height:0px;\"",
      "서울특별시_2025-395_01_정비구역 결정도.jpg (337&nbsp;KByte)",
      "서울특별시_2025-395_02_정비계획 결정도.jpg (493&nbsp;KByte)",
      "서울특별시_2025-395_03_도시계획시설 결정도(기정).jpg (414&nbsp;KByte)",
      "서울특별시_2025-395_04_도시계획시설 결정도(변경).jpg (425&nbsp;KByte)",
      "서울특별시_2025-395_05_용도지역 결정도.jpg (666&nbsp;KByte)",
      "서울특별시_2025-395_06_지구단위계획구역 결정도.jpg (344&nbsp;KByte)",
      "서울특별시_2025-395_07_지구단위계획 결정도.jpg (496&nbsp;KByte)",
      "서울특별시_제2025-385호_고시.pdf (1,044&nbsp;KByte)"
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T10:25:04.768520+00:00",
    "acquisition_scope": "inherited",
    "source_kind": "R8C_official_page",
    "event_id": "R8E-S037"
  },
  {
    "source_row": 1317,
    "url": "https://cleanup.seoul.go.kr/assc/scrin-bbs/execute.do?cafeId=650900001379Z39",
    "endpoint": "https://cleanup.seoul.go.kr/assc/scrin-bbs/execute.do?cafeId=650900001379Z39",
    "method": "GET",
    "requested_at": "2026-11-06T10:25:06.842890+00:00",
    "http_status": 200,
    "bytes": 58308,
    "sha256": "5e3213af15672f3b58d60d629b55f8f94c673433325152a2783aee7fcdff05ac",
    "content_type": "text/html; charset=UTF-8",
    "private_path": "4d14425ee7ba09ab85ea.html",
    "attachment_locators": [
      "a href=\"/cmmn/cmmn-atchmnfl/dwld.do?atchmnflFileName=201306210006660000000527981.pdf&amp;flfldr=opendata/pds&amp;dwldFileNm=공개자료입력지침서.pdf\" title=\"공개자료입력지침서를 다운로드합니다.\""
    ],
    "outcome": "retrieved",
    "retrieved_at": "2026-11-06T10:25:07.041758+00:00",
    "acquisition_scope": "inherited",
    "source_kind": "R8C_official_page",
    "event_id": "R8E-S039"
  },
  {
    "id": "alternate-1317-87148d3151",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BC%AD%BF%EF%C6%AF%BA%B0%BD%C3_%C1%A62025-385%C8%A3_%B0%ED%BD%C3.pdf&filepath=%2F20250916%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T11:59:20.244074+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 1317,
    "declared_filename": "서울특별시_제2025-385호_고시.pdf",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 1068750,
    "sha256": "abb71406be5a304b1361b08b5eb18fec6fe771f2eed1f4615ce187f08ddade28",
    "saved_path": "alternate-1317-87148d3151.bin",
    "retrieved_at": "2026-11-06T11:59:21.173283+00:00",
    "acquisition_scope": "inherited",
    "source_kind": "R8C_recovered_original",
    "event_id": "R8E-S043"
  },
  {
    "id": "alternate-1317-d58cc78df6",
    "endpoint": "https://www.eum.go.kr/web/ac/DownloadBig.jsp?isGosi=Y&filename=%BC%AD%BF%EF%C6%AF%BA%B0%BD%C3_2025-395_01_%C1%A4%BA%F1%B1%B8%BF%AA+%B0%E1%C1%A4%B5%B5.jpg&filepath=%2F20250916%2Fwebcommon%2Fmapboard%2FWcBdMapForm.jsp",
    "params": null,
    "requested_at": "2026-11-06T11:59:22.176462+00:00",
    "method": "GET",
    "source_family": "eum_official_notice",
    "source_row": 1317,
    "declared_filename": "서울특별시_2025-395_01_정비구역 결정도.jpg",
    "corrective_experiment": "Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.",
    "http_status": 200,
    "content_type": "application/download;charset=Windows-31J",
    "bytes": 345045,
    "sha256": "ea8599e1a182d696804923243883338c745ccc3da5a54a3d06f887c8f3ef5dee",
    "saved_path": "alternate-1317-d58cc78df6.bin",
    "retrieved_at": "2026-11-06T11:59:22.606250+00:00",
    "acquisition_scope": "inherited",
    "source_kind": "R8C_recovered_original",
    "event_id": "R8E-S044"
  }
]
```
