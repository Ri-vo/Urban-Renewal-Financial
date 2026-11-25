"""Acquire specifically requested public and authenticated evidence."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from urllib.parse import unquote
from dotenv import dotenv_values
from acquire import HERE, ROOT, run

config = dotenv_values(ROOT.parents[1] / '.env', interpolate=False)
for key in ('APPLYHOME_API_KEY', 'DART_API_KEY'):
    if val := os.environ.get(key) or config.get(key):
        os.environ[key] = unquote(val) if key == 'APPLYHOME_API_KEY' else val
base = os.environ.get('APPLYHOME_API_BASE_URL') or config.get('APPLYHOME_API_BASE_URL') or 'https://api.odcloud.kr/api'
if base.rstrip('/') != 'https://api.odcloud.kr/api':
    raise ValueError('ApplyHome base must match the official host and base path')
raw = ROOT.parents[1] / 'tmp/p33-targeted-p0'
raw.mkdir(exist_ok=True, parents=True)
secrets = {v for v in [*config.values(), *(os.getenv(k) for k in ('APPLYHOME_API_KEY','DART_API_KEY'))] if v and len(v)>=8}

def public(name, url, params=None):
    return name, url, params or {}, None

jobs = [
 public('G1','https://cleanup.seoul.go.kr/cleanup/bidpblanc/vscr.do',{'othbcListSn':968091}),
 public('G2','https://opengov.seoul.go.kr/og/com/download.php',dict(dname='20241030150638956.pdf',dtype='basic',nid=32086338,rid='F0000107999160',uri='/files/2/dcdata/100049/20241030/F0000107999160.pdf')),
 public('G3','https://www.guro.go.kr/www/selectBbsNttGosiView.do',dict(bbsNo=663,key=1791,nttNo=44280,pageIndex=1,pageUnit=10,rowNum=3)),
 public('G5','https://cleanup.seoul.go.kr/assc/scrin-bbs/execute.do',dict(cafeId='530900000056X73')),
 public('S4','https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp',dict(seq=636884)),
 public('S5_notice','https://www.junggu.seoul.kr/content.do',dict(cid=1459489280,cmsid=14232,mode='view')),
 public('S5_pdf','https://www.junggu.seoul.kr/cwsboard/board.do',dict(bid=469,cid=1459489280,fileIndex=2,filename='145948_202607081057187601.pdf',mode='download')),
 public('S5_inventory','https://data.seoul.go.kr/dataList/OA-2197/S/1/datasetView.do'),
 public('S6_design','https://cleanup.seoul.go.kr/assc/bidpblanc/vscr.do',dict(cafeId='140900000749O48',othbcListSn=829560)),
 *[public(f'S6_{i}','https://cleanup.seoul.go.kr/cleanup/bidpblanc/vscr.do',dict(othbcListSn=i)) for i in (918880,921820)],
 *[(f'DART_{i}', 'https://opendart.fss.or.kr/api/document.xml',dict(rcept_no=i),('crtfc_key','DART_API_KEY')) for i in ('20251223800423','20251223800465','20251223800488','20260318001249','20260515001249')],
]
def app(op, ident):
    rem = 'Remndr' in op
    key = 'PBLANC_NO' if rem else 'HOUSE_MANAGE_NO'
    return 'apply_'+op, base.rstrip('/')+'/ApplyhomeInfoDetailSvc/v1/'+op, {'page':1,'perPage':100,f'cond[{key}::EQ]':ident}, ('serviceKey','APPLYHOME_API_KEY')

if __name__ == '__main__':
    jobs += [app(op, '2025910101' if 'Remndr' in op else '2025000164') for op in (
        'getAPTLttotPblancDetail','getAPTLttotPblancMdl','getRemndrLttotPblancDetail','getRemndrLttotPblancMdl')]
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(lambda job: run(job,raw,secrets), jobs))
    (HERE/'acquisition_p0.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
