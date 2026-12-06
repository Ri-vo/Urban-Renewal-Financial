"""Private stdin/stdout VWorld transport, intended for the existing backend container."""
import json
import socket
import sys
import time

import requests

ENDPOINT = 'https://api.vworld.kr/req/data'
key = sys.stdin.readline().strip()
if not key:
    raise SystemExit('worker secret unavailable')
last = 0.0
listener = socket.socket()
listener.bind(('127.0.0.1', int(sys.argv[1])))
listener.listen(1)
print('WORKER_READY', flush=True)
client, _ = listener.accept()
stream = client.makefile('rw', encoding='utf8', newline='\n', buffering=1)
for line in stream:
    if not line.strip() or line.strip() == 'y':
        continue
    stage = 'input'
    try:
        request = json.loads(line)
        stage = 'request'
        delay = max(0, 1.0 - (time.monotonic() - last))
        time.sleep(delay)
        bounds = request['bounds']
        params = {'service': 'data', 'request': 'GetFeature', 'version': '2.0',
                  'data': request['layer'], 'crs': 'EPSG:4326',
                  'geomFilter': 'BOX(' + ','.join(map(str, bounds)) + ')',
                  'format': 'json', 'attribute': 'true', 'geometry': 'true',
                  'size': 100, 'page': request['page'], 'key': key, 'domain': 'http://localhost'}
        response = requests.get(ENDPOINT, params=params, timeout=(5, 60), allow_redirects=False)
        last = time.monotonic()
        try:
            result = {'http': response.status_code, 'body': response.json()}
        except ValueError:
            result = {'http': response.status_code, 'non_json': True,
                      'content_type': response.headers.get('content-type',''), 'bytes': len(response.content)}
    except Exception as exc:
        last = time.monotonic()
        result = {'transport_error': stage + ':' + type(exc).__name__,
                  'input_length':len(line), 'starts_object':line.lstrip().startswith('{'),
                  'short_input_codes':[ord(c) for c in line] if len(line)<3 else []}
    stream.write(json.dumps(result, ensure_ascii=False, separators=(',', ':'))+'\n')
    stream.flush()
stream.close()
client.close()
listener.close()
