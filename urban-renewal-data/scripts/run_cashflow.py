import argparse
import json
from pathlib import Path
from cashflow_model import evaluate

ROOT = Path(__file__).resolve().parents[1]

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('input', nargs='?', default='scenarios/gocheok4_actual_template.json')
    ap.add_argument('--output', default='derived/cashflow_result.json')
    args=ap.parse_args()
    path=ROOT/args.input
    scenario=json.loads(path.read_text(encoding='utf-8'))
    result=evaluate(scenario)
    result['input_snapshot']=scenario
    out=ROOT/args.output
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('input_snapshot','periods','limitations')},ensure_ascii=True))

if __name__=='__main__':
    main()
