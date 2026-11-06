"""Actual frontend handlers + actual X1/B2/C1/DEV1 through stdio, with a minimal DOM double."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from urllib.parse import urlsplit,parse_qs
from services.x1_consumer.api import build_pipeline,decimal_json
from services.x1_consumer.sessions import SessionStore,SessionError
from services.review_ui.sources import inspect
from services.review_ui.selection import select_source,build_selected


class FrontendFlowTests(unittest.TestCase):
    def test_actual_handlers_refresh_inputs_and_notes_without_old_results(self):
        root=Path(__file__).resolve().parents[1]
        store=SessionStore(lambda case:build_pipeline(case,calculate=False))
        proc=subprocess.Popen([shutil.which('node'),'services/review_ui/app_flow.cjs'],cwd=root,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
        done=False
        try:
            for line in proc.stdout:
                msg=json.loads(line)
                if msg.get('done'):
                    done=True;break
                path=msg['path'];options=msg['options'];body=json.loads(options.get('body','{}'))
                status=200
                try:
                    if path=='/api/review/sessions':
                        source,context=select_source(body)
                        factory=store.factory
                        try:
                            store.factory=lambda case:build_selected(source)
                            reply={**store.create(),'source_selection':context}
                        finally:store.factory=factory
                    elif path=='/api/x1/sessions':reply=store.create(body.get('case','synthetic'))
                    elif path=='/api/x1/compare':
                        reply=store.compare(body['baseline_session_id'],body['alternative_session_id'],body['baseline_event_version'],body['alternative_event_version'])
                    elif path.startswith('/api/review/source'):
                        reply=inspect(parse_qs(urlsplit(path).query)['case'][0])
                    elif path.endswith('/commands'):
                        reply=store.command(path.split('/')[4],body)
                    elif options.get('method')=='DELETE':
                        store.delete(path.split('/')[4]);reply={'deleted':True}
                    else:reply=store.get(path.split('/')[4])
                except SessionError as error:status=error.status;reply={'error':error.code}
                proc.stdin.write(json.dumps(dict(status=status,body=reply),default=decimal_json)+'\n');proc.stdin.flush()
            proc.stdin.close();proc.wait(timeout=25)
            errors=proc.stderr.read()
            self.assertEqual(proc.returncode,0,errors)
            self.assertTrue(done,errors)
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
            proc.stdout.close();proc.stderr.close()


if __name__=='__main__':unittest.main()
