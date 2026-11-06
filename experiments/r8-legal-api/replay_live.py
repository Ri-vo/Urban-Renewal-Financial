"""Explicitly replay a bounded sanitized call plan using caller's local secrets."""
import argparse
import json
from pathlib import Path
from legal_api import capture, credentials


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true',required=True)
    parser.add_argument('--env-file',type=Path,required=True)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    plan=json.loads(args.plan.read_text(encoding='utf8'))
    if not isinstance(plan,list) or not 1<=len(plan)<=60:
        raise ValueError('bounded_plan_1_to_60_calls_required')
    # Construct all requests before any network operation; reject injected endpoint/parameters.
    from legal_api import request_spec
    keys=credentials(args.env_file)
    for c in plan:
        params={k:v for k,v in c['params'].items() if k not in ('OC','serviceKey','target','type')}
        endpoint,_=request_spec(c['provider'],c['target'],c['operation'],keys[c['provider']],**params)
        if c['endpoint']!=endpoint:raise ValueError('endpoint_mismatch')
    args.output.mkdir(parents=True,exist_ok=False)
    records=[]
    for i,c in enumerate(plan):
        params={k:v for k,v in c['params'].items() if k not in ('OC','serviceKey','target','type')}
        result=capture(c['provider'],c['target'],c['operation'],keys[c['provider']],
                       args.output/(str(i)+'.xml'),**params)
        result['replays_evidence_id']=c['evidence_id']
        records.append(result)
        (args.output/'manifest.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf8')
        print(i,result['outcome'],flush=True)


if __name__=='__main__':main()
