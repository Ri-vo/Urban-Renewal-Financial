# R8-A Error & Feedback Register

Updated: 2026-11-06T12:14:36.618788+00:00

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

## R8C-08 — FAILED — Official attachment HTTP500 reproduced on five files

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

10 actual POST attempts: identical form path each retry, all preserved with status/hash/time. Official notice HTML succeeds for all five sampled cases.

**next_action**

B1/R8: use the observed successful alternate path; independently resolve CRS/current version/complete schedule; I2 confirms redistribution rights.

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
  "../r8-c-coverage/reports/official_source_manifest.json"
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

## R8C-11 — FAILED — Busan alternate official archive transport failed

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

Direct public Busan archive GET failed in this execution; exception type is retained.

**hypotheses**

```json
[
  "Certificate/proxy/server cause is unverified. Not evidence of absence of the 2025-48 amendment."
]
```

**fixes_and_retests**

Official search located the amendment; Eum 2021-457 HTML succeeded as a historical alternative. No amendment bytes were obtained.

**next_action**

Acquire the actual 2025-48 original before asserting current boundary.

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
  "../r8-c-coverage/reports/official_source_manifest.json"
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
