"""R15 공개 원문 수집기 (실험 전용, CI 실행 금지).

- 대상: 금융위원회(fsc.go.kr) 보도자료·첨부 같은 정부 공개 파일. OpenDART는 이 스크립트로 부르지 않는다.
- 요청 사이 최소 5.2초, 병렬 금지. 연결 오류는 60초 쉬고 1번만 재시도, 그래도 실패하면 RuntimeError로 멈춘다.
- 원문은 저장소 밖 R15_RAW 폴더에 저장하고, requests_log.jsonl에 URL·HTTP 상태·바이트·SHA256·시각을 남긴다.

  py -3.14 -I -X utf8 r15_fetch.py <url> <저장 파일명>
"""
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAW = Path(os.environ.get('R15_RAW', r'C:\Users\home\AppData\Local\CrossReview\r15_raw'))
MIN_GAP = 5.2
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) research-fetch'


def _log(entry):
    RAW.mkdir(parents=True, exist_ok=True)
    with open(RAW / 'requests_log.jsonl', 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + '\n')


def fetch(url, name):
    RAW.mkdir(parents=True, exist_ok=True)
    stamp = RAW / '.last_request'
    for attempt in (1, 2):
        if stamp.exists():
            wait = MIN_GAP - (time.time() - stamp.stat().st_mtime)
            if wait > 0:
                time.sleep(wait)
        stamp.write_text(datetime.now(timezone.utc).isoformat(), encoding='utf-8')
        entry = {'ts_utc': datetime.now(timezone.utc).isoformat(), 'url': url, 'attempt': attempt, 'save_as': name}
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read()
                entry.update(http=resp.status, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                             content_type=resp.headers.get('Content-Type'))
            (RAW / name).write_bytes(body)
            _log(entry)
            return RAW / name, entry
        except urllib.error.HTTPError as exc:
            entry.update(http=exc.code, error='http_error')
            _log(entry)
            raise RuntimeError(f'http_{exc.code}') from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            entry.update(error=f'connection:{type(exc).__name__}')
            _log(entry)
            if attempt == 1:
                time.sleep(60)
                continue
            raise RuntimeError('connection_failed_twice') from None


if __name__ == '__main__':
    path, info = fetch(sys.argv[1], sys.argv[2])
    print(path, info.get('http'), info.get('bytes'), info.get('sha256'))
