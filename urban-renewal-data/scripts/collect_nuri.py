"""Collect one Nuri notice, opening results, awards, contracts and public attachments."""
import argparse
import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from collect_rtms import get_key

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://apis.data.go.kr/1230000/ao/'
SUCCESS = {'0', '00', '000'}

class ApiError(ValueError):
    pass

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def xml_value(node):
    if not len(node):
        return node.text or ''
    result = {}
    for child in node:
        value = xml_value(child)
        if child.tag in result:
            if not isinstance(result[child.tag], list):
                result[child.tag] = [result[child.tag]]
            result[child.tag].append(value)
        else:
            result[child.tag] = value
    return result

def parse_response(payload):
    root = ET.fromstring(payload)
    code = root.findtext('.//resultCode')
    if code not in SUCCESS:
        # Do not include server messages/URLs which might echo an API key.
        raise ApiError('api_code_' + re.sub(r'[^A-Za-z0-9_]', '', str(code))[:40])
    count = root.findtext('.//totalCount')
    if count is None or not count.isdigit():
        raise ApiError('missing_or_invalid_totalCount')
    rows = [xml_value(item) for item in root.findall('.//items/item')]
    return int(count), rows

def fetch_pages(endpoint, params, key, raw_dir, label, request=None):
    request = request or urllib.request.urlopen
    rows, expected = [], None
    for page in range(1, 101):
        query = dict(params, serviceKey=key, numOfRows='100', pageNo=str(page))
        req = urllib.request.Request(endpoint+'?'+urllib.parse.urlencode(query),
                                     headers={'User-Agent':'UrbanRenewalResearch/1.0'})
        with request(req, timeout=30) as response:
            payload = response.read(10_000_001)
        if len(payload) > 10_000_000:
            raise ApiError('response_size_limit')
        # Preserve the response, with a defensive credential scrub.
        for secret in {key, urllib.parse.quote(key, safe='')}:
            payload = payload.replace(secret.encode(), b'[REDACTED]')
        (raw_dir/f'{label}_page_{page:03d}.xml').write_bytes(payload)
        total, batch = parse_response(payload)
        if expected is None:
            expected = total
        if total != expected:
            raise ApiError('total_changed_during_paging')
        rows.extend(batch)
        if len(rows) == total:
            return rows, total, page
        if len(rows) > total or not batch:
            raise ApiError('pagination_inconsistent')
    raise ApiError('pagination_limit')

def safe_attachment_url(url):
    p = urllib.parse.urlparse(url)
    return (p.scheme == 'https' and p.hostname in {'www.g2b.go.kr','g2b.go.kr','nuri.g2b.go.kr'}
            and not p.username and not p.password and p.port in {None,443,8081})

