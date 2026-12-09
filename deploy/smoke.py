"""Black-box verification of the file-backed Peak container."""
import argparse
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def request(base, path, status=200, *, body=None, origin=None):
    headers = {}
    if origin is not None:
        headers['Origin'] = origin
    if body is not None:
        headers['Content-Type'] = 'application/json'
    req = Request(base + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
    try:
        response = urlopen(req, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        data = response.read()
        assert response.status == status, (path, response.status, status, data[:400])
        if response.headers.get_content_type() == 'application/json':
            return json.loads(data)
        return response.headers, data


def check(base):
    headers, html = request(base, '/')
    assert headers.get_content_type() == 'text/html'
    assert "default-src 'self'" in headers['Content-Security-Policy']
    assert headers['X-Content-Type-Options'] == 'nosniff'
    assets = re.findall(rb'["\'](/assets/[^"\']+\.(?:js|css))["\']', html)
    assert {asset.rsplit(b'.', 1)[1] for asset in assets} == {b'js', b'css'}
    for asset in assets:
        assert request(base, asset.decode())[1]
    assert request(base, '/design/peak-v04/peak-logo.png')[1].startswith(b'\x89PNG')
    assert request(base, '/health')['status'] == 'ok'
    assert request(base, '/ready')['status'] == 'ready'
    # 파일 모드 컨테이너는 CSV로 catalog를 대신 답하지 않는다(#247). DB 연결 조회는 DB 검증에서 확인한다.
    assert request(base, '/api/atlas/catalog?page_size=1', 503)['error'] == 'catalog_unavailable'
    source = request(base, '/api/review/source?case=recorded')['response']
    assert source['mode'] == 'recorded' and source['legal_notice_evidence']['official_project_id'] == '530900000056X73'
    for code, project in (('1081', 'gocheok4'), ('2065', 'sindang10')):
        query = urlencode({'site_id': f'seoul:OA-22856:{code}'})
        reviewed = request(base, '/api/review/project-source?' + query)['response']
        assert reviewed['project_review']['key'] == project
        assert reviewed['project_review']['spatial'] and reviewed['project_review']['finance']
    # 합성 사업지 사례(synthetic 등)는 제품 서버에서 기본 닫힘이다(#247). 배포 확인은 닫힘과 열려 있는 가상 시나리오로 한다.
    assert request(base, '/api/x1/examples?case=synthetic', 404)['error'] == 'source_fixture_disabled'
    finance = request(base, '/api/x1/examples?case=illustrative')['result']['economics']
    # 가상 시나리오 금융 계산: 매출 100e9 - 금융 전 비용 58e9 - 금융비용 9e9.
    assert finance['scope'] == 'partial' and finance['scoped_margin_after_finance'] == 33_000_000_000
    request(base, '/api/x1/examples?case=invalid', 400)
    request(base, '/assets/absent.js', 404)
    assert request(base, '/api/p32/market-evidence?site=gocheok4', 503)['error'] == 'market_snapshot_unavailable'
    endpoint = '/api/x1/sessions'
    for origin in ('https://untrusted.invalid', 'null'):
        assert request(base, endpoint, 403, body={}, origin=origin)['error'] == 'origin_not_allowed'
    session = request(base, endpoint, 201, body={'case': 'illustrative'}, origin=base)
    session_id = session['session_id']
    assert request(base, endpoint + '/' + session_id)['session_id'] == session_id
    return session_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base')
    parser.add_argument('--expired-session')
    args = parser.parse_args()
    base = args.base.rstrip('/')
    if args.expired_session:
        request(base, '/api/x1/sessions/' + args.expired_session, 404)
    session_id = check(base)
    print(session_id)


if __name__ == '__main__':
    main()
