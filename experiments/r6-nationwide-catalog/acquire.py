"""Explicit live acquisition. Never called by tests/CI. Refuse silent snapshot replacement."""
import argparse, hashlib, json, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 a.output.mkdir(parents=True,exist_ok=True)
 for item in json.loads((ROOT/'source_manifest.json').read_text(encoding='utf8')):
  if item['file']=='download-response.json':continue
  target=a.output/item['file']
  if target.exists():raise SystemExit('output already exists: '+str(target))
  with urllib.request.urlopen(item['url'],timeout=40) as response:data=response.read()
  target.write_bytes(data)
  digest=hashlib.sha256(data).hexdigest()
  print(item['file'],len(data),digest,'MATCH' if digest==item['sha256'] else 'VERSION_CHANGED: review before replacing pinned evidence')