def download_attachments(rows, raw_dir):
    results, seen = [], set()
    for row in rows:
        for i in range(1,11):
            url = row.get('ntceSpecDocUrl'+str(i),'')
            name = row.get('ntceSpecDocNm'+str(i),'')
            if not url or url in seen:
                continue
            seen.add(url)
            result = {'source_url':url, 'source_name':name}
            try:
                if not safe_attachment_url(url):
                    raise ValueError('unsupported_attachment_origin')
                req=urllib.request.Request(url, headers={'User-Agent':'UrbanRenewalResearch/1.0'})
                with urllib.request.urlopen(req, timeout=30) as response:
                    if not safe_attachment_url(response.geturl()):
                        raise ValueError('unexpected_redirect')
                    payload=response.read(25_000_001)
                if len(payload)>25_000_000:
                    raise ValueError('attachment_size_limit')
                if payload.startswith(b'%PDF-'):
                    ext='.pdf'
                elif payload.startswith(bytes.fromhex('d0cf11e0a1b11ae1')):
                    ext='.hwp' if Path(name).suffix.lower()=='.hwp' else '.ole'
                elif payload.startswith(b'PK\x03\x04'):
                    ext=Path(name).suffix.lower()
                    if ext not in {'.docx','.xlsx','.hwpx','.zip'}:
                        ext='.zip'
                else:
                    raise ValueError('unrecognized_file_or_login_html')
                path=raw_dir/f'attachment_{len(results)+1:02d}{ext}'
                path.write_bytes(payload)
                result.update(success=True, file=str(path.relative_to(ROOT)).replace('\\','/'),
                              bytes=len(payload),sha256=hashlib.sha256(payload).hexdigest())
            except Exception as error:
                result.update(success=False,error_type=type(error).__name__)
            results.append(result)
    return results

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--notice',default='R25BK01062234')
    ap.add_argument('--revision',default='000')
    ap.add_argument('--skip-attachments',action='store_true')
    args=ap.parse_args()
    if not re.fullmatch(r'(?:R\d{2}BK\d{8}|\d{11})',args.notice) or not re.fullmatch(r'\d{3}',args.revision):
        ap.error('invalid_notice_or_revision')
    try:
        key=get_key()
    except ValueError:
        print(json.dumps({'success':False,'error':'missing_service_key'}))
        return 1
    run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    raw_dir=ROOT/'raw/procurement'/args.notice/run_id
    raw_dir.mkdir(parents=True,exist_ok=False)
    out=ROOT/'data/procurement'/args.notice/run_id
    common={'inqryDiv':'4','bidNtceNo':args.notice}
    jobs=[('notice','PrvtBidNtceService','getPrvtBidPblancListInfoServc',common),
          ('opening','PrvtScsbidInfoService','getPrvtOpengResultListInfo',common),
          ('award','PrvtScsbidInfoService','getPrvtScsbidListSttus',common),
          ('contract','PrvtCntrctInfoService','getPrvtCntrctInfoListPPSSrch',
           {'inqryDiv':'3','ntceNo':args.notice})]
    summary={'notice':args.notice,'revision':args.revision,'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),
             'queries':{},'attachments':[],
             'limitations':['Empty results do not prove no contract or winner exists.',
                            'Bid amounts and award rates are not PF loan balances or interest rates.',
                            'Returned revisions are preserved; selected revision is used for attachment download only.']}
    responses={}
    for label,service,operation,params in jobs:
        endpoint=BASE+service+'/'+operation
        try:
            rows,total,pages=fetch_pages(endpoint,params,key,raw_dir,label)
            if label!='contract' and any(r.get('bidNtceNo')!=args.notice for r in rows):
                raise ApiError('unexpected_notice_in_response')
            responses[label]=rows
            write_json(out/(label+'.json'),rows)
            result={'success':True,'complete':True,'total_count':total,'pages':pages,
                    'endpoint':endpoint,'query':params}
        except Exception as error:
            result={'success':False,'complete':False,'error_type':type(error).__name__}
            if isinstance(error,ApiError):result['api_error']=str(error)
            if isinstance(error,urllib.error.HTTPError):result['http_status']=error.code
        summary['queries'][label]=result
        print(json.dumps({'dataset':label,**result},ensure_ascii=True),flush=True)
    # Retrieve detail for each observed opening, never invent a rebid number.
    detail=[]
    for detail_index,row in enumerate(responses.get('opening',[]),1):
        if row.get('bidNtceOrd')!=args.revision or row.get('rbidNo') in {None,''}:
            continue
        params={k:row[k] for k in ['bidNtceNo','bidNtceOrd','rbidNo']}
        try:
            batch,total,pages=fetch_pages(BASE+'PrvtScsbidInfoService/getPrvtOpengResultListInfoOpengCompt',
                                        params,key,raw_dir,'opening_detail_'+str(detail_index))
            detail.extend(batch)
            summary.setdefault('opening_detail_queries',[]).append({'success':True,'query':params,'total_count':total})
        except Exception as error:
            summary.setdefault('opening_detail_queries',[]).append({'success':False,'query':params,'error_type':type(error).__name__})
    write_json(out/'opening_detail.json',detail)
    if not args.skip_attachments:
        selected=[r for r in responses.get('notice',[]) if r.get('bidNtceOrd')==args.revision]
        summary['attachments']=download_attachments(selected,raw_dir)
    summary['success']=all(x['success'] for x in summary['queries'].values())
    summary['opening_details_complete']=all(x['success'] for x in summary.get('opening_detail_queries',[]))
    summary['attachments_complete']=None if args.skip_attachments else all(x['success'] for x in summary['attachments'])
    summary['raw_directory']=str(raw_dir.relative_to(ROOT)).replace('\\','/')
    summary['data_directory']=str(out.relative_to(ROOT)).replace('\\','/')
    write_json(out/'summary.json',summary)
    print(json.dumps(summary,ensure_ascii=True),flush=True)
    return 0 if summary['success'] else 1

if __name__=='__main__':
    raise SystemExit(main())
