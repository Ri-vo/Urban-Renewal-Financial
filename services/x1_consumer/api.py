"""Loopback-only offline examples for DEV2 consumption; not a production API."""
import argparse
from copy import deepcopy
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from services.data_adapter.service import DataService
from services.screening_adapter import ScreeningService
from .pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CASES = ('synthetic', 'missing_area', 'gocheok_hold', 'edited', 'undo')


def decimal_json(value):
    if isinstance(value, Decimal) and value.is_finite():
        return format(value, 'f')
    raise TypeError('unsupported_json_value')


def example(case='synthetic'):
    if case not in CASES:
        raise ValueError('unsupported_example')
    source = DataService(now='2026-11-05T10:00:00+00:00').query('sites', mode='mock')
    request = json.loads((ROOT/'urban-renewal-data/fixtures/dev1/synthetic_financed.json').read_text(encoding='utf-8'))
    fixture = json.loads((ROOT/'services/screening_adapter/fixtures/synthetic.json').read_text(encoding='utf-8'))
    service = ScreeningService(synthetic_rules=[fixture['rule']])
    payload = fixture['input']
    if case == 'gocheok_hold':
        payload = json.loads((ROOT/'services/screening_adapter/fixtures/gocheok4.json').read_text(encoding='utf-8'))[0]['input']
    if case == 'missing_area':
        payload['areas']['legal_site_area_m2']['value'] = None
    site = source['records'][0]
    mapping = dict(site_id=site['site_id'], site_version=site['version'], snapshot_id=source['snapshot_id'],
                   plan_site_id=request['plan']['site_id'], basis='Offline synthetic mapping; no verified real-site association')
    pipeline = Pipeline(source, request, mapping, service)
    screening_mapping = dict(source_site_id=site['site_id'], source_site_version=site['version'],
        source_snapshot=source['snapshot_id'], plan_site_id=request['plan']['site_id'],
        plan_version=request['plan']['version'], screening_site_id=payload['site_id'],
        screening_site_version=payload['site_version'], screening_plan_version=payload['plan_version'],
        basis='Offline cross-module fixture association only; not verified cadastral membership')
    pipeline.attach_screening(pipeline.revision, payload, 'SC-03', screening_mapping)
    pipeline.accept(Pipeline.execute(pipeline.begin(),service))
    if case in ('edited','undo'):
        changed = deepcopy(request)
        changed['budget']['scope_note'] += ' edited offline example'
        pipeline.edit(pipeline.revision,changed)
        if case == 'undo':
            pipeline.undo(pipeline.revision)
    return pipeline.view()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        parsed=urlsplit(self.path)
        try:
            if parsed.path == '/health':
                data={'status':'ok','mode':'offline_examples','production':False}
            elif parsed.path == '/api/x1/schema':
                data=json.loads((HERE/'schema.json').read_text(encoding='utf-8'))
            elif parsed.path == '/api/x1/examples':
                query=parse_qs(parsed.query)
                if set(query)-{'case'} or len(query.get('case',['synthetic'])) != 1:
                    raise ValueError('invalid_query')
                data=example(query.get('case',['synthetic'])[0])
            else:
                self.respond(404,{'error':'not_found'}); return
            self.respond(200,data)
        except ValueError:
            self.respond(400,{'error':'invalid_example_request'})
        except Exception:
            self.respond(500,{'error':'example_failed'})

    def respond(self,status,data):
        body=json.dumps(data,ensure_ascii=False,allow_nan=False,default=decimal_json).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers(); self.wfile.write(body)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8766)
    parser.add_argument('--example',choices=CASES)
    args=parser.parse_args()
    if args.example:
        print(json.dumps(example(args.example),ensure_ascii=False,allow_nan=False,default=decimal_json))
        return
    server=HTTPServer(('127.0.0.1',args.port),Handler)
    print(f'Offline examples: http://127.0.0.1:{server.server_port}/api/x1/examples',flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()


if __name__=='__main__': main()
