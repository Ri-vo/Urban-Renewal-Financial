"""Run the planning collector on Windows using existing IAP and VM secrets.

The maintenance DSN exists only in this process. Both forwarding sockets bind to
loopback; the backend worker serves one client and exits when it disconnects.
"""
import base64
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from psycopg.conninfo import make_conninfo


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]


def main():
    root=Path(__file__).resolve().parents[2]
    cloud=str(Path(os.environ['LOCALAPPDATA'])/'Google/Cloud SDK/google-cloud-sdk/bin/gcloud.cmd')
    common=['--project=project-a18b2937-3ade-4fec-ac8','--zone=asia-northeast3-c','--tunnel-through-iap','--ssh-flag=-batch']
    base=[cloud,'compute','ssh','sunny7150121_gmail_com@peak-db-server',*common]
    flags=subprocess.CREATE_NO_WINDOW
    port=free_port()
    tunnel=subprocess.Popen(base+['--ssh-flag=-L',f'--ssh-flag=127.0.0.1:{port}:172.19.0.2:5432',
                            '--command=sleep 43200'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags)
    worker_tunnel=None
    password=''
    try:
        for _ in range(80):
            if tunnel.poll() is not None: raise RuntimeError('IAP database tunnel exited')
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.5): break
            except OSError: time.sleep(.5)
        else: raise RuntimeError('IAP database tunnel timeout')
        command='''sudo -n docker exec peak-db-source_geo-1 sh -c 'printf "%s\\n" "$POSTGRES_USER" "$POSTGRES_DB"; cat "$POSTGRES_PASSWORD_FILE"' '''
        result=subprocess.run(base+['--command='+command],capture_output=True,check=True,creationflags=flags,timeout=40)
        user,dbname,password=result.stdout.decode().splitlines()
        if dbname!='source_geo': raise RuntimeError('wrong database')
        os.environ['SOURCE_GEO_POSTGRES_DSN']=make_conninfo(host='127.0.0.1',port=port,user=user,dbname=dbname,password=password,connect_timeout=10)
        code=base64.b64encode((root/'services/source_geo/vworld_planning_worker.py').read_bytes()).decode('ascii')
        worker_port=free_port()
        remote="(sudo -n cat /srv/peak/secrets/vworld-key; echo) | python3 -u -c 'exec(__import__(\"base64\").b64decode(\""+code+"\"))' "+str(worker_port)
        worker_tunnel=subprocess.Popen([cloud,'compute','ssh','sunny7150121_gmail_com@peak-backend-server',*common,
            '--ssh-flag=-L',f'--ssh-flag=127.0.0.1:{worker_port}:127.0.0.1:{worker_port}','--command='+remote],
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=flags)
        if worker_tunnel.stdout.readline().strip()!=b'WORKER_READY': raise RuntimeError('backend worker failed to start')
        os.environ['VWORLD_WORKER_PORT']=str(worker_port)
        from services.source_geo.acquire_vworld_planning import main as acquire
        acquire()
    except Exception as exc:
        print('FAILED',str(exc).replace(password,'[REDACTED]') if password else str(exc),flush=True)
        raise SystemExit(1)
    finally:
        for process in (worker_tunnel,tunnel):
            if process:
                subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags)


if __name__=='__main__': main()
