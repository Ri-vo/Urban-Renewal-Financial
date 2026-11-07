"""Run actual Review UI handlers against the loopback API with a minimal DOM double."""
from contextlib import closing
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import subprocess
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from services.review_ui.server import Handler


ROOT = Path(__file__).resolve().parents[1]


def load_schema(path):
    return json.loads((ROOT / 'services' / path).read_text(encoding='utf-8'))


class FrontendFlowTests(unittest.TestCase):
    def test_actual_handlers_refresh_inputs_and_notes_without_old_results(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'Node is required for UI contract validation')
        b1 = load_schema('data_adapter/schema.json')
        b2 = load_schema('screening_adapter/schema.json')
        registry = Registry().with_resources(
            (schema['$id'], Resource.from_contents(schema)) for schema in (b1, b2)
        )
        source = Draft202012Validator(b1)
        view = Draft202012Validator(load_schema('x1_consumer/schema.json'), registry=registry)
        comparison = Draft202012Validator(load_schema('x1_consumer/comparison.schema.json'))

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)

        with subprocess.Popen(
            [node, 'services/review_ui/app_flow.cjs'], cwd=ROOT,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding='utf-8',
        ) as proc:
            done = False
            try:
                for line in proc.stdout:
                    msg = json.loads(line)
                    if msg.get('done'):
                        done = True
                        break
                    path, options = msg['path'], msg['options']
                    self.assertTrue(path.startswith('/api/'), path)
                    method = options.get('method', 'GET')
                    body = options.get('body')
                    request = Request(
                        f'http://127.0.0.1:{server.server_port}{path}',
                        data=body.encode('utf-8') if body is not None else None,
                        headers=options.get('headers', {}),
                        method=method,
                    )
                    try:
                        response = urlopen(request, timeout=3)
                    except HTTPError as error:
                        response = error
                    with closing(response):
                        status, reply = response.code, json.load(response)

                    route = urlsplit(path).path
                    if status < 400 and method != 'DELETE':
                        if route == '/api/review/source':
                            source.validate(reply['response'])
                        elif route == '/api/x1/compare':
                            comparison.validate(reply['comparison'])
                        else:
                            view.validate(reply['view'])
                    proc.stdin.write(json.dumps(dict(status=status, body=reply)) + '\n')
                    proc.stdin.flush()
                proc.stdin.close()
                proc.wait(timeout=25)
                errors = proc.stderr.read()
                self.assertEqual(proc.returncode, 0, errors)
                self.assertTrue(done, errors)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()


if __name__ == '__main__':
    unittest.main()
