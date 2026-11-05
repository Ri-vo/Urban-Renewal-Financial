"""ȯ�溯���� ����Ű�� ���� API ������ Ȯ���մϴ�. ����Ű/��û URL�� ������� �ʽ��ϴ�."""
import json
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main():
    key = os.environ.get('DATA_GO_KR_SERVICE_KEY', '').strip()
    if not key and os.name == 'nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as reg:
                key = str(winreg.QueryValueEx(reg, 'DATA_GO_KR_SERVICE_KEY')[0]).strip()
        except OSError:
            pass
    result = dict(service='RTMSDataSvcAptTrade', district_code='11530', contract_month='202610', key_present=bool(key), success=False)
    if key:
        params = dict(serviceKey=urllib.parse.unquote(key), LAWD_CD='11530', DEAL_YMD='202610', pageNo='1', numOfRows='1')
        url = 'https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade?' + urllib.parse.urlencode(params)
        try:
            with urllib.request.urlopen(url, timeout=25) as r:
                payload = r.read()
                result['http_status'] = r.status
            tree = ET.fromstring(payload)
            result['api_result_code'] = tree.findtext('.//resultCode')
            result['total_count'] = tree.findtext('.//totalCount')
            result['returned_items'] = len(tree.findall('.//item'))
            result['success'] = result['api_result_code'] in ('000', '00', '0')
            if result['success']:
                p = ROOT / 'raw/rtms_11530_202610_page1.xml'
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(payload)
        except urllib.error.HTTPError as e:
            result.update(error_type='http_error', http_status=e.code)
        except urllib.error.URLError as e:
            result['error_type'] = 'dns_resolution_failed' if isinstance(e.reason, socket.gaierror) else 'network_connection_failed'
        except Exception as e:
            result['error_type'] = type(e).__name__
    else:
        result['error_type'] = 'missing_environment_variable'
    p = ROOT / 'validation/api_connection_check.json'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))

if __name__ == '__main__':
    main()
