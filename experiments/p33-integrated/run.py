"""Reproduce independent baselines, lattice results and bounded timings."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from domain.finance.p33_underwriting import forward, search
from reference import GRIDS, reference, targets
from scenarios import gocheok, sindang


def run():
    reports={}
    for site,factory in [('gocheok',gocheok),('sindang',sindang)]:
        model=factory()
        result=forward(model)
        model_bytes=json.dumps(model,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
        baseline={key:value for key,value in reference(site).items() if key!='rows'}
        grids=[]
        for variable,lower,upper,step in GRIDS[site]:
            times=[]
            for _ in range(3):
                start=perf_counter()
                observed=search(model,variable,lower,upper,step,targets(site))
                times.append(perf_counter()-start)
            grids.append(dict(variable=variable,limits=[lower,upper,step],status=observed['status'],
                   best=observed['best'],regions=observed['regions'],points=len(observed['evaluations']),
                   median_ms=round(1000*median(times),2),max_ms=round(1000*max(times),2)))
        reports[site]=dict(canonical_fixture_sha256=sha256(model_bytes).hexdigest(),
            input_hash=result['binding']['input_hash'],months=len(result['periods']),
            independent_baseline=baseline,grids=grids)
    print(json.dumps(reports,ensure_ascii=False,indent=2,default=str))

if __name__=='__main__':
    run()
