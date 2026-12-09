"""Loopback-only offline session API for DEV2 consumption; not a production API."""
import argparse
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from services.screening_adapter import ScreeningService
from .factory import CASES, build_pipeline, guarded_pipeline
from .sessions import SessionError, SessionStore

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def decimal_json(value):
    if isinstance(value, Decimal) and value.is_finite():
        return format(value, 'f')
    raise TypeError('unsupported_json_value')



def example(case='synthetic'):
    return build_pipeline(case).view()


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
            elif parsed.path == '/api/x1/comparison-schema':
                data=json.loads((HERE/'comparison.schema.json').read_text(encoding='utf-8'))
            elif parsed.path == '/api/x1/source-schema':
                data=json.loads((ROOT/'services/data_adapter/schema.json').read_text(encoding='utf-8'))
            elif parsed.path == '/api/b2/schema':
                data=json.loads((ROOT/'services/screening_adapter/schema.json').read_text(encoding='utf-8'))
            elif parsed.path.startswith('/api/x1/sessions/'):
                session_id=parsed.path.removeprefix('/api/x1/sessions/')
                data=self.store().get(session_id)
            elif parsed.path == '/api/x1/examples':
                query=parse_qs(parsed.query)
                if set(query)-{'case'} or len(query.get('case',['manual'])) != 1:
                    raise ValueError('invalid_query')
                data=guarded_pipeline(query.get('case',['manual'])[0]).view()
            else:
                self.respond(404,{'error':'not_found'}); return
            self.respond(200,data)
        except SessionError as error:
            self.respond(error.status,{'error':error.code})
        except ValueError:
            self.respond(400,{'error':'invalid_example_request'})
        except Exception:
            self.respond(500,{'error':'example_failed'})

    def store(self):
        if not hasattr(self.server,'sessions'):
            self.server.sessions=SessionStore(lambda case:guarded_pipeline(case,calculate=False))
        return self.server.sessions

    def read_body(self):
        if self.headers.get_content_type() != 'application/json':
            raise SessionError('json_required',415)
        size=self.headers.get('Content-Length','')
        if not size.isascii() or not size.isdigit():
            raise SessionError('content_length_required',411)
        size=int(size)
        if size>1048576:
            raise SessionError('body_too_large',413)
        def unique_pairs(pairs):
            result={}
            for key,value in pairs:
                if key in result: raise ValueError('duplicate_json_key')
                result[key]=value
            return result
        def no_constant(value):
            raise ValueError('non_finite_json')
        try:
            self.connection.settimeout(5)
            data=json.loads(self.rfile.read(size),object_pairs_hook=unique_pairs,parse_constant=no_constant)
            if not isinstance(data,dict): raise ValueError('object_required')
            return data
        except (ValueError,UnicodeError,TimeoutError,RecursionError):
            raise SessionError('invalid_json',400) from None

    def check_origin(self):
        origin=self.headers.get('Origin')
        if origin and origin not in (f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'):
            raise SessionError('origin_not_allowed',403)

    def do_POST(self):
        try:
            self.check_origin()
            parsed=urlsplit(self.path)
            if parsed.query: raise SessionError('invalid_query')
            body=self.read_body()
            if parsed.path=='/api/x1/sessions':
                if set(body)-{'case'} or not isinstance(body.get('case','manual'),str):
                    raise SessionError('invalid_create_request')
                try: data=self.store().create(body.get('case','manual'))
                except ValueError as error:
                    if isinstance(error,SessionError): raise
                    raise SessionError('invalid_example_request') from None
                self.respond(201,data)
            elif parsed.path.startswith('/api/x1/sessions/') and parsed.path.endswith('/commands'):
                session_id=parsed.path[len('/api/x1/sessions/'):-len('/commands')]
                data=self.store().command(session_id,body,wait_for=self.wait_for_operation)
                self.respond(200,data)
            elif parsed.path=='/api/x1/quantity':
                from domain.quantity.c1_engine import ContractError as QuantityContractError, calculate as c1_calculate
                if set(body) != {'plan'} or not isinstance(body.get('plan'), dict):
                    raise SessionError('invalid_quantity_request')
                try:
                    data = c1_calculate(body['plan'])
                except QuantityContractError:
                    raise SessionError('invalid_plan_quantity', 422) from None
                self.respond(200, data)
            elif parsed.path=='/api/x1/compare':
                required={'baseline_session_id','alternative_session_id','baseline_event_version','alternative_event_version'}
                if set(body)!=required: raise SessionError('invalid_comparison_request')
                data=self.store().compare(body['baseline_session_id'],body['alternative_session_id'],
                    body['baseline_event_version'],body['alternative_event_version'])
                self.respond(200,data)
            elif parsed.path=='/api/b2/evaluate':
                from services.screening_adapter.transport import evaluate_request
                if not hasattr(self.server,'screening_service'):
                    self.server.screening_service=ScreeningService()
                try: data=evaluate_request(body,self.server.screening_service)
                except ValueError: raise SessionError('invalid_screening_request') from None
                self.respond(200,data)
            else:
                self.respond(404,{'error':'not_found'})
        except SessionError as error:
            self.respond(error.status,{'error':error.code})
        except Exception:
            self.respond(500,{'error':'session_operation_failed'})

    def wait_for_operation(self, event):
        event.wait()

    def do_DELETE(self):
        try:
            self.check_origin()
            path=urlsplit(self.path).path
            if not path.startswith('/api/x1/sessions/'):
                raise SessionError('not_found',404)
            self.store().delete(path.removeprefix('/api/x1/sessions/'))
            self.respond(200,{'deleted':True})
        except SessionError as error:
            self.respond(error.status,{'error':error.code})

    def respond(self,status,data):
        body=json.dumps(data,ensure_ascii=False,allow_nan=False,default=decimal_json,
                        separators=(',', ':')).encode('utf-8')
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
