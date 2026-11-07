"""Execute the opt-in claims and unmodified legal request through actual loopback HTTP."""
from contextlib import contextmanager
from http.server import HTTPServer
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from hub_claims import HubClaims
from real_site import HERE, ROOT
from services.screening_adapter import ScreeningService
from services.x1_consumer.api import Handler

@contextmanager
def backend(service):
    server=HTTPServer(('127.0.0.1',0),Handler)
    server.screening_service=service
    thread=Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}/api/b2/evaluate'
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

def post(endpoint,body):
    req=Request(endpoint,json.dumps(body,ensure_ascii=False).encode(),{'Content-Type':'application/json'})
    try:
        with urlopen(req,timeout=5) as response:
            return response.status,json.load(response)
    except HTTPError as error:
        with error:
            return error.code,json.load(error)

def execute():
    claims=HubClaims()
    original=json.loads((ROOT/'services/screening_adapter/fixtures/gocheok4.json').read_text(encoding='utf8'))[0]
    base=dict(site_id='gocheok4',snapshot=claims.snapshot,claim='observation')
    cases={claim:{'source_claim':{**base,'claim':claim}} for claim in ('observation','arithmetic','consistency','conditional')}
    cases.update(stale={'source_claim':{**base,'snapshot':'0'*64}},
                 cross_site={'source_claim':{**base,'site_id':'myeonmok7:lot1'}},
                 injection={'source_claim':{**base,'activation_enabled':True}},
                 legal={'input':original['input'],'rule_id':'SC-03'})
    for site in ('myeonmok7:lot1','guwol3:2025-309'):
        for claim in ('observation','arithmetic','consistency','conditional'):
            cases[f'{site}:{claim}']={'source_claim':{'site_id':site,'snapshot':claims.site_snapshot(site),'claim':claim}}
    with backend(ScreeningService(source_evaluator=claims)) as endpoint:
        responses=[dict(case=name,status=status,body=payload) for name,request in cases.items()
                   for status,payload in [post(endpoint,request)]]
    return responses

if __name__=='__main__':
    out=execute()
    (HERE/'reports/administrative_backend.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    for row in out:
        print(row['case'],row['status'],row['body'].get('source_result',{}).get('state',row['body'].get('outcome')))
