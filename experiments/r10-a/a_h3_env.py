"""holdout v3 공통 배선(11-29). 동결 파일(a_fetch.py 등)은 고치지 않고, import 한 뒤 같은 객체를 제자리에서 바꾼다.

- 새 원문 폴더 r10a_h3_raw 를 a_fetch.ALL_RAWS 끝에 붙인다(같은 리스트 객체). locate_doc·a_source.load·a_meta.list_index 가
  새 폴더의 zip·목록 JSON 을 보게 된다. a_meta.list_index 는 lru_cache 라 이 모듈을 먼저 import 해야 한다.
- dart_fetch.RAW 를 r10a_h3_raw 로 돌린다. 목록·zip·requests_log.jsonl·.last_request 는 새 폴더에만 쓴다(r10a_raw 등은 읽기만).
- 요청 간격은 a_fetch._get_shared_gap(모든 원문 폴더 .last_request 중 최신 시각 + 5.2초)을 그대로 쓴다. ALL_RAWS 에 새 폴더가
  들어가므로 새 폴더의 .last_request 도 간격 계산에 들어간다.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_fetch  # noqa: E402

H3_RAW = a_fetch.BASE_DIR / 'r10a_h3_raw'
LINES = H3_RAW / 'holdout_v3_lines'
if H3_RAW not in a_fetch.ALL_RAWS:
    a_fetch.ALL_RAWS.append(H3_RAW)
a_fetch.dart_fetch.RAW = H3_RAW
dart_fetch = a_fetch.dart_fetch
