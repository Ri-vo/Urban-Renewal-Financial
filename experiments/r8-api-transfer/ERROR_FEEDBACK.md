# R8-A Error & Feedback Register

Updated: 2026-11-06T09:39:23.139111+00:00

NOT_TESTED = no real execution of that service/scenario; FAILED = an executed operation failed; BLOCKED = a claim or intended step lacks sufficient evidence/input; RESOLVED = a confirmed fix or classification was retested successfully. RESOLVED does not certify legal correctness.

**Current user action:** None required to finish R8-A; optional future evidence/permission requests are stated per entry.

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
